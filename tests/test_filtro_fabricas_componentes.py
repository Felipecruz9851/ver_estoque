"""
Suite de testes para o filtro de fábricas/locais dos componentes produzidos (Tipo P).
"""

import sys
from pathlib import Path
import pandas as pd

_backend_dir = str(Path(__file__).resolve().parent.parent / "backend")
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

import main  # noqa: E402
import service  # noqa: E402


def test_obter_locais_componentes_p():
    """Valida a extração ordenada de locais de produção dos componentes Tipo P."""
    locais = service.obter_locais_componentes_p()
    assert isinstance(locais, list)
    assert len(locais) > 0
    assert locais == sorted(locais)
    for loc in locais:
        assert isinstance(loc, str)
        assert loc == loc.strip().upper()
        assert loc != ""
    assert "CADEIRAS" in locais


def test_analisar_itens_finais_filtro_locais_componente():
    """Valida o recálculo do MRP ao filtrar por fábrica de componentes produzidos (ex: CADEIRAS)."""
    res_todos = service.analisar_itens_finais(filtros={}, page=0, page_size=20)
    assert "locais_componentes_p" in res_todos
    assert "CADEIRAS" in res_todos["locais_componentes_p"]

    total_geral = res_todos["metricas"]["total_itens_finais"]
    falta_geral = res_todos["metricas"]["total_com_falta"]

    # Filtro via lista: omite ordens sem nenhum componente da fábrica filtrada (0/0)
    res_cad = service.analisar_itens_finais(
        filtros={"locais_componente": ["CADEIRAS"]}, page=0, page_size=20
    )
    met_cad = res_cad["metricas"]
    assert 0 < met_cad["total_itens_finais"] <= total_geral
    assert met_cad["total_itens_finais"] == met_cad["total_disponiveis"] + met_cad["total_com_falta"]
    assert "saldo_disponiveis" in met_cad and "saldo_com_falta" in met_cad
    assert abs((met_cad["saldo_disponiveis"] + met_cad["saldo_com_falta"]) - met_cad["total_itens_avaliados"]) <= 0.01
    assert met_cad["total_com_falta"] <= falta_geral
    for it in res_cad["itens"]:
        assert it["total_componentes"] > 0

    # Filtro via string equivalente deve retornar exatamente o mesmo resultado
    res_cad_str = service.analisar_itens_finais(
        filtros={"locais_componente": "CADEIRAS"}, page=0, page_size=20
    )
    assert res_cad_str["metricas"] == met_cad

    # Filtro vazio ou "TODOS" equivale a sem filtro
    res_vazio = service.analisar_itens_finais(
        filtros={"locais_componente": []}, page=0, page_size=20
    )
    assert res_vazio["metricas"] == res_todos["metricas"]

    res_todos_str = service.analisar_itens_finais(
        filtros={"locais_componente": "TODOS"}, page=0, page_size=20
    )
    assert res_todos_str["metricas"] == res_todos["metricas"]

    # Modo Todas as OPs também respeita o filtro e omite OPs 0/0
    res_ops_todos = service.analisar_itens_finais(
        filtros={"todas_ops": True}, page=0, page_size=20
    )
    res_ops_cad = service.analisar_itens_finais(
        filtros={"todas_ops": True, "locais_componente": ["CADEIRAS"]}, page=0, page_size=20
    )
    met_ops_cad = res_ops_cad["metricas"]
    assert 0 < met_ops_cad["total_itens_finais"] <= res_ops_todos["metricas"]["total_itens_finais"]
    assert met_ops_cad["total_itens_finais"] == met_ops_cad["total_disponiveis"] + met_ops_cad["total_com_falta"]
    assert met_ops_cad["total_com_falta"] <= res_ops_todos["metricas"]["total_com_falta"]
    for it in res_ops_cad["itens"]:
        assert it["total_componentes"] > 0


def test_obter_detalhes_item_com_filtro_local_componente():
    """Valida que Detalhamento de Insumos retorna apenas componentes Tipo P da fábrica filtrada."""
    res = service.analisar_itens_finais(
        filtros={"status": "falta", "locais_componente": ["CADEIRAS"]},
        page=0,
        page_size=5,
    )
    if not res["itens"]:
        return

    alvo = res["itens"][0]
    detalhes = service.obter_detalhes_item_final(
        raiz_item_final=alvo["item_final"],
        raiz_pedido=alvo["pedido"],
        raiz_fabrica=alvo["fabrica"],
        locais_componente=["CADEIRAS"],
    )
    assert "erro" not in detalhes
    assert detalhes["total_faltando"] > 0
    for comp in detalhes["faltando"] + detalhes["disponiveis"]:
        assert str(comp["tipo"]).upper() == "P"
        assert str(comp.get("fabrica_componente") or comp.get("local_prod") or "").upper() == "CADEIRAS"


