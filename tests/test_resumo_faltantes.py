from datetime import datetime, timedelta
import sys
from pathlib import Path

import pandas as pd
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import service, settings, snapshots  # noqa: E402


def _todos_itens(res):
    return [it for g in res["grupos_produzidos"] + res["grupos_comprados"] for it in g["itens"]]


def test_resumo_sem_filtros_separa_tipos_e_so_traz_faltas():
    res = service.obter_resumo_faltantes({}, session_id="t_resumo")
    assert all(it["falta"] > 0 for it in _todos_itens(res))
    assert all(it["tipo"] == "P" for g in res["grupos_produzidos"] for it in g["itens"])
    assert all(it["tipo"] == "C" for g in res["grupos_comprados"] for it in g["itens"])
    t = res["totais"]
    assert t["p_itens"] == sum(g["total_itens"] for g in res["grupos_produzidos"])
    assert t["c_itens"] == sum(g["total_itens"] for g in res["grupos_comprados"])


def test_resumo_respeita_filtro_local_do_item_final():
    base = service.obter_resumo_faltantes({}, session_id="t_resumo")
    assert base["grupos_comprados"], "snapshot sem itens comprados faltantes"
    alvo = base["grupos_comprados"][0]["local"]
    res = service.obter_resumo_faltantes({"local_producao": [alvo]}, session_id="t_resumo")
    # Itens comprados são agrupados pela fábrica consumidora => só o local filtrado
    assert {g["local"] for g in res["grupos_comprados"]} <= {alvo}
    assert res["totais"]["c_itens"] <= base["totais"]["c_itens"]


def test_resumo_ignora_filtro_de_status():
    a = service.obter_resumo_faltantes({}, session_id="t_resumo")
    b = service.obter_resumo_faltantes({"status": "disponivel"}, session_id="t_resumo")
    assert a["totais"] == b["totais"]


def test_resumo_filtro_familias_reduz_itens_comprados():
    fams = service.obter_familias_componentes_3(session_id="t_resumo")
    assert fams
    base = service.obter_resumo_faltantes({}, session_id="t_resumo")
    cod = fams[0].get("familia") or fams[0].get("grupo") or fams[0].get("codigo")
    res = service.obter_resumo_faltantes({"familias": [cod]}, session_id="t_resumo")
    assert res["totais"]["c_itens"] <= base["totais"]["c_itens"]


def test_exportar_resumo_gera_xlsx():
    res = service.exportar_resumo_faltantes_excel({}, session_id="t_resumo")
    assert res.get("status") == "ok"
    assert res["nome"].endswith(".xlsx")


def test_matriz_faltantes_retorna_saldos_ops_abertura_d1():
    res = service.obter_matriz_faltantes_producao({}, session_id="t_matriz_ops")
    linhas = res.get("linhas_planas") or []
    assert linhas, "snapshot sem componentes produzidos faltantes na matriz"

    corte = (datetime.now().date() + timedelta(days=1)).isoformat()
    ops_map = service._enriquecimento.get("op_por_item_todos", {})

    verificados = 0
    for row in linhas[:30]:
        assert "op_saldo_ate_d1" in row
        assert "op_saldo_apos_d1" in row
        it = row["item"]
        ops = ops_map.get(it, [])
        esp_ate = 0.0
        esp_apos = 0.0
        for op in ops:
            s = float(op.get("saldo_op") or 0.0)
            if s <= 0:
                continue
            dt_sort = str(op.get("data_abertura_sort") or "")
            if dt_sort and dt_sort != "9999-12-31" and not dt_sort.startswith("2030-") and dt_sort <= corte:
                esp_ate += s
            else:
                esp_apos += s
        assert row["op_saldo_ate_d1"] == round(esp_ate, 2)
        assert row["op_saldo_apos_d1"] == round(esp_apos, 2)
        verificados += 1

    assert verificados > 0


