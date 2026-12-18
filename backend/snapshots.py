"""
Módulo de snapshots do projeto Ver Estoque.

Gerencia armazenamento local, geração autônoma (via extração direta do ERP PCP)
e leitura colunar de snapshots Parquet em `settings.SNAPSHOTS_DIR`.

Tabelas mantidas em cada diretório `snapshot_*/`:
  - `ordens.parquet`
  - `cons.parquet`
  - `estoque.parquet`
  - `apoio_compras.parquet`
  - `_sync_meta.json` (metadados de versão, origem e integridade)
"""

from datetime import datetime
import json
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import polars as pl

if __package__:
    from . import settings
else:
    import settings

TABELAS_NECESSARIAS: Tuple[str, ...] = ("ordens", "cons", "estoque")
TABELAS_SNAPSHOT: Tuple[str, ...] = ("ordens", "cons", "estoque", "apoio_compras")
TABELAS_SINCRONIZAR: Tuple[str, ...] = TABELAS_SNAPSHOT
ARQUIVOS_PERMITIDOS: Tuple[str, ...] = tuple(f"{t}.parquet" for t in TABELAS_SNAPSHOT) + ("_sync_meta.json",)
ARQUIVOS_SINCRONIZAR: Tuple[str, ...] = ARQUIVOS_PERMITIDOS


def _mtime(p: Path) -> float:
    """Retorna o timestamp da modificação mais recente entre os arquivos Parquet coletados de uma pasta ou arquivo."""
    if p.is_dir():
        arquivos = [f.stat().st_mtime for f in p.glob("*.parquet") if not f.name.startswith("_")]
        return max(arquivos) if arquivos else p.stat().st_mtime
    return p.stat().st_mtime


def _normalizar_nome_snapshot(nome: Optional[str]) -> str:
    bruto = str(nome or settings.SNAPSHOT_PADRAO_NOME or "snapshot_Geral").strip()
    if not bruto:
        bruto = "snapshot_Geral"
    if not bruto.startswith("snapshot_"):
        bruto = f"snapshot_{bruto}"
    return bruto


def limpar_arquivos_desnecessarios(snapshot_dir: Optional[Path] = None) -> List[str]:
    """
    Remove arquivos `.pkl` legados e tabelas `.parquet` não consumidas pelo Ver Estoque
    (mantendo estritamente `ordens.parquet`, `cons.parquet`, `estoque.parquet`,
    `apoio_compras.parquet`, `_sync_meta.json` e caches internos `_cons_*`).
    """
    base_dir = snapshot_dir or settings.SNAPSHOTS_DIR
    removidos: List[str] = []

    if not base_dir.exists():
        return removidos

    for f in base_dir.glob("*.pkl"):
        try:
            f.unlink()
            removidos.append(f.name)
            print(f"[LIMPEZA] Arquivo .pkl legado removido: {f.name}")
        except Exception as e:
            print(f"[LIMPEZA] Aviso ao remover {f.name}: {e}")

    for pasta in base_dir.glob("snapshot_*"):
        if not pasta.is_dir():
            continue
        for arq in list(pasta.iterdir()):
            if arq.is_file() and arq.name not in ARQUIVOS_PERMITIDOS and not arq.name.startswith("_cons_"):
                try:
                    arq.unlink()
                    removidos.append(f"{pasta.name}/{arq.name}")
                    print(f"[LIMPEZA] Arquivo desnecessário removido: {pasta.name}/{arq.name}")
                except Exception as e:
                    print(f"[LIMPEZA] Aviso ao remover {pasta.name}/{arq.name}: {e}")

    return removidos