def test_obter_resumo_pedido_com_filtro_local_componente():
    """Valida que Resumo do Pedido respeita locais_componente (sem MPs e só grupos da fábrica)."""
    res = service.analisar_itens_finais(
        filtros={"status": "falta", "locais_componente": ["CADEIRAS"]},
        page=0,
        page_size=10,
    )
    alvo = next((it for it in res["itens"] if it.get("pedido")), None)
    if not alvo:
        return

    resumo = service.obter_resumo_pedido(
        pedido=alvo["pedido"],
        item_final=alvo["item_final"],
        fabrica=alvo["fabrica"],
        locais_componente=["CADEIRAS"],
    )
    assert "erro" not in resumo
    ger = resumo["gerencial_faltando"]
    assert ger.get("materias_primas", []) == []
    grupos = ger.get("componentes_por_fabrica", [])
    assert len(grupos) > 0
    for grp in grupos:
        assert str(grp.get("fabrica") or "").upper() == "CADEIRAS"


def test_obter_resumo_faltantes_com_filtro_local_componente():
    """Valida que Itens Faltantes respeita locais_componente."""
    res = service.obter_resumo_faltantes(
        filtros={"locais_componente": ["CADEIRAS"]},
    )
    assert res["grupos_comprados"] == []
    for grp in res["grupos_produzidos"]:
        assert str(grp.get("local") or "").upper() == "CADEIRAS"


def test_combinacao_familias_e_locais_componente_uniao():
    """Valida união (OR) quando familias (Tipo 3) e locais_componente (Tipo P) são combinados."""
    res_cst = service.analisar_itens_finais(
        filtros={"familias": ["CST"]}, page=0, page_size=20
    )
    res_cad = service.analisar_itens_finais(
        filtros={"locais_componente": ["CADEIRAS"]}, page=0, page_size=20
    )
    res_comb = service.analisar_itens_finais(
        filtros={"familias": ["CST"], "locais_componente": ["CADEIRAS"]},
        page=0,
        page_size=20,
    )

    tot_cst = res_cst["metricas"]["total_itens_finais"]
    tot_cad = res_cad["metricas"]["total_itens_finais"]
    tot_comb = res_comb["metricas"]["total_itens_finais"]
    disp_comb = res_comb["metricas"]["total_disponiveis"]
    falta_comb = res_comb["metricas"]["total_com_falta"]

    assert max(tot_cst, tot_cad) <= tot_comb <= tot_cst + tot_cad
    assert tot_comb == disp_comb + falta_comb
    assert falta_comb >= max(
        res_cst["metricas"]["total_com_falta"],
        res_cad["metricas"]["total_com_falta"],
    )
    for it in res_comb["itens"]:
        assert it["total_componentes"] > 0