def test_saldos_ops_abertura_d1_envia_2030_para_bloco_apos_d1(monkeypatch):
    item_teste = "3TESTE2030OP"
    ops_ficticias = [
        {"saldo_op": 10.0, "data_abertura": "26/11/2026", "data_abertura_sort": "2026-11-26"},
        {"saldo_op": 20.0, "data_abertura": "27/11/2026", "data_abertura_sort": "2026-11-27"},
        {"saldo_op": 30.0, "data_abertura": "19/09/2030", "data_abertura_sort": "2030-09-19"},
        {"saldo_op": 5.0, "data_abertura": "", "data_abertura_sort": "9999-12-31"},
    ]
    ops_map_atual = dict(service._enriquecimento.get("op_por_item_todos") or {})
    ops_map_atual[item_teste] = ops_ficticias
    monkeypatch.setitem(service._enriquecimento, "op_por_item_todos", ops_map_atual)

    assert service._calcular_saldos_ops_abertura_d1(item_teste, data_corte_iso="2026-11-26") == (10.0, 55.0)
    assert service._calcular_saldos_ops_abertura_d1(item_teste, data_corte_iso="2030-12-31") == (30.0, 35.0)


def test_exportar_matriz_excel_inclui_colunas_saldo_ops():
    res = service.exportar_matriz_faltantes_excel({}, session_id="t_matriz_ops")
    assert res.get("status") == "ok"
    arq = settings.EXPORTS_DIR / res["nome"]
    assert arq.exists()
    df_xlsx = pd.read_excel(arq)
    cols = list(df_xlsx.columns)
    col_ate = "Saldo da ops do item com abertura menor ou igual a hoje+1"
    col_apos = "Saldo das OPs com abertura maior que hoje+1"
    assert "Total Faltante" in cols
    assert col_ate in cols
    assert col_apos in cols
    idx_tot = cols.index("Total Faltante")
    assert cols.index(col_ate) == idx_tot + 1
    assert cols.index(col_apos) == idx_tot + 2


