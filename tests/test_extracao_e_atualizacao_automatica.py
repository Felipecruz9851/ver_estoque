"""
Testes unitários e de integração para a extração autônoma do ERP PCP (`extrator.py`),
persistência de snapshots (`snapshots.py`) e atualização automática a cada 30 min (`atualizador.py`).
"""

import json
import sys
import threading
import time
from pathlib import Path

import pandas as pd
import polars as pl
import pytest
from fastapi.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "backend"))

import atualizador
import extrator
import main as api_main
import scraper
import service
import settings
import snapshots


def _criar_dfs_sinteticos() -> dict:
    ordens = pl.DataFrame(
        {
            "Fábrica": ["CADEIRAS"],
            "Cliente": ["CLIENTE TESTE"],
            "Ordem": ["5001"],
            "Pedido": ["12345"],
            "Item": ["1PRODUTO"],
            "Descrição do Item": ["PRODUTO FINAL TESTE"],
            "Saldo": ["2,000"],
            "Representante": ["100"],
            "Entrega Pedido": ["20/12/2026"],
            "Data Abertura": ["18/12/2026"],
            "Data Entrega": ["19/12/2026"],
        }
    )
    cons = pl.DataFrame(
        {
            "Tipo": ["C"],
            "Grupo": ["3000"],
            "Item": ["3COMP-UN"],
            "Local Estoque": ["ALMOX"],
            "Baixa": ["S"],
            "Situação": ["L"],
            "Den. Item": ["COMPONENTE TESTE"],
            "Consumo": ["4,000"],
            "Local Prod.": ["CADEIRAS"],
            "OP": ["5001"],
            "Familia": ["FNC"],
        }
    )
    estoque = pl.DataFrame(
        {
            "Item": ["3COMP-UN"],
            "Descrição": ["COMPONENTE TESTE"],
            "FAM": ["FNC"],
            "Sit.": ["L"],
            "Local - Sit": ["ALMOX - L"],
            "Qtde.": ["10,000"],
            "Local Prod.": ["CADEIRAS"],
            "Sofre Baixa?": ["S"],
        }
    )
    apoio_compras = pl.DataFrame(
        {
            "Item": ["3COMP"],
            "Descrição": ["COMPONENTE TESTE"],
            "Baixa": ["S"],
            "Família": ["FNC"],
            "OC": ["0"],
        }
    )
    return {
        "ordens": ordens,
        "cons": cons,
        "estoque": estoque,
        "apoio_compras": apoio_compras,
    }


def test_gerar_tarefas_contem_apenas_grupos_ver_estoque():
    ext = extrator.ExtratorERP(username="usr", password="pwd")
    try:
        tarefas = ext.gerar_tarefas()
    finally:
        ext.close()

    grupos = {t["grupo"] for t in tarefas}
    assert grupos == {"apoio_compras", "ordens", "cons", "estoque"}
    assert not (grupos & {"conf", "apont", "estoque_R"})

    apoio_fams = [t["data"]["familia"] for t in tarefas if t["grupo"] == "apoio_compras"]
    assert len(apoio_fams) == len(settings.FAMILIAS_EXTRACAO) == 38

    locais_esperados = settings.obter_locais_extracao()
    ordens_locais = [t["data"]["local[]"] for t in tarefas if t["grupo"] == "ordens"]
    cons_locais = [t["data"]["local[]"] for t in tarefas if t["grupo"] == "cons"]
    assert ordens_locais == locais_esperados
    assert cons_locais == locais_esperados

    estoque_sits = [t["data"]["situacao"] for t in tarefas if t["grupo"] == "estoque"]
    assert estoque_sits == ["L", "I"]
    assert [t["ordem_idx"] for t in tarefas] == list(range(len(tarefas)))


def test_extract_table_lxml_headers_duplicados_vazio_e_erro():
    html_ok = """
    <html><body>
      <table border="1">
        <tr><th>Item</th><th>Item</th><th>Qtde</th></tr>
        <tr><td>3A</td><td>3A-DUP</td><td>10,000</td></tr>
      </table>
    </body></html>
    """
    df = extrator._extract_table(html_ok)
    assert df.columns == ["Item", "Item_1", "Qtde"]
    assert df.to_dicts() == [{"Item": "3A", "Item_1": "3A-DUP", "Qtde": "10,000"}]

    html_vazio = "<html><body><div>Nenhum registro encontrado para o filtro.</div></body></html>"
    df_vazio = extrator._extract_table(html_vazio)
    assert df_vazio.is_empty()

    with pytest.raises(extrator.TabelaAusenteError):
        extrator._extract_table("<html><body><p>Resposta inesperada sem tabela</p></body></html>")