def salvar_snapshot_parquet(
    dfs: Dict[str, Any],
    nome_snapshot: Optional[str] = None,
    snapshot_dir: Optional[Path] = None,
    duracao_extracao_seg: Optional[float] = None,
    origem: str = "extracao_local",
    limpar_desnecessarios: bool = True,
) -> Tuple[Path, Dict[str, Any]]:
    """
    Persiste as tabelas do snapshot em formato Parquet (compressão Zstandard) com escrita atômica em 2 fases:
      1. Grava e valida todas as tabelas em `_{tabela}.parquet.tmp`.
      2. Substitui os arquivos finais atomicamente e atualiza `_sync_meta.json`.
    Em qualquer erro na fase 1, remove os `.tmp` e preserva o snapshot anterior intacto.
    """
    if not dfs:
        raise ValueError("Dicionário 'dfs' vazio para persistência de snapshot.")

    for t_obrig in TABELAS_NECESSARIAS:
        df_t = dfs.get(t_obrig)
        if df_t is None or len(df_t) == 0:
            raise ValueError(f"Tabela obrigatória '{t_obrig}' ausente ou vazia no snapshot.")

    if "apoio_compras" in dfs and dfs["apoio_compras"] is not None and len(dfs["apoio_compras"]) == 0:
        raise ValueError("Tabela 'apoio_compras' está vazia no snapshot.")

    base_dir = Path(snapshot_dir) if snapshot_dir is not None else settings.SNAPSHOTS_DIR
    base_dir.mkdir(parents=True, exist_ok=True)
    pasta_nome = _normalizar_nome_snapshot(nome_snapshot)
    dest_dir = base_dir / pasta_nome
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Fase 1: Grava e valida arquivos temporários sem tocar os arquivos finais
    preparados: List[Tuple[str, Path, Path, int]] = []
    try:
        for tabela in TABELAS_SNAPSHOT:
            valor = dfs.get(tabela)
            if valor is None:
                continue

            dest_path = dest_dir / f"{tabela}.parquet"
            tmp_path = dest_dir / f"_{tabela}.parquet.tmp"

            if isinstance(valor, pl.DataFrame):
                pl_df = valor
            elif isinstance(valor, pd.DataFrame):
                pl_df = pl.from_pandas(valor.fillna("").astype(str))
            else:
                continue

            pl_df.write_parquet(tmp_path, compression="zstd")
            _ = pl.read_parquet(tmp_path, n_rows=1)
            preparados.append((tabela, tmp_path, dest_path, len(pl_df)))
    except Exception:
        for _, tmp_path, _, _ in preparados:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
        for tmp_orphan in dest_dir.glob("_*.parquet.tmp"):
            try:
                tmp_orphan.unlink()
            except OSError:
                pass
        raise

    # Fase 2: Swap atômico e metadados
    tabelas_gravadas = set()
    tabelas_meta: Dict[str, Any] = {}
    mtimes: List[float] = []

    for tabela, tmp_path, dest_path, total_linhas in preparados:
        os.replace(tmp_path, dest_path)
        tabelas_gravadas.add(tabela)
        st = dest_path.stat()
        mtimes.append(st.st_mtime)
        tabelas_meta[f"{tabela}.parquet"] = {
            "tamanho": st.st_size,
            "linhas": total_linhas,
            "mtime": st.st_mtime,
            "data": datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M:%S"),
        }

    # Remove arquivos .parquet órfãos (exceto caches internos '_')
    for p_existente in dest_dir.glob("*.parquet"):
        if not p_existente.name.startswith("_") and p_existente.stem not in tabelas_gravadas:
            try:
                p_existente.unlink()
            except OSError:
                pass

    agora_ts = time.time()
    ts_max = max(mtimes) if mtimes else agora_ts
    dt_str = datetime.fromtimestamp(ts_max).strftime("%d/%m/%Y %H:%M:%S")
    meta_content: Dict[str, Any] = {
        "snapshot_nome": pasta_nome,
        "origem": origem,
        "data_snapshot": dt_str,
        "timestamp_snapshot": ts_max,
        "data_coleta": datetime.fromtimestamp(agora_ts).strftime("%d/%m/%Y %H:%M:%S"),
        "timestamp_coleta": agora_ts,
        "pkl_mtime": ts_max,
        "mtime": ts_max,
        "tabelas": tabelas_meta,
    }
    if duracao_extracao_seg is not None:
        meta_content["duracao_extracao_seg"] = round(float(duracao_extracao_seg), 2)

    meta_file = dest_dir / "_sync_meta.json"
    meta_tmp = dest_dir / "_sync_meta.json.tmp"
    with open(meta_tmp, "w", encoding="utf-8") as f_meta:
        json.dump(meta_content, f_meta, indent=2, ensure_ascii=False)
    os.replace(meta_tmp, meta_file)

    if limpar_desnecessarios:
        limpar_arquivos_desnecessarios(base_dir)

    print(
        f"[{datetime.now().strftime('%H:%M:%S')}] Snapshot '{pasta_nome}' salvo localmente em {dest_dir} "
        f"({len(preparados)} tabelas)."
    )
    return dest_dir, meta_content