def test_prioridade_2030_fila_e_filtro_abertura():
    itens_full, _, _ = service._obter_fila_calculada(session_id="t_prio_2030")
    mask_2030 = itens_full["_dt_abertura_sort"].dt.year == 2030
    qtd_2030 = int(mask_2030.sum())
    assert qtd_2030 > 0, "snapshot sem OPs em 2030 para validar prioridade"

    # Todos os itens com abertura em 2030 devem ocupar as primeiras posições da fila FIFO
    assert bool(mask_2030.iloc[:qtd_2030].all())
    assert not bool(mask_2030.iloc[qtd_2030:].any())

    # 1. Padrão (filtro_2030='todos' / omitido): período estrito
    res_ate_2026 = service.analisar_itens_finais(
        filtros={"tipo_data": "abertura_op", "data_fim": "2026-12-31"},
        page=0,
        page_size=20000,
        session_id="t_prio_2030",
    )
    datas_ate_2026 = [
        datetime.strptime(it["data_abertura"], "%d/%m/%Y")
        for it in res_ate_2026["itens"]
        if it.get("data_abertura")
    ]
    assert datas_ate_2026
    assert all(dt <= datetime(2026, 12, 31) for dt in datas_ate_2026)
    assert not any(dt.year == 2030 for dt in datas_ate_2026)

    # Cenário reportado: Abertura OP >= 27/12/2030 -> Vazio não pode vazar itens de 2030 anteriores
    res_desde_2712 = service.analisar_itens_finais(
        filtros={"tipo_data": "abertura_op", "data_inicio": "2030-12-27"},
        page=0,
        page_size=20000,
        session_id="t_prio_2030",
    )
    datas_desde_2712 = [
        datetime.strptime(it["data_abertura"], "%d/%m/%Y")
        for it in res_desde_2712["itens"]
        if it.get("data_abertura")
    ]
    assert datas_desde_2712
    assert all(dt >= datetime(2030, 12, 27) for dt in datas_desde_2712)

    # 2. Modo explícito 'incluir_fora_periodo': inclui os itens 2030 mantendo exibição cronológica
    res_inc = service.analisar_itens_finais(
        filtros={
            "tipo_data": "abertura_op",
            "data_fim": "2026-12-31",
            "filtro_2030": "incluir_fora_periodo",
        },
        page=0,
        page_size=20000,
        session_id="t_prio_2030",
    )
    assert res_inc["metricas"]["total_itens_finais"] == res_ate_2026["metricas"]["total_itens_finais"] + qtd_2030
    itens_exib = res_inc["itens"]
    assert sum(1 for it in itens_exib if str(it.get("data_abertura") or "").endswith("2030")) == qtd_2030

    datas_exib = [
        datetime.strptime(it["data_abertura"], "%d/%m/%Y")
        for it in itens_exib
        if it.get("data_abertura")
    ]
    assert datas_exib == sorted(datas_exib)
    assert datas_exib[0].year < 2030

    # 3. Modo 'excluir_2030': remove todas as OPs com abertura em 2030
    res_exc = service.analisar_itens_finais(
        filtros={"filtro_2030": "excluir_2030"},
        page=0,
        page_size=20000,
        session_id="t_prio_2030",
    )
    assert not any(str(it.get("data_abertura") or "").endswith("2030") for it in res_exc["itens"])

    # 4. Modo 'apenas_2030': sem período retorna todos os 2030; com data_inicio respeita o período
    res_so = service.analisar_itens_finais(
        filtros={"filtro_2030": "apenas_2030"},
        page=0,
        page_size=20000,
        session_id="t_prio_2030",
    )
    assert res_so["metricas"]["total_itens_finais"] == qtd_2030
    assert all(str(it.get("data_abertura") or "").endswith("2030") for it in res_so["itens"])

    res_so_2712 = service.analisar_itens_finais(
        filtros={
            "tipo_data": "abertura_op",
            "data_inicio": "2030-12-27",
            "filtro_2030": "apenas_2030",
        },
        page=0,
        page_size=20000,
        session_id="t_prio_2030",
    )
    datas_so_2712 = [
        datetime.strptime(it["data_abertura"], "%d/%m/%Y")
        for it in res_so_2712["itens"]
        if it.get("data_abertura")
    ]
    assert datas_so_2712
    assert all(dt.year == 2030 and dt >= datetime(2030, 12, 27) for dt in datas_so_2712)

    # 5. Propagação em escopo filtrado e em obter_resumo_faltantes
    escopo_norm = service._extrair_filtros_escopo_abatimento(
        {"tipo_data": "abertura_op", "data_inicio": "2030-12-27", "filtro_2030": "excluir_2030"}
    )
    assert escopo_norm.get("filtro_2030") == "excluir_2030"

    res_falt_2712 = service.obter_resumo_faltantes(
        {
            "visao": "por_item_pedido",
            "tipo_data": "abertura_op",
            "data_inicio": "2030-12-27",
            "escopo_abatimento": "filtrado",
        },
        session_id="t_prio_2030",
    )
    for grp in res_falt_2712.get("grupos_por_local_item") or []:
        for it in grp.get("itens") or []:
            if it.get("data_abertura"):
                assert datetime.strptime(it["data_abertura"], "%d/%m/%Y") >= datetime(2030, 12, 27)

    res_falt_exc = service.obter_resumo_faltantes(
        {"visao": "por_item_pedido", "filtro_2030": "excluir_2030"},
        session_id="t_prio_2030",
    )
    for grp in res_falt_exc.get("grupos_por_local_item") or []:
        for it in grp.get("itens") or []:
            assert not str(it.get("data_abertura") or "").endswith("2030")


def test_analisar_todas_ops_inclui_kit_5KITASAH1FEB11_sem_dupla_contagem():
    res_todas = service.analisar_itens_finais(
        filtros={"todas_ops": True, "codigo": "5KITASAH1FEB11"},
        page=0,
        page_size=50,
        session_id="t_todas_ops",
    )
    assert res_todas["todas_ops"] is True
    hit = next(
        (
            it
            for it in res_todas["itens"]
            if it.get("eh_raiz") is False
            and it.get("fabrica") == "KIT"
            and (it.get("total_componentes") or 0) > 0
        ),
        None,
    )
    if hit is None:
        res_kit_all = service.analisar_itens_finais(
            filtros={"todas_ops": True, "local_producao": ["KIT"]},
            page=0,
            page_size=200,
            session_id="t_todas_ops",
        )
        hit = next(
            (
                it
                for it in res_kit_all["itens"]
                if it.get("eh_raiz") is False
                and it.get("fabrica") == "KIT"
                and (it.get("total_componentes") or 0) > 0
            ),
            None,
        )
    assert hit is not None
    assert hit["fabrica"] == "KIT"
    assert hit["eh_raiz"] is False
    assert bool(hit["item_final_pai"])
    assert hit["total_componentes"] > 0

    res_padrao = service.analisar_itens_finais(
        filtros={"todas_ops": False, "codigo": hit["item_final"]},
        page=0,
        page_size=50,
        session_id="t_todas_ops",
    )
    assert all(it.get("eh_raiz") is True for it in res_padrao["itens"])
    assert not any(it.get("ordem_op") == hit["ordem_op"] for it in res_padrao["itens"])

    res_all_count = service.analisar_itens_finais(
        filtros={"todas_ops": True},
        page=0,
        page_size=10,
        session_id="t_todas_ops",
    )
    assert res_all_count["total_registros"] > 10000

    det = service.obter_detalhes_item_final(
        raiz_item_final=hit["item_final"],
        raiz_pedido=hit["pedido"],
        raiz_fabrica=hit["fabrica"],
        ordem_op=hit["ordem_op"],
        todas_ops=True,
        session_id="t_todas_ops",
    )
    assert "erro" not in det
    assert det["ordem_op"] == hit["ordem_op"]
    assert det["total_componentes"] == hit["total_componentes"]
    assert det["todas_ops"] is True

    exp = service.exportar_analise_excel(
        filtros={"todas_ops": True, "local_producao": ["KIT"]},
        session_id="t_todas_ops",
    )
    assert exp.get("status") == "ok"
    df_xlsx = pd.read_excel(settings.EXPORTS_DIR / exp["nome"])
    assert "OP" in df_xlsx.columns
    assert "Tipo Ordem" in df_xlsx.columns