def test_juntar_tabelas_sanitiza_ordem_e_valida_integridade():
    df_ord_1 = pl.DataFrame({"Ordem": ["2001212  if ($exibir_codbar..."], "Item": ["1A"]})
    df_ord_2 = pl.DataFrame({"Ordem": [" 2001213 "], "Item": ["1B"], "Extra": ["X"]})
    df_cons = pl.DataFrame({"OP": ["2001212"], "Item": ["3X"], "Consumo": ["1"]})
    df_est = pl.DataFrame({"Item": ["3X"], "Qtde.": ["5"]})
    df_apoio = pl.DataFrame({"Item": ["3X"], "Baixa": ["S"]})

    dfs = extrator.juntar_tabelas(
        [
            (df_ord_1, "ordens"),
            (df_ord_2, "ordens"),
            (df_cons, "cons"),
            (df_est, "estoque"),
            (df_apoio, "apoio_compras"),
        ]
    )
    assert set(dfs.keys()) == {"ordens", "cons", "estoque", "apoio_compras"}
    assert dfs["ordens"]["Ordem"].to_list() == ["2001212", "2001213"]

    extrator.validar_integridade_dfs(dfs)

    dfs_sem_apoio = {k: v for k, v in dfs.items() if k != "apoio_compras"}
    with pytest.raises(RuntimeError, match="grupo\\(s\\) ausente\\(s\\)"):
        extrator.validar_integridade_dfs(dfs_sem_apoio)

    dfs_vazio = {**dfs, "cons": pl.DataFrame()}
    with pytest.raises(RuntimeError, match="vazia"):
        extrator.validar_integridade_dfs(dfs_vazio)


def test_salvar_snapshot_parquet_atomico_e_preserva_anterior_em_falha(tmp_path, monkeypatch):
    dfs_1 = _criar_dfs_sinteticos()
    dest_dir, meta_1 = snapshots.salvar_snapshot_parquet(
        dfs=dfs_1,
        nome_snapshot="snapshot_Geral",
        snapshot_dir=tmp_path,
        duracao_extracao_seg=3.5,
    )
    assert meta_1["origem"] == "extracao_local"
    assert (dest_dir / "_sync_meta.json").exists()
    assert pl.read_parquet(dest_dir / "ordens.parquet")["Ordem"][0] == "5001"

    # Simula falha no meio da fase 1 ao escrever tabela subsequente
    def _write_falha(*args, **kwargs):
        raise OSError("Disco cheio simulado")

    dfs_2 = _criar_dfs_sinteticos()
    dfs_2["ordens"] = dfs_2["ordens"].with_columns(pl.lit("9999").alias("Ordem"))
    monkeypatch.setattr(pl.DataFrame, "write_parquet", _write_falha)

    with pytest.raises(OSError, match="Disco cheio simulado"):
        snapshots.salvar_snapshot_parquet(
            dfs=dfs_2,
            nome_snapshot="snapshot_Geral",
            snapshot_dir=tmp_path,
        )

    monkeypatch.undo()
    assert pl.read_parquet(dest_dir / "ordens.parquet")["Ordem"][0] == "5001"
    assert list(dest_dir.glob("_*.parquet.tmp")) == []