def gerar_snapshot_local(
    usuario: Optional[str] = None,
    senha: Optional[str] = None,
    nome_snapshot: Optional[str] = None,
    max_workers: Optional[int] = None,
    limpar_desnecessarios: bool = True,
) -> Dict[str, Any]:
    """
    Executa a extração direta no ERP PCP e persiste atomicamente o snapshot Parquet local.
    """
    if __package__:
        from . import extrator
    else:
        import extrator

    dfs, duracao = extrator.extrair_dados_erp(
        usuario=usuario,
        senha=senha,
        max_workers=max_workers,
    )
    dest_dir, meta = salvar_snapshot_parquet(
        dfs=dfs,
        nome_snapshot=nome_snapshot,
        snapshot_dir=settings.SNAPSHOTS_DIR,
        duracao_extracao_seg=duracao,
        origem="extracao_local",
        limpar_desnecessarios=False,
    )
    removidos = limpar_arquivos_desnecessarios(settings.SNAPSHOTS_DIR) if limpar_desnecessarios else []

    return {
        "sucesso": True,
        "origem": "extracao_local",
        "snapshot_nome": dest_dir.name,
        "caminho": str(dest_dir),
        "data_snapshot": meta["data_snapshot"],
        "timestamp_snapshot": meta["timestamp_snapshot"],
        "duracao_extracao_seg": round(float(duracao), 2),
        "tabelas": meta["tabelas"],
        "removidos": removidos,
        "mensagem": (
            f"Snapshot '{dest_dir.name}' gerado localmente em {duracao:.2f}s "
            f"({len(meta['tabelas'])} tabelas)."
        ),
    }


def listar_snapshots(deduplicar: bool = True) -> List[Path]:
    """
    Retorna a lista de diretórios de snapshots válidos contendo as tabelas Parquet necessárias,
    ordenados do mais recente para o mais antigo.
    """
    cands: List[Path] = []
    if not settings.SNAPSHOTS_DIR.exists():
        return cands

    for p in settings.SNAPSHOTS_DIR.glob("snapshot_*"):
        if p.is_dir():
            tabelas_locais = {f.stem for f in p.glob("*.parquet")}
            if all(t in tabelas_locais for t in TABELAS_NECESSARIAS):
                cands.append(p)

    return sorted(cands, key=_mtime, reverse=True)


def localizar_snapshot(
    nome: Optional[str] = None,
    tentar_gerar: bool = True,
    tentar_sync: Optional[bool] = None,
) -> Path:
    """
    Localiza o diretório de snapshot a ser utilizado.
    Se nenhum existir localmente e `tentar_gerar=True`, gera o snapshot localmente a partir do ERP PCP.
    (`tentar_sync` é aceito como alias retrocompatível de `tentar_gerar`.)
    """
    deve_gerar = tentar_gerar if tentar_sync is None else bool(tentar_sync)
    cands = listar_snapshots()
    if not cands and deve_gerar:
        print("[SNAPSHOT] Nenhum snapshot Parquet local encontrado. Executando extração local do ERP...")
        gerar_snapshot_local()
        cands = listar_snapshots()

    if not cands:
        raise FileNotFoundError(
            f"Nenhum snapshot Parquet válido encontrado em {settings.SNAPSHOTS_DIR}. "
            "Execute a extração local do ERP para gerar o snapshot inicial."
        )

    if nome:
        for p in cands:
            if p.name == nome or p.stem == nome:
                return p

    return cands[0]