def test_resumo_faltantes_visao_por_local_item_pedido():
    res = service.obter_resumo_faltantes(
        {"visao": "por_item_pedido", "local_producao": ["PLANEJADOS"]},
        session_id="t_visao_local",
    )
    assert res["visao"] == "por_item_pedido"
    grupos = res.get("grupos_por_local_item") or []
    assert grupos
    assert {g["local"] for g in grupos} == {"PLANEJADOS"}
    for g in grupos:
        for it in g["itens"]:
            assert it["faltantes"]
            assert all(f["falta"] > 0 for f in it["faltantes"])

    res_kit = service.obter_resumo_faltantes(
        {
            "visao": "por_item_pedido",
            "todas_ops": True,
            "local_producao": ["KIT"],
        },
        session_id="t_visao_local",
    )
    grupos_kit = res_kit.get("grupos_por_local_item") or []
    assert len(grupos_kit) == 1
    assert grupos_kit[0]["local"] == "KIT"
    item_sub = (
        next(
            (
                x
                for x in grupos_kit[0]["itens"]
                if x.get("item_final") == "5KITASAH1FEB11" and x.get("eh_raiz") is False
            ),
            None,
        )
        or next(
            (x for x in grupos_kit[0]["itens"] if x.get("eh_raiz") is False),
            None,
        )
        or (grupos_kit[0]["itens"][0] if grupos_kit[0]["itens"] else None)
    )
    assert item_sub is not None
    assert len(item_sub["faltantes"]) == item_sub["total_faltando"] > 0

    exp = service.exportar_resumo_faltantes_excel(
        {
            "visao": "por_item_pedido",
            "todas_ops": True,
            "local_producao": ["KIT"],
            "codigo": item_sub["item_final"],
        },
        session_id="t_visao_local",
    )
    assert exp.get("status") == "ok"
    xl = pd.ExcelFile(settings.EXPORTS_DIR / exp["nome"])
    assert "Por Local e Item-Pedido" in xl.sheet_names