def test_gerar_snapshot_local_e_executar_atualizacao_completa(tmp_path, monkeypatch):
    snap_dir = tmp_path / "snapshots"
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "DATA_DIR", data_dir)
    monkeypatch.setattr(settings, "SNAPSHOTS_DIR", snap_dir)
    monkeypatch.setattr(settings, "OC_CACHE_FILE", data_dir / "oc_abertas_cache.pkl")
    monkeypatch.setattr(settings, "TECIDOS_CUSTOMIZADOS_CACHE_FILE", data_dir / "tecidos_customizados_cache.pkl")

    for attr in (
        "_cache_cons",
        "_cache_raw_dfs",
        "_cache_timestamp",
        "_cache_data_calculo",
        "_cache_snapshot_nome",
        "_cache_data_snapshot",
        "_cache_data_oc",
        "_enriquecimento",
        "_cache_familias_3",
        "_cache_locais_componentes_p",
    ):
        monkeypatch.setattr(service, attr, getattr(service, attr))

    dfs_fake = _criar_dfs_sinteticos()
    monkeypatch.setattr(extrator, "extrair_dados_erp", lambda **kwargs: (dfs_fake, 0.42))
    monkeypatch.setattr(
        scraper,
        "carregar_ou_atualizar_intranet_concorrente",
        lambda *args, **kwargs: ([], []),
    )
    monkeypatch.setattr(scraper, "obter_data_cache_oc", lambda: "18/12/2026 06:30:00")

    sess = service.obter_sessao("sess_teste_refresh")
    with sess.lock:
        sess.cache_view_itens[("dummy",)] = (pd.DataFrame(), {}, 0)

    res = service.executar_atualizacao_completa(
        forcar_oc=True,
        aquecer_fila=True,
        origem="teste_unitario",
    )

    assert res["sucesso"] is True
    assert res["snapshot"] == "snapshot_Geral"
    assert res["duracao_extracao_seg"] == 0.42
    assert res["total_linhas_cons"] == 1
    assert service._cache_cons is not None
    assert service._cache_snapshot_nome == "snapshot_Geral"
    assert service._cache_data_snapshot != ""
    assert len(sess.cache_view_itens) == 0


def test_atualizador_automatico_intervalo_padrao_30_min():
    assert settings.AUTO_REFRESH_INTERVAL_SECONDS == 1800
    inst = atualizador.AtualizadorAutomatico(
        executar_ciclo_fn=lambda **kw: {"sucesso": True},
        obter_info_carregamento_fn=service.obter_info_carregamento,
    )
    status = inst.obter_status()
    assert status["intervalo_segundos"] == 1800
    assert status["intervalo_minutos"] == 30.0


def test_atualizador_automatico_execucao_periodica_e_parada_limpa():
    eventos = []
    ev_duas = threading.Event()

    def _ciclo(usuario=None, senha=None, origem="manual"):
        eventos.append((origem, time.perf_counter()))
        if len(eventos) >= 2:
            ev_duas.set()
        return {"sucesso": True, "origem": origem}

    inst = atualizador.AtualizadorAutomatico(
        executar_ciclo_fn=_ciclo,
        intervalo_segundos=1,
        startup_delay_segundos=0.01,
        run_on_startup=True,
    )
    # Usa intervalo sub-segundo diretamente para testar ciclo rápido sem esperar 1s
    inst.intervalo_segundos = 0.05  # type: ignore[assignment]
    try:
        assert inst.iniciar() is True
        assert inst.iniciar() is False  # idempotente
        assert ev_duas.wait(timeout=3.0), "Agendador não executou 2 ciclos dentro do timeout"
        time.sleep(0.03)
        status = inst.obter_status()
        assert status["ativo"] is True
        assert status["total_sucessos"] >= 2
        assert status["total_falhas"] == 0
        assert status["ultima_origem"] == "agendado_30m"
    finally:
        inst.parar(timeout=3.0)

    assert inst.obter_status()["ativo"] is False


def test_atualizador_automatico_single_flight_e_resiliencia_a_erro():
    entrou = threading.Event()
    liberar = threading.Event()
    chamadas = []

    def _ciclo(usuario=None, senha=None, origem="manual"):
        chamadas.append(origem)
        if len(chamadas) == 1:
            entrou.set()
            liberar.wait(timeout=2.0)
            raise RuntimeError("Erro simulado no ciclo 1")
        return {"sucesso": True, "origem": origem}

    inst = atualizador.AtualizadorAutomatico(
        executar_ciclo_fn=_ciclo,
        intervalo_segundos=1,
        startup_delay_segundos=0.0,
        run_on_startup=True,
    )

    t1 = threading.Thread(target=lambda: inst.executar_agora(origem="bg1", background=False))
    t1.start()
    assert entrou.wait(timeout=2.0)

    # Segunda chamada simultânea não pode iniciar outra execução paralela
    res_concorrente = inst.executar_agora(origem="bg2", background=True)
    assert res_concorrente["iniciado"] is False
    assert res_concorrente["em_execucao"] is True

    liberar.set()
    t1.join(timeout=2.0)

    status_erro = inst.obter_status()
    assert status_erro["ultimo_sucesso"] is False
    assert "Erro simulado no ciclo 1" in (status_erro["ultimo_erro"] or "")
    assert status_erro["total_falhas"] == 1

    # Ciclo seguinte deve recuperar normalmente
    res_ok = inst.executar_agora(origem="manual_pos_erro", background=False)
    assert res_ok["sucesso"] is True
    assert inst.obter_status()["ultimo_sucesso"] is True
    assert inst.obter_status()["total_sucessos"] == 1