def test_propagacao_multinivel_local_componente_sintetico(monkeypatch):
    """
    Valida propagação multinível em DataFrame sintético e omissão de ordens sem componentes (0/0):
    Raiz X -> intermediário Tipo P (CC FABRI01) -> folha Tipo P (CADEIRAS) + comprado 3XXX.
    Raiz Y -> apenas comprado 3XXX (sem componente CADEIRAS, deve ser omitida no filtro).
    """
    def _montar_df(estoque_intermediario: float, estoque_cad: float = 0.0) -> pd.DataFrame:
        dt_ab = pd.Timestamp("2026-12-10")
        dt_ent = pd.Timestamp("2026-12-20")
        base_x = {
            "Pedido": 999001,
            "Representante": "1",
            "Entrega Pedido": dt_ent,
            "Cliente": "CLIENTE TESTE",
            "Fábrica": "ESTOF UL",
            "Data Abertura": dt_ab,
            "Data Entrega": dt_ent,
            "Baixa": "S",
            "raiz_Item Final": "ITEM_RAIZ_X",
            "raiz_Cliente": "CLIENTE TESTE",
            "raiz_Fábrica": "ESTOF UL",
            "raiz_Pedido": 999001,
            "raiz_Representante": "1",
            "raiz_Entrega Pedido": dt_ent,
            "raiz_Data Abertura": dt_ab,
            "raiz_Data Entrega": dt_ent,
            "raiz_Saldo": 1.0,
            "raiz_Baixa": "S",
            "raiz_Descricao": "PRODUTO FINAL TESTE",
            "raiz_Pedido_Str": "999001",
            "simulado": False,
            "origem_simulacao": "",
        }
        base_y = {
            **base_x,
            "Pedido": 999002,
            "raiz_Item Final": "ITEM_RAIZ_SEM_CAD",
            "raiz_Pedido": 999002,
            "raiz_Descricao": "PRODUTO SEM CADEIRAS",
            "raiz_Pedido_Str": "999002",
        }
        linhas = [
            {
                **base_x,
                "Tipo": "P",
                "Ordem Prod": "OP_INT_1",
                "Item": "COMP_INT_FAB01",
                "Consumo": 1.0,
                "Ordem Cons": "OP_RAIZ_1",
                "item_pai": "ITEM_RAIZ_X",
                "nivel": 1,
                "Saldo": 1.0,
                "Local Prod.": "CC FABRI01",
                "Familia": "INT",
                "Ordem": "OP_RAIZ_1",
                "Den. Item": "INTERMEDIARIO CC FABRI01",
                "estoque": estoque_intermediario,
            },
            {
                **base_x,
                "Tipo": "P",
                "Ordem Prod": "OP_CAD_1",
                "Item": "COMP_FOLHA_CAD",
                "Consumo": 2.0,
                "Ordem Cons": "OP_INT_1",
                "item_pai": "COMP_INT_FAB01",
                "nivel": 2,
                "Saldo": 2.0,
                "Local Prod.": "CADEIRAS",
                "Familia": "CAD",
                "Ordem": "OP_INT_1",
                "Den. Item": "COMPONENTE CADEIRAS",
                "estoque": estoque_cad,
            },
            {
                **base_x,
                "Tipo": "C",
                "Ordem Prod": None,
                "Item": "3COMP_TECIDO",
                "Consumo": 3.0,
                "Ordem Cons": "OP_INT_1",
                "item_pai": "COMP_INT_FAB01",
                "nivel": 2,
                "Saldo": 3.0,
                "Local Prod.": "",
                "Familia": "TEC",
                "Ordem": "OP_INT_1",
                "Den. Item": "INSUMO COMPRADO 3",
                "estoque": 0.0,
            },
            {
                **base_y,
                "Tipo": "C",
                "Ordem Prod": None,
                "Item": "3COMP_TECIDO",
                "Consumo": 1.0,
                "Ordem Cons": "OP_RAIZ_2",
                "item_pai": "ITEM_RAIZ_SEM_CAD",
                "nivel": 1,
                "Saldo": 1.0,
                "Local Prod.": "",
                "Familia": "TEC",
                "Ordem": "OP_RAIZ_2",
                "Den. Item": "INSUMO COMPRADO 3",
                "estoque": 0.0,
            },
        ]
        return pd.DataFrame(linhas)

    sess_id = "test_sintetico_locais_comp"
    monkeypatch.setattr(service, "_cache_locais_componentes_p", None)
    monkeypatch.setattr(service, "_cache_familias_3", None)
    monkeypatch.setattr(service, "_global_cache_mrp_base", {})
    monkeypatch.setattr(service, "_global_cache_filas", {})
    monkeypatch.setattr(service, "_global_cache_view_itens", {})
    monkeypatch.setattr(service, "_global_cache_resumo_faltantes", {})

    # Cenário 1: intermediário sem estoque, folha CADEIRAS sem estoque -> apenas X entra como Com Falta (Y omitido)
    df_sem_est = _montar_df(estoque_intermediario=0.0, estoque_cad=0.0)
    monkeypatch.setattr(service, "obter_cons_efetivo", lambda recarregar=False, session_id=None: df_sem_est)
    service.obter_sessao(sess_id).invalidar_cache_fila()

    res_falta = service.analisar_itens_finais(
        filtros={"locais_componente": ["CADEIRAS"]},
        page=0,
        page_size=10,
        session_id=sess_id,
    )
    assert res_falta["total_registros"] == 1
    item_res = res_falta["itens"][0]
    assert item_res["item_final"] == "ITEM_RAIZ_X"
    assert item_res["status"] == "Com Falta"
    assert item_res["total_componentes"] == 1
    assert item_res["componentes_faltando"] == 1

    det_falta = service.obter_detalhes_item_final(
        raiz_item_final="ITEM_RAIZ_X",
        raiz_pedido="999001",
        raiz_fabrica="ESTOF UL",
        locais_componente=["CADEIRAS"],
        session_id=sess_id,
    )
    assert [c["item"] for c in det_falta["faltando"]] == ["COMP_FOLHA_CAD"]
    assert det_falta["disponiveis"] == []

    # Cenário 2: intermediário com estoque suficiente -> não explode CADEIRAS -> ambas ordens omitidas (0/0)
    df_com_est = _montar_df(estoque_intermediario=1.0, estoque_cad=0.0)
    monkeypatch.setattr(service, "obter_cons_efetivo", lambda recarregar=False, session_id=None: df_com_est)
    monkeypatch.setattr(service, "_cache_locais_componentes_p", None)
    service.invalidar_todas_as_sessoes()

    res_omitido = service.analisar_itens_finais(
        filtros={"locais_componente": ["CADEIRAS"]},
        page=0,
        page_size=10,
        session_id=sess_id,
    )
    assert res_omitido["total_registros"] == 0

    # Cenário 3: intermediário sem estoque, folha CADEIRAS COM estoque suficiente -> X entra como Disponível (1/1)
    df_cad_ok = _montar_df(estoque_intermediario=0.0, estoque_cad=2.0)
    monkeypatch.setattr(service, "obter_cons_efetivo", lambda recarregar=False, session_id=None: df_cad_ok)
    monkeypatch.setattr(service, "_cache_locais_componentes_p", None)
    service.invalidar_todas_as_sessoes()

    res_disp = service.analisar_itens_finais(
        filtros={"locais_componente": ["CADEIRAS"]},
        page=0,
        page_size=10,
        session_id=sess_id,
    )
    assert res_disp["total_registros"] == 1
    assert res_disp["itens"][0]["item_final"] == "ITEM_RAIZ_X"
    assert res_disp["itens"][0]["status"] == "Disponível"
    assert res_disp["itens"][0]["total_componentes"] == 1
    assert res_disp["itens"][0]["componentes_disponiveis"] == 1
    assert res_disp["itens"][0]["componentes_faltando"] == 0