def test_pedidos_100_e_1000_desconsiderados_em_todos_os_escopos():
    df_base = service.obter_cons_com_cache(recarregar=False)
    peds_proib_int = {100, 1000}
    peds_proib_str = {"100", "1000"}

    if "Pedido" in df_base.columns:
        assert not pd.to_numeric(df_base["Pedido"], errors="coerce").isin(peds_proib_int).any()
    if "raiz_Pedido" in df_base.columns:
        assert not pd.to_numeric(df_base["raiz_Pedido"], errors="coerce").isin(peds_proib_int).any()
    assert not df_base["raiz_Pedido_Str"].astype(str).str.strip().isin(peds_proib_str).any()

    itens_padrao, _, _ = service._obter_fila_calculada(todas_ops=False, session_id="t_ped_ign")
    itens_todas, _, _ = service._obter_fila_calculada(todas_ops=True, session_id="t_ped_ign")
    assert not itens_padrao["raiz_Pedido_Str"].astype(str).str.strip().isin(peds_proib_str).any()
    assert not itens_todas["raiz_Pedido_Str"].astype(str).str.strip().isin(peds_proib_str).any()

    # Confirma que as OPs originalmente com pedido 100/1000 continuam presentes, apenas com pedido vazio
    snap_dir = snapshots.localizar_snapshot(tentar_sync=False)
    df_ord = pl.read_parquet(snap_dir / "ordens.parquet").to_pandas()
    df_cons = pl.read_parquet(snap_dir / "cons.parquet").to_pandas()
    col_ord = "Ordem" if "Ordem" in df_ord.columns else "Ordem Prod"
    col_op = "OP" if "OP" in df_cons.columns else "Ordem Cons"
    ops_cons_validas = set(df_cons[col_op].fillna("").astype(str).str.strip().str.removesuffix(".0"))
    mask_100_1000 = pd.to_numeric(df_ord["Pedido"], errors="coerce").isin(peds_proib_int)
    ops_100_1000 = {
        op
        for op in df_ord.loc[mask_100_1000, col_ord].fillna("").astype(str).str.strip().str.removesuffix(".0")
        if op and op in ops_cons_validas
    }
    assert len(ops_100_1000) > 0, "snapshot sem OPs 100/1000 com consumo para validar preservacao"

    sub_preservadas = itens_todas[itens_todas["ordem_op"].astype(str).isin(ops_100_1000)]
    assert ops_100_1000 <= set(sub_preservadas["ordem_op"].astype(str))
    assert (sub_preservadas["raiz_Pedido_Str"].astype(str).str.strip() == "").all()

    exemplo = sub_preservadas.iloc[0]
    det = service.obter_detalhes_item_final(
        raiz_item_final=str(exemplo["raiz_Item Final"]),
        raiz_pedido="",
        ordem_op=str(exemplo["ordem_op"]),
        todas_ops=True,
        session_id="t_ped_ign",
    )
    assert "erro" not in det
    assert det["pedido"] == ""

    assert not any(
        ped in peds_proib_str for (_, ped) in service._enriquecimento.get("op_por_item_pedido", {}).keys()
    )

    assert "erro" in service.obter_resumo_pedido(pedido="100", session_id="t_ped_ign")
    assert "erro" in service.obter_resumo_pedido(pedido="1000", session_id="t_ped_ign")

    res_falt = service.obter_resumo_faltantes(
        {"visao": "por_item_pedido", "todas_ops": True},
        session_id="t_ped_ign",
    )
    for grp in res_falt.get("grupos_por_local_item") or []:
        for it in grp.get("itens") or []:
            assert it.get("pedido") not in peds_proib_str