def obter_metadados_snapshot(path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Recupera os metadados do snapshot coletado a partir de `_sync_meta.json` ou dos arquivos Parquet essenciais.
    Retorna um dicionário contendo:
      - data_snapshot: str formatada ("DD/MM/YYYY HH:MM:SS")
      - timestamp_snapshot: float
      - data_coleta: str formatada ("DD/MM/YYYY HH:MM:SS")
      - snapshot_nome: str
      - tabelas: dict
    """
    path = path or localizar_snapshot()
    meta_file = path / "_sync_meta.json"
    meta: Dict[str, Any] = {}

    if meta_file.exists():
        try:
            with open(meta_file, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception as e:
            print(f"[SNAPSHOT] Aviso ao ler '{meta_file.name}': {e}")
            meta = {}

    mtime_arquivos = _mtime(path)

    data_str = meta.get("data_snapshot") or meta.get("data_hora") or meta.get("data_atualizacao")
    ts_snapshot = meta.get("timestamp_snapshot") or meta.get("mtime")

    if mtime_arquivos > 0 and (not data_str or not ts_snapshot or mtime_arquivos > (float(ts_snapshot) + 10.0)):
        ts_snapshot = mtime_arquivos
        data_str = datetime.fromtimestamp(ts_snapshot).strftime("%d/%m/%Y %H:%M:%S")
        try:
            meta["snapshot_nome"] = path.name
            meta["data_snapshot"] = data_str
            meta["timestamp_snapshot"] = ts_snapshot
            meta["pkl_mtime"] = ts_snapshot
            meta["mtime"] = ts_snapshot
            if "data_coleta" not in meta:
                meta["data_coleta"] = datetime.fromtimestamp(path.stat().st_mtime).strftime("%d/%m/%Y %H:%M:%S")
            with open(meta_file, "w", encoding="utf-8") as f_out:
                json.dump(meta, f_out, indent=2, ensure_ascii=False)
        except Exception as e_w:
            print(f"[SNAPSHOT] Aviso ao atualizar '{meta_file.name}': {e_w}")

    if not data_str and ts_snapshot:
        data_str = datetime.fromtimestamp(ts_snapshot).strftime("%d/%m/%Y %H:%M:%S")

    if not data_str:
        data_str = datetime.fromtimestamp(mtime_arquivos).strftime("%d/%m/%Y %H:%M:%S")

    return {
        "snapshot_nome": meta.get("snapshot_nome", path.name),
        "origem": meta.get("origem", "extracao_local"),
        "data_snapshot": data_str,
        "timestamp_snapshot": ts_snapshot or mtime_arquivos,
        "data_coleta": meta.get("data_coleta") or data_str,
        "tabelas": meta.get("tabelas", {}),
    }


def data_snapshot(path: Optional[Path] = None) -> str:
    """Retorna a data e hora formatada dos metadados do snapshot coletado."""
    meta = obter_metadados_snapshot(path)
    return meta["data_snapshot"]


def carregar_snapshot(path: Optional[Path] = None) -> Tuple[Dict[str, pd.DataFrame], Path]:
    """
    Carrega as tabelas essenciais do snapshot como dicionário de DataFrames Pandas
    lidos diretamente de arquivos Parquet via Polars. Retorna `(dfs, caminho_usado)`.
    """
    path = path or localizar_snapshot()
    if not path.is_dir():
        raise ValueError(f"O snapshot em '{path}' deve ser um diretório com arquivos Parquet.")

    dfs: Dict[str, pd.DataFrame] = {}
    for t in TABELAS_NECESSARIAS:
        pqt_file = path / f"{t}.parquet"
        if not pqt_file.exists():
            raise FileNotFoundError(f"Snapshot '{path.name}' incompleto: tabela '{t}.parquet' não encontrada.")
        dfs[t] = pl.read_parquet(pqt_file).to_pandas()

    for pqt_file in path.glob("*.parquet"):
        stem = pqt_file.stem
        if stem not in dfs and not stem.startswith("_"):
            try:
                dfs[stem] = pl.read_parquet(pqt_file).to_pandas()
            except Exception as exc_extra:
                print(f"[SNAPSHOT] Aviso ao carregar tabela adicional '{pqt_file.name}': {exc_extra}")

    return dfs, path