def test_consistencia_soma_kpis_estof_ul_cadeiras_e_cc_fabri01():
    """
    Valida que em ESTOF UL (>= 17/12/2026, Abatimento Apenas no Filtro),
    nenhuma ordem 0/0 entra nos KPIs e a soma entre fábricas disjuntas fecha exatamente.
    """
    base = {
        "local_producao": ["ESTOF UL"],
        "tipo_data": "abertura_op",
        "data_inicio": "2026-12-17",
        "data_fim": "",
        "filtro_2030": "todos",
        "escopo_abatimento": "filtrado",
    }
    res_cad = service.analisar_itens_finais(
        filtros={**base, "locais_componente": ["CADEIRAS"]}, page=0, page_size=5000
    )
    res_fab01 = service.analisar_itens_finais(
        filtros={**base, "locais_componente": ["CC FABRI01"]}, page=0, page_size=5000
    )
    res_comb = service.analisar_itens_finais(
        filtros={**base, "locais_componente": ["CADEIRAS", "CC FABRI01"]}, page=0, page_size=5000
    )

    m_cad = res_cad["metricas"]
    m_fab01 = res_fab01["metricas"]
    m_comb = res_comb["metricas"]

    assert all(it["total_componentes"] > 0 for it in res_comb["itens"])
    assert m_comb["total_itens_finais"] == m_comb["total_disponiveis"] + m_comb["total_com_falta"]
    assert abs((m_comb["saldo_disponiveis"] + m_comb["saldo_com_falta"]) - m_comb["total_itens_avaliados"]) <= 0.01

    chaves_cad = {(x["item_final"], x["pedido"], x["fabrica"]) for x in res_cad["itens"]}
    chaves_fab01 = {(x["item_final"], x["pedido"], x["fabrica"]) for x in res_fab01["itens"]}
    if not (chaves_cad & chaves_fab01):
        assert m_cad["total_itens_finais"] + m_fab01["total_itens_finais"] == m_comb["total_itens_finais"]
        assert m_cad["total_disponiveis"] + m_fab01["total_disponiveis"] == m_comb["total_disponiveis"]
        assert m_cad["total_com_falta"] + m_fab01["total_com_falta"] == m_comb["total_com_falta"]
        assert abs((m_cad["saldo_disponiveis"] + m_fab01["saldo_disponiveis"]) - m_comb["saldo_disponiveis"]) <= 0.01
        assert abs((m_cad["saldo_com_falta"] + m_fab01["saldo_com_falta"]) - m_comb["saldo_com_falta"]) <= 0.01


def test_rpc_main_locais_componente():
    """Valida endpoint RPC obter_locais_componentes_p e passagem de locais_componente em main.py."""
    res_loc = main._executar("obter_locais_componentes_p", {})
    assert "locais" in res_loc
    assert "CADEIRAS" in res_loc["locais"]

    res_items = main._executar(
        "obter_estoque_itens_finais",
        {"filtros": {"locais_componente": ["CADEIRAS"]}, "page": 0, "page_size": 5},
    )
    assert "locais_componentes_p" in res_items
    if res_items["itens"]:
        it = res_items["itens"][0]
        det = main._executar(
            "obter_detalhes_item_final",
            {
                "item_final": it["item_final"],
                "pedido": it["pedido"],
                "fabrica": it["fabrica"],
                "locais_componente": ["CADEIRAS"],
            },
        )
        assert "erro" not in det
        for c in det["faltando"] + det["disponiveis"]:
            assert str(c["tipo"]).upper() == "P"
            assert str(c.get("fabrica_componente") or c.get("local_prod") or "").upper() == "CADEIRAS"