def test_api_endpoints_atualizacao_status_e_executar(monkeypatch):
    monkeypatch.setattr(settings, "AUTO_REFRESH_ENABLED", False)
    monkeypatch.setattr(service, "aquecer_cache_inicial", lambda: None)

    monkeypatch.setattr(
        service,
        "obter_status_atualizacao",
        lambda: {
            "ativo": False,
            "intervalo_segundos": 1800,
            "intervalo_minutos": 30.0,
            "em_execucao": False,
        },
    )
    monkeypatch.setattr(
        service,
        "disparar_atualizacao_completa",
        lambda origem="manual", background=True, **kw: {
            "sucesso": True,
            "iniciado": bool(background),
            "origem": origem,
            "mensagem": "ok",
        },
    )

    with TestClient(api_main.app) as client:
        r_status = client.get("/ver_estoque/api/atualizacao/status")
        assert r_status.status_code == 200
        assert r_status.json()["intervalo_segundos"] == 1800

        r_exec = client.post("/ver_estoque/api/atualizacao/executar?background=true")
        assert r_exec.status_code == 200
        assert r_exec.json()["sucesso"] is True
        assert r_exec.json()["origem"] == "api_rest"

        r_rpc_status = client.post(
            "/ver_estoque/api/call/obter_status_atualizacao",
            json={"payload": {}},
        )
        assert r_rpc_status.status_code == 200
        assert r_rpc_status.json()["intervalo_minutos"] == 30.0

        r_rpc_exec = client.post(
            "/ver_estoque/api/call/executar_atualizacao_completa",
            json={"payload": {"background": False}},
        )
        assert r_rpc_exec.status_code == 200
        assert r_rpc_exec.json()["sucesso"] is True
        assert r_rpc_exec.json()["origem"] == "rpc"


def test_settings_sem_credenciais_hardcoded_e_carrega_dotenv(tmp_path, monkeypatch):
    import os
    import re

    conteudo_settings = (BASE_DIR / "backend" / "settings.py").read_text(encoding="utf-8")
    assert 'os.environ.get("VER_ESTOQUE_INTRANET_USER", "").strip()' in conteudo_settings
    assert 'os.environ.get("VER_ESTOQUE_INTRANET_PASS", "")' in conteudo_settings
    assert not re.search(
        r'VER_ESTOQUE_INTRANET_(?:USER|PASS)"\s*,\s*"[^"]+"', conteudo_settings
    )

    env_file = tmp_path / ".env"
    env_file.write_text(
        "# Comentário de teste\n"
        "VER_ESTOQUE_INTRANET_USER='usuario.teste'\n"
        'export VER_ESTOQUE_INTRANET_PASS="senha#teste"\n'
        "VER_ESTOQUE_VAR_EXTRA=valor_extra\n",
        encoding="utf-8",
    )

    monkeypatch.delenv("VER_ESTOQUE_INTRANET_USER", raising=False)
    monkeypatch.delenv("VER_ESTOQUE_INTRANET_PASS", raising=False)
    monkeypatch.setenv("VER_ESTOQUE_VAR_EXTRA", "ja_definida_no_so")

    settings._carregar_dotenv([env_file])

    assert os.environ["VER_ESTOQUE_INTRANET_USER"] == "usuario.teste"
    assert os.environ["VER_ESTOQUE_INTRANET_PASS"] == "senha#teste"
    assert os.environ["VER_ESTOQUE_VAR_EXTRA"] == "ja_definida_no_so"
