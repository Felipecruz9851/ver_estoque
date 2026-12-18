"""
Teste de integração e regressão para o mecanismo nativo de snapshots Parquet locais.
Valida:
1. Persistência atômica de snapshots Parquet e limpeza de arquivos .pkl/órfãos.
2. Preservação do snapshot existente em caso de falha na gravação/validação.
3. Leitura e integridade das tabelas via Polars sobre o snapshot local.
4. Funcionamento de calc_data(dfs) do motor de regras de negócio.
"""

import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import polars as pl
import pytest

# Adiciona backend ao sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "backend"))

from snapshots import (
    TABELAS_NECESSARIAS,
    carregar_snapshot,
    data_snapshot,
    limpar_arquivos_desnecessarios,
    listar_snapshots,
    salvar_snapshot_parquet,
)
from calculo import calc_data


def test_salvamento_atomico_e_limpeza(tmp_path):
    print("=== 1. Testando Salvamento Atômico Parquet e Limpeza ===")
    legado_pkl = tmp_path / "snapshot_Geral.pkl"
    legado_pkl.write_bytes(b"pkl-legado")

    pasta_snap = tmp_path / "snapshot_Geral"
    pasta_snap.mkdir(parents=True, exist_ok=True)
    (pasta_snap / "conf.parquet").write_bytes(b"orfao")
    (pasta_snap / "tabela_extra.tmp").write_bytes(b"tmp")

    dfs_fake = {
        "ordens": pl.DataFrame({"Ordem": ["100"], "Item": ["1ITEM"], "Saldo": ["2"]}),
        "cons": pl.DataFrame({"OP": ["100"], "Item": ["3COMP"], "Consumo": ["4"], "Tipo": ["C"]}),
        "estoque": pd.DataFrame({"Item": ["3COMP"], "Local - Sit": ["ALMOX - L"], "Qtde.": ["10"]}),
        "apoio_compras": pl.DataFrame({"Item": ["3COMP"], "Baixa": ["S"], "Família": ["FNC"]}),
    }

    dest_dir, meta = salvar_snapshot_parquet(
        dfs=dfs_fake,
        nome_snapshot="snapshot_Geral",
        snapshot_dir=tmp_path,
        duracao_extracao_seg=1.25,
        limpar_desnecessarios=True,
    )

    assert dest_dir == pasta_snap
    assert meta["origem"] == "extracao_local"
    assert (pasta_snap / "_sync_meta.json").exists()
    for t in ("ordens", "cons", "estoque", "apoio_compras"):
        assert (pasta_snap / f"{t}.parquet").exists()

    assert not legado_pkl.exists(), "Arquivo .pkl legado deveria ter sido removido."
    assert not (pasta_snap / "conf.parquet").exists(), "Tabela órfã deveria ter sido removida."
    assert not (pasta_snap / "tabela_extra.tmp").exists(), "Arquivo temporário deveria ter sido removido."

    meta_lido = json.loads((pasta_snap / "_sync_meta.json").read_text(encoding="utf-8"))
    assert meta_lido["duracao_extracao_seg"] == 1.25


def test_preserva_snapshot_em_falha(tmp_path):
    print("\n=== 2. Testando Preservação do Snapshot em Caso de Erro ===")
    dfs_valido = {
        "ordens": pl.DataFrame({"Ordem": ["101"], "Item": ["1ITEM"], "Saldo": ["5"]}),
        "cons": pl.DataFrame({"OP": ["101"], "Item": ["3COMP"], "Consumo": ["2"], "Tipo": ["C"]}),
        "estoque": pl.DataFrame({"Item": ["3COMP"], "Local - Sit": ["ALMOX - L"], "Qtde.": ["7"]}),
    }
    dest_dir, _ = salvar_snapshot_parquet(
        dfs=dfs_valido,
        nome_snapshot="snapshot_Geral",
        snapshot_dir=tmp_path,
        limpar_desnecessarios=False,
    )

    dfs_invalido = {
        "ordens": pl.DataFrame({"Ordem": ["999"], "Item": ["1NOVO"], "Saldo": ["1"]}),
        "cons": pl.DataFrame({"OP": [], "Item": [], "Consumo": [], "Tipo": []}),
        "estoque": pl.DataFrame({"Item": ["3COMP"], "Local - Sit": ["ALMOX - L"], "Qtde.": ["9"]}),
    }

    with pytest.raises(ValueError, match="ausente ou vazia"):
        salvar_snapshot_parquet(
            dfs=dfs_invalido,
            nome_snapshot="snapshot_Geral",
            snapshot_dir=tmp_path,
            limpar_desnecessarios=False,
        )

    assert len(pl.read_parquet(dest_dir / "ordens.parquet")) == 1
    assert pl.read_parquet(dest_dir / "ordens.parquet")["Ordem"][0] == "101"
    assert list(dest_dir.glob("_*.parquet.tmp")) == []


def test_listagem_e_carregamento():
    print("\n=== 3. Testando Listagem e Carregamento de Snapshot ===")
    snaps = listar_snapshots()
    print("Snapshots Parquet válidos disponíveis:", [p.name for p in snaps])
    assert len(snaps) > 0, "Nenhum snapshot Parquet válido encontrado."

    dfs, caminho = carregar_snapshot()
    print(f"Snapshot carregado: {caminho.name}")
    print(f"Data formatada do snapshot: {data_snapshot(caminho)}")

    for t in TABELAS_NECESSARIAS:
        assert t in dfs, f"Tabela '{t}' não encontrada nos DataFrames carregados."
        df = dfs[t]
        assert len(df) > 0, f"Tabela '{t}' está vazia."
        print(f" - Tabela '{t}': {len(df)} linhas x {len(df.columns)} colunas.")


def test_motor_de_calculo():
    print("\n=== 4. Testando Execução do Motor de Cálculo (calc_data) ===")
    dfs, _ = carregar_snapshot()
    df_consumo = calc_data(dfs)
    assert df_consumo is not None
    assert len(df_consumo) > 0, "DataFrame de consumo retornado por calc_data está vazio."
    print(f"Sucesso: calc_data processado com sucesso gerando {len(df_consumo)} linhas de consumo.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        test_salvamento_atomico_e_limpeza(tmp / "t1")
        test_preserva_snapshot_em_falha(tmp / "t2")
    test_listagem_e_carregamento()
    test_motor_de_calculo()
    print("\nTODOS OS TESTES FORAM CONCLUÍDOS COM SUCESSO!")