def test_filtro_periodo_entrega_op_todas_telas():
    # 1. Disponibilidade de Estoque (todas_ops=False e todas_ops=True) com tipo_data='entrega_op'
    res_base = service.analisar_itens_finais(
        filtros={"todas_ops": False},
        page=0,
        page_size=20000,
        session_id="t_ent_op",
    )
    assert res_base["itens"]
    entregas_op = [
        datetime.strptime(it["data_entrega_op"], "%d/%m/%Y")
        for it in res_base["itens"]
        if it.get("data_entrega_op")
    ]
    assert len(entregas_op) > 0, "snapshot sem data_entrega_op preenchida"

    res_2026_estrito = service.analisar_itens_finais(
        filtros={"tipo_data": "entrega_op", "data_inicio": "2026-01-01", "data_fim": "2026-12-31"},
        page=0,
        page_size=20000,
        session_id="t_ent_op",
    )
    datas_2026 = [
        datetime.strptime(it["data_entrega_op"], "%d/%m/%Y")
        for it in res_2026_estrito["itens"]
        if it.get("data_entrega_op")
    ]
    assert len(datas_2026) == len(res_2026_estrito["itens"]) > 0
    assert all(datetime(2026, 1, 1) <= dt <= datetime(2026, 12, 31) for dt in datas_2026)

    # Modo todas_ops=True também respeita data_entrega_op
    res_todas_ops = service.analisar_itens_finais(
        filtros={
            "todas_ops": True,
            "tipo_data": "entrega_op",
            "data_inicio": "2026-12-01",
            "data_fim": "2026-12-31",
        },
        page=0,
        page_size=20000,
        session_id="t_ent_op",
    )
    datas_todas_ops = [
        datetime.strptime(it["data_entrega_op"], "%d/%m/%Y")
        for it in res_todas_ops["itens"]
        if it.get("data_entrega_op")
    ]
    assert len(datas_todas_ops) == len(res_todas_ops["itens"]) > 0
    assert all(datetime(2026, 12, 1) <= dt <= datetime(2026, 12, 31) for dt in datas_todas_ops)

    # Modos de filtro_2030 sobre entrega_op
    res_so_2030 = service.analisar_itens_finais(
        filtros={"tipo_data": "entrega_op", "filtro_2030": "apenas_2030"},
        page=0,
        page_size=20000,
        session_id="t_ent_op",
    )
    qtd_ent_2030 = len(res_so_2030["itens"])
    assert qtd_ent_2030 > 0
    assert all(str(it.get("data_entrega_op") or "").endswith("2030") for it in res_so_2030["itens"])

    res_inc_2030 = service.analisar_itens_finais(
        filtros={
            "tipo_data": "entrega_op",
            "data_inicio": "2026-01-01",
            "data_fim": "2026-12-31",
            "filtro_2030": "incluir_fora_periodo",
        },
        page=0,
        page_size=20000,
        session_id="t_ent_op",
    )
    assert len(res_inc_2030["itens"]) == len(res_2026_estrito["itens"]) + qtd_ent_2030

    res_exc_2030 = service.analisar_itens_finais(
        filtros={"tipo_data": "entrega_op", "filtro_2030": "excluir_2030"},
        page=0,
        page_size=20000,
        session_id="t_ent_op",
    )
    assert not any(str(it.get("data_entrega_op") or "").endswith("2030") for it in res_exc_2030["itens"])

    # Propagação em escopo filtrado
    escopo = service._extrair_filtros_escopo_abatimento(
        {"tipo_data": "entrega_op", "data_fim": "2026-12-31"}
    )
    assert escopo["tipo_data"] == "entrega_op"

    # 2. Itens Faltantes (visao='por_item_pedido') com tipo_data='entrega_op' e escopo filtrado
    res_falt = service.obter_resumo_faltantes(
        {
            "visao": "por_item_pedido",
            "tipo_data": "entrega_op",
            "data_inicio": "2026-12-01",
            "data_fim": "2026-12-31",
            "escopo_abatimento": "filtrado",
        },
        session_id="t_ent_op",
    )
    itens_falt = [
        it
        for grp in (res_falt.get("grupos_por_local_item") or [])
        for it in (grp.get("itens") or [])
    ]
    assert itens_falt
    for it in itens_falt:
        dt_it = datetime.strptime(it["data_entrega_op"], "%d/%m/%Y")
        assert datetime(2026, 12, 1) <= dt_it <= datetime(2026, 12, 31)

    # 3. Matriz de Faltas Produzidos com tipo_data='entrega_op', 'abertura_op' e padrão 'entrega_pedido'
    mat_ent_op = service.obter_matriz_faltantes_producao(
        {"tipo_data": "entrega_op", "data_inicio": "2026-12-01", "data_fim": "2026-12-31"},
        session_id="t_ent_op",
    )
    mat_ab_op = service.obter_matriz_faltantes_producao(
        {"tipo_data": "abertura_op", "data_inicio": "2026-12-01", "data_fim": "2026-12-31"},
        session_id="t_ent_op",
    )
    mat_ent_ped = service.obter_matriz_faltantes_producao(
        {"data_inicio": "2026-12-01", "data_fim": "2026-12-31"},
        session_id="t_ent_op",
    )
    mat_ent_ped_exp = service.obter_matriz_faltantes_producao(
        {"tipo_data": "entrega_pedido", "data_inicio": "2026-12-01", "data_fim": "2026-12-31"},
        session_id="t_ent_op",
    )
    assert mat_ent_ped["totais_gerais"] == mat_ent_ped_exp["totais_gerais"]
    assert mat_ent_op["totais_gerais"]["soma_falta_geral"] > 0
    assert mat_ab_op["totais_gerais"]["soma_falta_geral"] > 0
    assert (
        mat_ent_op["totais_gerais"]["soma_falta_geral"] != mat_ent_ped["totais_gerais"]["soma_falta_geral"]
        or mat_ent_op["totais_gerais"]["soma_falta_geral"] != mat_ab_op["totais_gerais"]["soma_falta_geral"]
    )
