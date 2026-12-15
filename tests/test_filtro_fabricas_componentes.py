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
    disp_geral = res_todos["metricas"]["total_disponiveis"]

    # Filtro via lista
    res_cad = service.analisar_itens_finais(
        filtros={"locais_componente": ["CADEIRAS"]}, page=0, page_size=20
    )
    met_cad = res_cad["metricas"]
    assert met_cad["total_itens_finais"] == total_geral
    assert met_cad["total_disponiveis"] >= disp_geral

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

    # Modo Todas as OPs também respeita o filtro
    res_ops_todos = service.analisar_itens_finais(
        filtros={"todas_ops": True}, page=0, page_size=20
    )
    res_ops_cad = service.analisar_itens_finais(
        filtros={"todas_ops": True, "locais_componente": ["CADEIRAS"]}, page=0, page_size=20
    )
    assert res_ops_cad["metricas"]["total_itens_finais"] == res_ops_todos["metricas"]["total_itens_finais"]
    assert res_ops_cad["metricas"]["total_disponiveis"] >= res_ops_todos["metricas"]["total_disponiveis"]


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
        filtros={"familias": ["CST"]}, page=0, page_size=5
    )
    res_cad = service.analisar_itens_finais(
        filtros={"locais_componente": ["CADEIRAS"]}, page=0, page_size=5
    )
    res_comb = service.analisar_itens_finais(
        filtros={"familias": ["CST"], "locais_componente": ["CADEIRAS"]},
        page=0,
        page_size=5,
    )

    disp_cst = res_cst["metricas"]["total_disponiveis"]
    disp_cad = res_cad["metricas"]["total_disponiveis"]
    disp_comb = res_comb["metricas"]["total_disponiveis"]

    assert res_comb["metricas"]["total_itens_finais"] == res_cst["metricas"]["total_itens_finais"]
    # União avalia mais componentes que cada filtro isolado, logo disponíveis <= min(isolados)
    assert disp_comb <= min(disp_cst, disp_cad)


def test_propagacao_multinivel_local_componente_sintetico(monkeypatch):
    """
    Valida propagação multinível em DataFrame sintético:
    Raiz X -> intermediário Tipo P (CC FABRI01) -> folha Tipo P (CADEIRAS) + comprado 3XXX.
    """
    def _montar_df(estoque_intermediario: float) -> pd.DataFrame:
        dt_ab = pd.Timestamp("2026-12-10")
        dt_ent = pd.Timestamp("2026-12-20")
        base = {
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
        linhas = [
            {
                **base,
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
                **base,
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
                "estoque": 0.0,
            },
            {
                **base,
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
        ]
        return pd.DataFrame(linhas)

    sess_id = "test_sintetico_locais_comp"
    monkeypatch.setattr(service, "_cache_locais_componentes_p", None)
    monkeypatch.setattr(service, "_cache_familias_3", None)
    monkeypatch.setattr(service, "_global_cache_mrp_base", {})
    monkeypatch.setattr(service, "_global_cache_filas", {})
    monkeypatch.setattr(service, "_global_cache_view_itens", {})
    monkeypatch.setattr(service, "_global_cache_resumo_faltantes", {})

    # Cenário 1: intermediário sem estoque -> necessidade propaga até folha de CADEIRAS
    df_sem_est = _montar_df(estoque_intermediario=0.0)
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

    # Cenário 2: intermediário com estoque suficiente -> não explode CADEIRAS -> item final Disponível
    df_com_est = _montar_df(estoque_intermediario=1.0)
    monkeypatch.setattr(service, "obter_cons_efetivo", lambda recarregar=False, session_id=None: df_com_est)
    monkeypatch.setattr(service, "_cache_locais_componentes_p", None)
    service.invalidar_todas_as_sessoes()

    res_disp = service.analisar_itens_finais(
        filtros={"locais_componente": ["CADEIRAS"]},
        page=0,
        page_size=10,
        session_id=sess_id,
    )
    assert res_disp["total_registros"] == 1
    assert res_disp["itens"][0]["status"] == "Disponível"
    assert res_disp["itens"][0]["total_componentes"] == 0
    assert res_disp["itens"][0]["componentes_faltando"] == 0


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
