from datetime import date
from pathlib import Path
import sys
import time

from fastapi.testclient import TestClient
import openpyxl
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import comportamento_fabricas, main, manutencao_ordens, service, settings  # noqa: E402

DATA_REF = date(2026, 12, 3)

_DIVISAO_FABRICAS_TESTE = {
    "dados": [
        {"Local": "ESTOF UL", "Fabrica": "UNILIDER ACABADOS"},
        {"Local": "CC ACABA01", "Fabrica": "UNILIDER ACABADOS"},
        {"Local": "CADEIRAS", "Fabrica": "SALA DE JANTAR"},
        {"Local": "CC FABRI03", "Fabrica": "SALA DE JANTAR"},
        {"Local": "CC FABRI01", "Fabrica": "SALA DE JANTAR"},
        {"Local": "METALURGIA", "Fabrica": "ESTOFADOS COMPONENTES"},
        {"Local": "REVENDA", "Fabrica": "OUTROS"},
    ]
}


def _df_ordens(rows):
    cols = [
        "Ordem",
        "Item",
        "Descrição do Item",
        "Fábrica",
        "Pedido",
        "Cliente",
        "Representante",
        "Saldo",
        "Data Abertura",
        "Data Entrega",
        "Entrega Pedido",
    ]
    return pd.DataFrame(rows, columns=cols) if not rows else pd.DataFrame(rows)


def _df_cons(rows):
    cols = ["Tipo", "Item", "OP", "Consumo"]
    return pd.DataFrame(rows, columns=cols) if not rows else pd.DataFrame(rows)


def _df_estoque(rows):
    cols = ["Item", "Local - Sit", "Qtde."]
    return pd.DataFrame(rows, columns=cols) if not rows else pd.DataFrame(rows)


def _ordem_row(
    ordem,
    item,
    fabrica,
    saldo,
    data_entrega,
    pedido="0",
    entrega_pedido="",
    representante="0",
    data_abertura="01/12/2026",
    cliente="CLIENTE TESTE",
    descricao="ITEM TESTE",
):
    return {
        "Ordem": str(ordem),
        "Item": item,
        "Descrição do Item": descricao,
        "Fábrica": fabrica,
        "Pedido": str(pedido),
        "Cliente": cliente,
        "Representante": str(representante),
        "Saldo": saldo,
        "Data Abertura": data_abertura,
        "Data Entrega": data_entrega,
        "Entrega Pedido": entrega_pedido,
    }


def _cons_row(op_pai, item_filho, consumo, tipo="P"):
    return {
        "Tipo": tipo,
        "Item": item_filho,
        "OP": str(op_pai),
        "Consumo": consumo,
    }


def _est_row(item, local_sit, qtde):
    return {
        "Item": item,
        "Local - Sit": local_sit,
        "Qtde.": qtde,
    }


# ----------------------------------------------------------------------
# 1. Raiz com Entrega Pedido (expedição + 1 d.u., feriados e prazo raiz)
# ----------------------------------------------------------------------
def test_raiz_com_entrega_pedido_desconta_expedicao_feriados_e_prazo_raiz():
    # Entrega Pedido = 05/01/2027 (terça); Rep 1001 => prazo_exp=3 + margem=1 = 4 d.u.
    # Descontando feriados 21/12..31/12/2026 e 01/01/2027 + fins de semana:
    # 05/01 -> -1: 04/01, -2: 18/12, -3: 17/12, -4: 16/12/2026 (data_alvo_pronto)
    # ESTOF UL tem prazo nominal 9 d.u.:
    # 16/12 -> -1:15, -2:14, -3:11, -4:10, -5:09, -6:08, -7:07, -8:04, -9:03/12/2026
    ordens = _df_ordens(
        [
            _ordem_row(
                "1001",
                "1SOFA0001",
                "ESTOF UL",
                10,
                data_entrega="16/12/2026",
                pedido="5001",
                entrega_pedido="05/01/2027",
                representante="1001",
            ),
            _ordem_row(
                "1002",
                "8CADEPETD002CC",
                "CC FABRI03",
                10,
                data_entrega="01/12/2026",
            ),
        ]
    )
    cons = _df_cons([_cons_row("1001", "8CADEPETD002CC", 10)])
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    comp = av["ordens_por_numero"]["1002"]
    assert comp["origem_ancora"] == "entrega_pedido"
    assert comp["data_limite_teorica"] == "03/12/2026"
    assert comp["data_sugerida"] == "03/12/2026"
    assert comp["em_atraso"] is True
    assert comp["status"] == "CRITICA"
    assert comp["variacao_dias_uteis"] == 0

    det = manutencao_ordens.montar_detalhe_ordem(av, "1002")
    elo_raiz = det["arvore_impacto"][0]
    assert elo_raiz["prazo_expedicao"] == 3
    assert elo_raiz["margem_expedicao"] == 1
    assert elo_raiz["prazo_producao_du"] == 9
    assert elo_raiz["data_alvo_pronto"] == "16/12/2026"
    assert elo_raiz["data_nec_componentes"] == "03/12/2026"


# ----------------------------------------------------------------------
# 2. Raiz sem Entrega Pedido (Pedido 0 / 100 / 1000) -> lote_estoque
# ----------------------------------------------------------------------
@pytest.mark.parametrize("pedido_ignorado", ["0", "100", "1000"])
def test_raiz_sem_entrega_pedido_usa_data_entrega_op_como_lote_estoque(pedido_ignorado):
    # Raiz em ESTOF UL (9 d.u.), Data Entrega = 18/12/2026, sem Entrega Pedido e com Rep=8001 (10 d.u. ignorado)
    # 18/12 - 9 d.u. = 07/12/2026 (sem descontar expedição)
    ordens = _df_ordens(
        [
            _ordem_row(
                "2001",
                "1SOFA0002",
                "ESTOF UL",
                5,
                data_entrega="18/12/2026",
                pedido=pedido_ignorado,
                entrega_pedido="",
                representante="8001",
            ),
            _ordem_row(
                "2002",
                "8CADEPETD002CC",
                "CC FABRI03",
                5,
                data_entrega="04/12/2026",
            ),
        ]
    )
    cons = _df_cons([_cons_row("2001", "8CADEPETD002CC", 5)])
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    comp = av["ordens_por_numero"]["2002"]
    assert comp["origem_ancora"] == "lote_estoque"
    assert comp["data_limite_teorica"] == "07/12/2026"
    assert comp["data_sugerida"] == "07/12/2026"
    assert av["fatias_por_ordem"]["2002"][0]["prazo_expedicao"] == 0


# ----------------------------------------------------------------------
# 3. Independência por nível (cadeia 3 níveis: Acabado -> Cadeira -> Pé)
# ----------------------------------------------------------------------
@pytest.mark.parametrize("entrega_real_cadeira", ["01/12/2026", "08/12/2026", "17/12/2026"])
def test_independencia_por_nivel_data_real_intermediaria_nao_altera_filho(entrega_real_cadeira):
    # Acabado CC ACABA01 (7 d.u.): Entrega Pedido 06/01/2027 (Rep 0 -> margem 1 -> pronto 05/01/2027)
    # 05/01/2027 - 7 d.u. (descontando recesso) = 11/12/2026 (alvo teórico da Cadeira)
    # Cadeira CADEIRAS (4 d.u.): 11/12/2026 - 4 d.u. = 07/12/2026 (alvo teórico do Pé)
    ordens = _df_ordens(
        [
            _ordem_row(
                "3001",
                "1JANTAR001",
                "CC ACABA01",
                4,
                data_entrega="05/01/2027",
                pedido="6001",
                entrega_pedido="06/01/2027",
                representante="0",
            ),
            _ordem_row(
                "3002",
                "8CAD0001",
                "CADEIRAS",
                4,
                data_entrega=entrega_real_cadeira,
            ),
            _ordem_row(
                "3003",
                "8CADEPETD002CC",
                "CC FABRI03",
                8,
                data_entrega="04/12/2026",
            ),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("3001", "8CAD0001", 4),
            _cons_row("3002", "8CADEPETD002CC", 8),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    pe = av["ordens_por_numero"]["3003"]
    assert pe["data_limite_teorica"] == "07/12/2026"
    assert pe["data_sugerida"] == "07/12/2026"
    assert pe["status"] == "PODE_POSTERGAR"


# ----------------------------------------------------------------------
# 4. Exemplo clássico do usuário + desdobramento proporcional em cadeia
# ----------------------------------------------------------------------
def test_exemplo_classico_usuario_desdobramento_50_pes_5_cadeiras():
    # 5 cadeiras (CADEIRAS, 4 d.u.) entregues em 17/12/2026 -> 17/12 - 4 d.u. = 11/12/2026
    # OP atrasada de 50 pés em CC FABRI03 (Data Entrega = 01/12/2026 < 03/12/2026)
    ordens = _df_ordens(
        [
            _ordem_row(
                "4001",
                "8CAD0002",
                "CADEIRAS",
                5,
                data_entrega="17/12/2026",
                pedido="9001",
            ),
            _ordem_row(
                "4002",
                "8CADEPETD002CC",
                "CC FABRI03",
                50,
                data_entrega="01/12/2026",
            ),
        ]
    )
    cons = _df_cons([_cons_row("4001", "8CADEPETD002CC", 5)])
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    pe = av["ordens_por_numero"]["4002"]
    assert pe["data_limite_teorica"] == "11/12/2026"
    assert pe["data_sugerida"] == "11/12/2026"
    assert pe["status"] == "PODE_POSTERGAR"
    assert pe["em_atraso"] is True
    assert pe["pode_desdobrar"] is True
    assert pe["qtd_critica"] == 5.0
    assert pe["qtd_postergavel"] == 45.0
    assert pe["qtd_sem_demanda"] == 45.0


def test_desdobramento_proporcional_em_cadeia_com_duas_fatias_intermediarias():
    # Cadeira OP 4103 (saldo 20, CADEIRAS 4 d.u.) atende 2 raízes em CC ACABA01 (7 d.u.):
    # - Raiz 4101 (Entrega Pedido 12/01/2027, Rep 0 -> pronto 11/01 - 7 d.u. = 17/12/2026): 5 cadeiras
    # - Raiz 4102 (Entrega Pedido 21/01/2027, Rep 0 -> pronto 20/01 - 7 d.u. = 11/01/2027): 15 cadeiras
    # Cadeira consome 40 pés -> fatia 1: 10 pés p/ 11/12/2026; fatia 2: 30 pés p/ 05/01/2027
    # OP de pé 4104 tem saldo 50 (sobra 10 sem demanda)
    ordens = _df_ordens(
        [
            _ordem_row(
                "4101",
                "1MESA001",
                "CC ACABA01",
                5,
                data_entrega="11/01/2027",
                pedido="9101",
                entrega_pedido="12/01/2027",
            ),
            _ordem_row(
                "4102",
                "1MESA002",
                "CC ACABA01",
                15,
                data_entrega="20/01/2027",
                pedido="9102",
                entrega_pedido="21/01/2027",
            ),
            _ordem_row(
                "4103",
                "8CAD0003",
                "CADEIRAS",
                20,
                data_entrega="05/12/2026",
            ),
            _ordem_row(
                "4104",
                "8CADEPETD002CC",
                "CC FABRI03",
                50,
                data_entrega="01/12/2026",
            ),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("4101", "8CAD0003", 5),
            _cons_row("4102", "8CAD0003", 15),
            _cons_row("4103", "8CADEPETD002CC", 40),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    cad = av["ordens_por_numero"]["4103"]
    assert cad["qtd_fatias_ativas"] == 2
    assert cad["qtd_critica"] == 5.0
    assert cad["qtd_postergavel"] == 15.0
    assert cad["proxima_data_fatia"] == "11/01/2027"

    pe = av["ordens_por_numero"]["4104"]
    assert pe["data_sugerida"] == "11/12/2026"
    assert pe["proxima_data_fatia"] == "05/01/2027"
    assert pe["qtd_fatias_ativas"] == 2
    assert pe["pode_desdobrar"] is True
    assert pe["qtd_critica"] == 10.0
    assert pe["qtd_postergavel"] == 40.0
    assert pe["qtd_sem_demanda"] == 10.0


# ----------------------------------------------------------------------
# 5. Estoque físico Situação L (sem TERCEIROS) + Match por Pedido (Pass 1)
# ----------------------------------------------------------------------
def test_estoque_exclui_terceiros_abate_fifo_e_prioriza_match_por_pedido():
    # Estoque: 100 em TERCEIROS - L (ignorado) e 5 em UL-ALMOX05 - L (válido)
    # Necessidades para 8CAD0005CC (consumido por CADEIRAS 4 d.u.):
    # - 5001 (Pedido 7001, Entrega 10/12/2026 -> nec 04/12/2026, qtd 5) -> abatido pelo estoque!
    # - 5002 (Pedido 7002, Entrega 17/12/2026 -> nec 11/12/2026, qtd 8) -> casa Pass 1 com OP 5102 (Pedido 7002)
    # - 5003 (Pedido 0, Entrega 18/12/2026 -> nec 14/12/2026, qtd 6) -> vai no Pass 2 para OP 5101 (mesmo sendo mais antiga)
    ordens = _df_ordens(
        [
            _ordem_row("5001", "8CAD1", "CADEIRAS", 5, data_entrega="10/12/2026", pedido="7001"),
            _ordem_row("5002", "8CAD2", "CADEIRAS", 8, data_entrega="17/12/2026", pedido="7002"),
            _ordem_row(
                "5003",
                "1MESA5",
                "CC ACABA01",
                6,
                data_entrega="18/12/2026",
                pedido="0",
                entrega_pedido="",
            ),
            _ordem_row("5101", "8CAD0005CC", "CC FABRI03", 6, data_entrega="04/12/2026", pedido="0"),
            _ordem_row("5102", "8CAD0005CC", "CC FABRI03", 8, data_entrega="09/12/2026", pedido="7002"),
        ]
    )
    # CC ACABA01 tem 7 d.u.: 18/12 - 7 d.u. = 09/12/2026 (ou seja, após 11/12 não: 09/12 < 11/12!).
    # Ajustando 5003 para CADEIRAS (4 d.u.) com Pedido 7003 e Entrega 18/12 -> nec 14/12/2026 (> 11/12/2026)
    ordens.loc[ordens["Ordem"] == "5003", "Fábrica"] = "CADEIRAS"
    ordens.loc[ordens["Ordem"] == "5003", "Pedido"] = "7003"

    cons = _df_cons(
        [
            _cons_row("5001", "8CAD0005CC", 5),
            _cons_row("5002", "8CAD0005CC", 8),
            _cons_row("5003", "8CAD0005CC", 6),
        ]
    )
    estoque = _df_estoque(
        [
            _est_row("8CAD0005CC", "TERCEIROS - L", 100),
            _est_row("8CAD0005CC", "UL-ALMOX05 - L", 5),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, estoque, _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    op_fifo_antiga = av["ordens_por_numero"]["5101"]
    op_pedido_7002 = av["ordens_por_numero"]["5102"]

    assert op_fifo_antiga["estoque_item"] == 5.0
    assert op_pedido_7002["estoque_item"] == 5.0

    # OP 5102 (Pedido 7002) recebeu necessidade da OP 5002 (11/12/2026) via Pass 1
    assert op_pedido_7002["data_sugerida"] == "11/12/2026"
    assert op_pedido_7002["gargalo"]["op_consumidora"] == "5002"
    assert op_pedido_7002["gargalo"]["raiz_pedido"] == "7002"

    # OP 5101 (mais antiga em FIFO) recebeu apenas a necessidade restante da OP 5003 (14/12/2026)
    assert op_fifo_antiga["data_sugerida"] == "14/12/2026"
    assert op_fifo_antiga["gargalo"]["op_consumidora"] == "5003"


# ----------------------------------------------------------------------
# 6. Tratamento de datas 2030
# ----------------------------------------------------------------------
def test_tratamento_datas_2030_consumidor_e_propria_op():
    ordens = _df_ordens(
        [
            # Caso A: consumidora em 2030 -> necessidade urgente em data_referencia
            _ordem_row("6001", "8CAD6A", "CADEIRAS", 10, data_entrega="15/05/2030", pedido="8001"),
            _ordem_row("6101", "8CAD0006A", "CC FABRI03", 10, data_entrega="10/12/2026"),
            # Caso B: componente em 2030 com demanda (6102) e sem demanda (6103)
            _ordem_row("6002", "8CAD6B", "CADEIRAS", 10, data_entrega="17/12/2026", pedido="8002"),
            _ordem_row("6102", "8CAD0006B", "CC FABRI03", 10, data_entrega="20/08/2030"),
            _ordem_row("6103", "8CAD0006B", "CC FABRI03", 5, data_entrega="20/08/2030"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("6001", "8CAD0006A", 10),
            _cons_row("6002", "8CAD0006B", 10),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    op_cadeia_2030 = av["ordens_por_numero"]["6101"]
    assert op_cadeia_2030["data_limite_teorica"] == "03/12/2026"
    assert op_cadeia_2030["data_sugerida"] == "03/12/2026"
    assert op_cadeia_2030["origem_2030_cadeia"] is True
    assert op_cadeia_2030["status"] == "CRITICA"

    op_2030_com_demanda = av["ordens_por_numero"]["6102"]
    assert op_2030_com_demanda["status"] == "PRIORIDADE_2030"
    assert op_2030_com_demanda["eh_2030"] is True
    assert op_2030_com_demanda["data_sugerida"] == "11/12/2026"
    assert op_2030_com_demanda["variacao_dias_uteis"] is None

    op_2030_sem_demanda = av["ordens_por_numero"]["6103"]
    assert op_2030_sem_demanda["status"] == "SEM_DEMANDA"
    assert op_2030_sem_demanda["eh_2030"] is True
    assert op_2030_sem_demanda["data_sugerida"] == ""


# ----------------------------------------------------------------------
# 7. Piso em hoje e todas as 5 classificações de status
# ----------------------------------------------------------------------
def test_piso_em_hoje_e_todas_classificacoes():
    # Consumidor 7001 entrega 04/12/2026 (CADEIRAS 4 d.u.) -> data_limite_teorica = 30/11/2026 (< 03/12/2026)
    # Consumidor 7002 entrega 17/12/2026 (CADEIRAS 4 d.u.) -> data_limite_teorica = 11/12/2026
    ordens = _df_ordens(
        [
            _ordem_row("7001", "8CAD7A", "CADEIRAS", 10, data_entrega="04/12/2026", pedido="9201"),
            _ordem_row("7002", "8CAD7B", "CADEIRAS", 15, data_entrega="17/12/2026", pedido="9202"),
            # CRITICA com piso em hoje (30/11 -> sugerida 03/12, entrega atual 08/12)
            _ordem_row("7101", "8CAD0007A", "CC FABRI03", 5, data_entrega="08/12/2026"),
            # Atrasada/hoje com necessidade vencida (30/11 -> sugerida 03/12, entrega atual 03/12) => CRITICA
            _ordem_row("7102", "8CAD0007A", "CC FABRI03", 5, data_entrega="03/12/2026"),
            # PODE_POSTERGAR (teórico 11/12 > hoje 03/12, entrega atual 04/12)
            _ordem_row("7103", "8CAD0007B", "CC FABRI03", 5, data_entrega="04/12/2026"),
            # PRIORIDADE_2030 (sugerida 11/12, entrega atual 10/06/2030)
            _ordem_row("7104", "8CAD0007B", "CC FABRI03", 5, data_entrega="10/06/2030"),
            # MANTER explícito (entrega atual 11/12 == teórico 11/12)
            _ordem_row("7106", "8CAD0007B", "CC FABRI03", 5, data_entrega="11/12/2026"),
            # SEM_DEMANDA (componente sem consumidor)
            _ordem_row("7105", "8CAD0007C", "CC FABRI03", 5, data_entrega="09/12/2026"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("7001", "8CAD0007A", 10),
            _cons_row("7002", "8CAD0007B", 15),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    crit = av["ordens_por_numero"]["7101"]
    assert crit["data_limite_teorica"] == "30/11/2026"
    assert crit["data_sugerida"] == "03/12/2026"
    assert crit["status"] == "CRITICA"
    assert crit["variacao_dias_uteis"] < 0

    vencida_hoje = av["ordens_por_numero"]["7102"]
    assert vencida_hoje["data_limite_teorica"] == "30/11/2026"
    assert vencida_hoje["data_sugerida"] == "03/12/2026"
    assert vencida_hoje["status"] == "CRITICA"
    assert vencida_hoje["variacao_dias_uteis"] < 0

    post = av["ordens_por_numero"]["7103"]
    assert post["status"] == "PODE_POSTERGAR"
    assert post["variacao_dias_uteis"] > 0

    prio = av["ordens_por_numero"]["7104"]
    assert prio["status"] == "PRIORIDADE_2030"

    manter = av["ordens_por_numero"]["7106"]
    assert manter["data_limite_teorica"] == "11/12/2026"
    assert manter["data_sugerida"] == "11/12/2026"
    assert manter["status"] == "MANTER"
    assert manter["variacao_dias_uteis"] == 0

    sem_dem = av["ordens_por_numero"]["7105"]
    assert sem_dem["status"] == "SEM_DEMANDA"


def test_regressao_atrasada_cadeia_2030_e_teorico_vencido_nunca_pode_postergar():
    # Espelho da OP 2029040 + variantes de 2030 e teórico vencido:
    # Caso 1: Raiz comercial 9701 (Entrega Pedido 10/12/2026, Rep 0 -> pronto 09/12 - 7 d.u. = 30/11)
    #         -> Intermediária 9702 (2030, CC FABRI01 3 d.u. -> 30/11 - 3 d.u. = 25/11 < DATA_REF 03/12)
    #         -> Filha atrasada 9703 (entrega 30/11 < 03/12) => CRITICA (nunca PODE_POSTERGAR), var_du < 0
    # Caso 2: Raiz 2030 (9711) -> Filha atrasada 9712 (entrega 30/11 < 03/12) => CRITICA, var_du == 0
    # Caso 3: Raiz sem 2030 (9721, Entrega 04/12, CADEIRAS 4 d.u. -> nec 30/11 < 03/12)
    #         -> Filha atrasada 9722 (entrega 01/12 < 03/12) => CRITICA, var_du < 0
    ordens = _df_ordens(
        [
            _ordem_row(
                "9701",
                "1MESA97",
                "CC ACABA01",
                2,
                data_entrega="09/12/2026",
                pedido="97001",
                entrega_pedido="10/12/2026",
            ),
            _ordem_row("9702", "2TAM97", "CC FABRI01", 2, data_entrega="10/06/2030"),
            _ordem_row("9703", "8TAM97", "CC FABRI03", 2, data_entrega="30/11/2026"),
            _ordem_row("9711", "8CAD97B", "CADEIRAS", 2, data_entrega="15/07/2030", pedido="97002"),
            _ordem_row("9712", "8PE97B", "CC FABRI03", 2, data_entrega="30/11/2026"),
            _ordem_row("9721", "8CAD97C", "CADEIRAS", 2, data_entrega="04/12/2026", pedido="97003"),
            _ordem_row("9722", "8PE97C", "CC FABRI03", 2, data_entrega="01/12/2026"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("9701", "2TAM97", 2),
            _cons_row("9702", "8TAM97", 2),
            _cons_row("9711", "8PE97B", 2),
            _cons_row("9721", "8PE97C", 2),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    c1 = av["ordens_por_numero"]["9703"]
    assert c1["em_atraso"] is True
    assert c1["origem_2030_cadeia"] is True
    assert c1["data_limite_teorica"] == "25/11/2026"
    assert c1["data_sugerida"] == "03/12/2026"
    assert c1["status"] == "CRITICA"
    assert c1["variacao_dias_uteis"] < 0

    c2 = av["ordens_por_numero"]["9712"]
    assert c2["em_atraso"] is True
    assert c2["origem_2030_cadeia"] is True
    assert c2["data_limite_teorica"] == "03/12/2026"
    assert c2["data_sugerida"] == "03/12/2026"
    assert c2["status"] == "CRITICA"
    assert c2["variacao_dias_uteis"] == 0

    c3 = av["ordens_por_numero"]["9722"]
    assert c3["em_atraso"] is True
    assert c3["origem_2030_cadeia"] is False
    assert c3["data_limite_teorica"] == "30/11/2026"
    assert c3["data_sugerida"] == "03/12/2026"
    assert c3["status"] == "CRITICA"
    assert c3["variacao_dias_uteis"] < 0


# ----------------------------------------------------------------------
# 8. Propagação de cadeia_tem_prazo_pendente
# ----------------------------------------------------------------------
def test_cadeia_tem_prazo_pendente_subgrupo_pendente_vs_definido():
    ordens = _df_ordens(
        [
            _ordem_row("8001", "8CAD8", "CADEIRAS", 10, data_entrega="17/12/2026", pedido="9301"),
            # Subgrupo pendente em CC FABRI03: 8MEP0001CC
            _ordem_row("8101", "8MEP0001CC", "CC FABRI03", 5, data_entrega="04/12/2026"),
            # Subgrupo definido em CC FABRI03: 8CADEPETD002CC (consumido por CADEIRAS definida)
            _ordem_row("8102", "8CADEPETD002CC", "CC FABRI03", 5, data_entrega="04/12/2026"),
            # Subgrupo definido em CC FABRI03, mas consumido pelo item pendente 8MEP0001CC
            _ordem_row("8103", "8CADEPETD002CC", "CC FABRI03", 5, data_entrega="04/12/2026"),
        ]
    )
    # Deixa 8102 e 8103 em itens separados de mesmo prefixo definido para isolar a cadeia
    ordens.loc[ordens["Ordem"] == "8103", "Item"] = "8CADEPETD003CC"
    cons = _df_cons(
        [
            _cons_row("8001", "8MEP0001CC", 5),
            _cons_row("8001", "8CADEPETD002CC", 5),
            _cons_row("8101", "8CADEPETD003CC", 5),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    pendente_proprio = av["ordens_por_numero"]["8101"]
    assert pendente_proprio["prazo_proprio_pendente"] is True
    assert pendente_proprio["cadeia_tem_prazo_pendente"] is True

    definido_cadeia_limpa = av["ordens_por_numero"]["8102"]
    assert definido_cadeia_limpa["prazo_proprio_du"] == 11
    assert definido_cadeia_limpa["prazo_proprio_pendente"] is False
    assert definido_cadeia_limpa["cadeia_tem_prazo_pendente"] is False

    definido_herda_pendencia = av["ordens_por_numero"]["8103"]
    assert definido_herda_pendencia["prazo_proprio_pendente"] is False
    assert definido_herda_pendencia["cadeia_tem_prazo_pendente"] is True


# ----------------------------------------------------------------------
# 9. Proteção contra ciclos no grafo (A -> B -> A)
# ----------------------------------------------------------------------
def test_protecao_contra_ciclo_no_grafo():
    ordens = _df_ordens(
        [
            _ordem_row("9001", "ITEM_CICLO_A", "CC FABRI03", 10, data_entrega="10/12/2026", pedido="9401"),
            _ordem_row("9002", "ITEM_CICLO_B", "CC FABRI03", 10, data_entrega="10/12/2026", pedido="9401"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("9001", "ITEM_CICLO_B", 10),
            _cons_row("9002", "ITEM_CICLO_A", 10),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )
    assert "9001" in av["ordens_por_numero"]
    assert "9002" in av["ordens_por_numero"]


# ----------------------------------------------------------------------
# 10. Drill-down, filtros, Excel (2 abas), snapshot real e FastAPI TestClient
# ----------------------------------------------------------------------
def test_filtros_e_drilldown_manutencao():
    ordens = _df_ordens(
        [
            _ordem_row("1101", "8CAD11", "CADEIRAS", 15, data_entrega="17/12/2026", pedido="9501"),
            # Atrasada + desdobramento (após 1103 [2030] absorver 10, 1102 absorve 5 de 20 -> postergável 15)
            _ordem_row("1102", "8CADEPETD002CC", "CC FABRI03", 20, data_entrega="01/12/2026"),
            # Irmã do mesmo item em 2030 totalmente alocada (saldo 10 == consumo absorvido 10 -> sem desdobramento)
            _ordem_row("1103", "8CADEPETD002CC", "CC FABRI03", 10, data_entrega="15/08/2030"),
        ]
    )
    cons = _df_cons([_cons_row("1101", "8CADEPETD002CC", 15)])
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )

    sem_2030 = manutencao_ordens.filtrar_e_paginar_manutencao(av, {"filtro_2030": "excluir_2030"})
    assert {r["ordem"] for r in sem_2030["itens"]} == {"1102"}

    so_2030 = manutencao_ordens.filtrar_e_paginar_manutencao(av, {"filtro_2030": "apenas_2030"})
    assert {r["ordem"] for r in so_2030["itens"]} == {"1103"}

    so_atrasadas = manutencao_ordens.filtrar_e_paginar_manutencao(av, {"apenas_atrasadas": True})
    assert {r["ordem"] for r in so_atrasadas["itens"]} == {"1102"}

    so_desdobr = manutencao_ordens.filtrar_e_paginar_manutencao(av, {"apenas_desdobramento": True})
    assert {r["ordem"] for r in so_desdobr["itens"]} == {"1102"}

    det = manutencao_ordens.montar_detalhe_ordem(av, "1102")
    assert det["resumo"]["ordem"] == "1102"
    assert len(det["fatias"]) == 2  # 1 ativa + 1 sobra_sem_demanda
    assert len(det["arvore_impacto"]) == 2  # raiz (1101) + alvo (1102)
    assert {op["ordem"] for op in det["outras_ops_item"]} == {"1102", "1103"}

    inexistente = manutencao_ordens.montar_detalhe_ordem(av, "99999999")
    assert "erro" in inexistente


def test_geracao_excel_duas_abas_openpyxl(tmp_path):
    ordens = _df_ordens(
        [
            _ordem_row("1201", "8CAD12", "CADEIRAS", 5, data_entrega="17/12/2026", pedido="9601"),
            _ordem_row("1202", "8CADEPETD002CC", "CC FABRI03", 15, data_entrega="01/12/2026"),
        ]
    )
    cons = _df_cons([_cons_row("1201", "8CADEPETD002CC", 5)])
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )
    linhas_ordens, linhas_fatias = manutencao_ordens.gerar_linhas_excel_manutencao(av)
    assert linhas_ordens
    assert linhas_fatias

    arquivo = tmp_path / "teste_manutencao.xlsx"
    with pd.ExcelWriter(arquivo, engine="openpyxl") as xw:
        pd.DataFrame(linhas_ordens).to_excel(xw, sheet_name="Manutencao_Ordens", index=False)
        pd.DataFrame(linhas_fatias).to_excel(xw, sheet_name="Detalhamento_Fatias", index=False)

    wb = openpyxl.load_workbook(arquivo)
    try:
        assert wb.sheetnames == ["Manutencao_Ordens", "Detalhamento_Fatias"]
        assert wb["Manutencao_Ordens"].max_row >= 2
        assert wb["Detalhamento_Fatias"].max_row >= 2
    finally:
        wb.close()


def test_integracao_snapshot_real_desempenho_e_item_8CAARPET0002CC():
    dfs, _ = service.carregar_snapshot()
    divisao = service.carregar_divisao_fabricas()

    t0 = time.perf_counter()
    av = manutencao_ordens.avaliar_manutencao_ordens(
        raw_ordens=dfs.get("ordens"),
        raw_cons=dfs.get("cons"),
        raw_estoque=dfs.get("estoque"),
        divisao_fabricas=divisao,
    )
    duracao = time.perf_counter() - t0

    assert duracao < 5.0, f"Avaliação excedeu 5s: {duracao:.2f}s"
    assert len(av["ordens_lista"]) > 0
    assert "8CAARPET0002CC" in av["ops_por_item"]
    ops_item = av["ops_por_item"]["8CAARPET0002CC"]
    assert ops_item
    assert any(op in av["ordens_por_numero"] for op in ops_item)

    # Invariantes globais no snapshot real
    dref_iso = av["data_referencia_iso"]
    for item in av["ordens_lista"]:
        if item["origem_2030_cadeia"] and not item["eh_2030"]:
            assert item["status"] != "PODE_POSTERGAR", f"2030 em cadeia como PODE_POSTERGAR: {item['ordem']}"
        if item["status"] == "PODE_POSTERGAR":
            assert (item["variacao_dias_uteis"] or 0) > 0, f"PODE_POSTERGAR sem folga positiva: {item['ordem']}"
            assert item["data_limite_teorica_iso"] > dref_iso, f"PODE_POSTERGAR sem teórico futuro: {item['ordem']}"
        if item["status"] == "CRITICA" and item["variacao_dias_uteis"] is not None:
            assert item["variacao_dias_uteis"] <= 0, f"CRITICA com variação positiva: {item['ordem']}"


def test_endpoints_fastapi_manutencao_ordens():
    client = TestClient(main.app)

    resp_lista = client.post(
        "/ver_estoque/api/call/obter_manutencao_ordens",
        json={"payload": {"page": 0, "page_size": 10}},
    )
    assert resp_lista.status_code == 200
    dados_lista = resp_lista.json()
    assert dados_lista["total_registros"] > 0
    assert len(dados_lista["itens"]) > 0
    assert "metricas" in dados_lista
    m_api = dados_lista["metricas"]
    for chave_saldo in (
        "saldo_avaliadas",
        "saldo_em_atraso",
        "saldo_pode_postergar",
        "saldo_atrasadas_postergaveis",
        "saldo_criticas",
        "saldo_manter",
        "saldo_sem_demanda",
        "saldo_prioridade_2030",
        "saldo_desdobramento",
        "saldo_prazo_pendente",
    ):
        assert chave_saldo in m_api
        assert isinstance(m_api[chave_saldo], (int, float))

    assert (
        m_api["saldo_pode_postergar"]
        + m_api["saldo_criticas"]
        + m_api["saldo_manter"]
        + m_api["saldo_sem_demanda"]
        + m_api["saldo_prioridade_2030"]
    ) == pytest.approx(m_api["saldo_avaliadas"], abs=0.05)

    op_exemplo = dados_lista["itens"][0]["ordem"]
    resp_det = client.post(
        "/ver_estoque/api/call/obter_detalhe_manutencao_ordem",
        json={"payload": {"ordem": op_exemplo}},
    )
    assert resp_det.status_code == 200
    dados_det = resp_det.json()
    assert dados_det["resumo"]["ordem"] == op_exemplo
    assert "fatias" in dados_det
    assert "arvore_impacto" in dados_det
    assert "outras_ops_item" in dados_det

    resp_regras = client.post(
        "/ver_estoque/api/call/obter_regras_prazos_producao",
        json={"payload": {}},
    )
    assert resp_regras.status_code == 200
    dados_regras = resp_regras.json()
    assert len(dados_regras["regras"]) > 0
    assert len(dados_regras["pendencias"]) > 0
    assert dados_regras["margem_expedicao_dias"] == settings.MARGEM_EXPEDICAO_DIAS

    resp_excel = client.post(
        "/ver_estoque/api/call/exportar_manutencao_ordens_excel",
        json={"payload": {"filtros": {"busca": op_exemplo}}},
    )
    assert resp_excel.status_code == 200
    dados_excel = resp_excel.json()
    assert dados_excel["status"] == "ok"
    assert dados_excel["nome"].endswith(".xlsx")

    caminho_xlsx = settings.EXPORTS_DIR / dados_excel["nome"]
    try:
        assert caminho_xlsx.exists()
        wb = openpyxl.load_workbook(caminho_xlsx)
        try:
            assert wb.sheetnames == ["Manutencao_Ordens", "Detalhamento_Fatias"]
            assert wb["Manutencao_Ordens"].max_row >= 2
        finally:
            wb.close()
    finally:
        caminho_xlsx.unlink(missing_ok=True)


def test_avaliar_manutencao_ordens_usa_descricao_item_para_prazo():
    # Raiz em CADEIRAS com Entrega Pedido = 18/12/2026 (Rep 0 -> margem 1 -> alvo pronto 17/12/2026):
    # - OP 9001 ("COMPENSADO ASSENTO CADEIRA") deve usar 15 d.u.
    # - OP 9002 ("CADEIRA ABRACO - OSSO FREIJO") deve usar 4 d.u.
    # Filha 9003 consome apenas 9001 (15 d.u. antes de 17/12 = 26/11/2026).
    # Filha 9004 consome apenas 9002 (4 d.u. antes de 17/12 = 11/12/2026).
    ordens = _df_ordens(
        [
            _ordem_row(
                "9001",
                "2COMP9001",
                "CADEIRAS",
                2,
                data_entrega="17/12/2026",
                pedido="90001",
                entrega_pedido="18/12/2026",
                representante="0",
                descricao="COMPENSADO ASSENTO CADEIRA",
            ),
            _ordem_row(
                "9002",
                "2CAD9002",
                "CADEIRAS",
                2,
                data_entrega="17/12/2026",
                pedido="90002",
                entrega_pedido="18/12/2026",
                representante="0",
                descricao="CADEIRA ABRACO - OSSO FREIJO",
            ),
            _ordem_row("9003", "8CADEPETD002CC", "CC FABRI03", 2, data_entrega="10/12/2026"),
            _ordem_row("9004", "8CADEPETD003CC", "CC FABRI03", 2, data_entrega="01/12/2026"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("9001", "8CADEPETD002CC", 2),
            _cons_row("9002", "8CADEPETD003CC", 2),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens, cons, _df_estoque([]), _DIVISAO_FABRICAS_TESTE, data_referencia=DATA_REF
    )
    r9003 = av["ordens_por_numero"]["9003"]
    r9004 = av["ordens_por_numero"]["9004"]

    assert av["fatias_por_ordem"]["9003"][0]["lt_consumidor_du"] == 15
    assert av["fatias_por_ordem"]["9004"][0]["lt_consumidor_du"] == 4
    assert r9003["data_limite_teorica"] == "26/11/2026"
    assert r9003["status"] == "CRITICA"
    assert r9004["data_limite_teorica"] == "11/12/2026"
    assert r9004["status"] == "PODE_POSTERGAR"

    det_9003 = manutencao_ordens.montar_detalhe_ordem(av, "9003")
    assert det_9003["arvore_impacto"][0]["prazo_producao_du"] == 15


# ----------------------------------------------------------------------
# 11. Comportamento por fábrica: cadeia paralela e tratamento 2030
# ----------------------------------------------------------------------
_DIVISAO_SOFA_TESTE = {
    "dados": [
        {"Local": "LE FABRI02", "Fabrica": "ESTOFADOS ACABADOS"},
        {"Local": "ESTOF UL", "Fabrica": "UNILIDER ACABADOS"},
        {"Local": "CADEIRAS", "Fabrica": "SALA DE JANTAR"},
        {"Local": "PES ACABA", "Fabrica": "ESTOFADOS COMPONENTES"},
        {"Local": "PEZINHO", "Fabrica": "ESTOFADOS COMPONENTES"},
        {"Local": "CC FABRI03", "Fabrica": "SALA DE JANTAR"},
    ]
}


def test_cenario_completo_sofa_pes_acaba_2030_paralela_e_pezinho_sem_2030():
    # LE FABRI02 (9 d.u.): Entrega Pedido 06/01/2027 (Rep 0 -> pronto 05/01/2027, ab_teor = 09/12/2026)
    # PES ACABA (7 d.u., 2030, paralela + adotar_abertura_pai):
    #   adota ab_efetiva_pai=09/12/2026, alvo_pronto = min(05/01, 09/12 + 7 d.u. = 18/12/2026) -> MANTER
    # PEZINHO (5 d.u., sequencial):
    #   recebe necessidade ancorada em 09/12/2026, origem_2030_cadeia=False -> PODE_POSTERGAR
    ordens = _df_ordens(
        [
            _ordem_row(
                "20001",
                "1SOFA_LE",
                "LE FABRI02",
                4,
                data_entrega="05/01/2027",
                pedido="55001",
                entrega_pedido="06/01/2027",
                representante="0",
            ),
            _ordem_row("20002", "8PES001", "PES ACABA", 4, data_entrega="15/06/2030"),
            _ordem_row("20003", "2PE001", "PEZINHO", 4, data_entrega="04/12/2026"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("20001", "8PES001", 4),
            _cons_row("20002", "2PE001", 4),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens,
        cons,
        _df_estoque([]),
        _DIVISAO_SOFA_TESTE,
        data_referencia=DATA_REF,
        config_fabricas=comportamento_fabricas.CONFIG_PADRAO_FABRICAS,
    )

    pes = av["ordens_por_numero"]["20002"]
    assert pes["eh_2030"] is True
    assert pes["modo_programacao"] == "paralela"
    assert pes["adotou_abertura_pai"] is True
    assert pes["adotou_abertura_2030"] is True
    assert pes["data_abertura_sugerida"] == "09/12/2026"
    assert pes["data_limite_teorica"] == "18/12/2026"
    assert pes["data_sugerida"] == "18/12/2026"
    assert pes["status"] == "MANTER"
    assert pes["variacao_dias_uteis"] == 0

    pezinho = av["ordens_por_numero"]["20003"]
    assert pezinho["origem_2030_cadeia"] is False
    assert pezinho["data_limite_teorica"] == "09/12/2026"
    assert pezinho["data_sugerida"] == "09/12/2026"
    assert pezinho["status"] == "PODE_POSTERGAR"
    assert pezinho["variacao_dias_uteis"] > 0


@pytest.mark.parametrize(
    "data_entrega_le,entrega_pedido_le",
    [
        ("01/12/2026", "06/01/2027"),  # Data Entrega < Hoje (03/12/2026)
        ("10/12/2026", "03/12/2026"),  # Alvo Pronto (02/12/2026) < Hoje
        ("15/06/2030", ""),  # LE FABRI02 em 2030
    ],
)
def test_sofa_le_fabri02_atrasado_ou_2030_mantem_prioridade_2030(
    data_entrega_le, entrega_pedido_le
):
    ordens = _df_ordens(
        [
            _ordem_row(
                "21001",
                "1SOFA_ATRASO",
                "LE FABRI02",
                4,
                data_entrega=data_entrega_le,
                pedido="55002",
                entrega_pedido=entrega_pedido_le,
                representante="0",
            ),
            _ordem_row("21002", "8PES002", "PES ACABA", 4, data_entrega="15/06/2030"),
            _ordem_row("21003", "2PE002", "PEZINHO", 4, data_entrega="04/12/2026"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("21001", "8PES002", 4),
            _cons_row("21002", "2PE002", 4),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens,
        cons,
        _df_estoque([]),
        _DIVISAO_SOFA_TESTE,
        data_referencia=DATA_REF,
        config_fabricas=comportamento_fabricas.CONFIG_PADRAO_FABRICAS,
    )

    pes = av["ordens_por_numero"]["21002"]
    assert pes["status"] == "PRIORIDADE_2030"
    assert pes["adotou_abertura_2030"] is False

    pezinho = av["ordens_por_numero"]["21003"]
    assert pezinho["status"] == "CRITICA"
    assert pezinho["origem_2030_cadeia"] is True


def test_sofa_le_fabri02_entrega_futura_com_abertura_teorica_vencida_classifica_critica():
    # LE FABRI02 (9 d.u.): Entrega Pedido 10/12/2026 (Rep 0 -> pronto 09/12 >= DATA_REF 03/12),
    # Data Entrega 09/12/2026 (>= DATA_REF), mas ab_teor = 09/12 - 9 d.u. = 26/11/2026 (< DATA_REF).
    # PES ACABA (7 d.u., 2030) adota abertura 26/11 -> alvo 07/12/2026, piso abertura 03/12 -> entrega efetiva 14/12/2026 -> CRITICA.
    ordens = _df_ordens(
        [
            _ordem_row(
                "22001",
                "1SOFA_VENC",
                "LE FABRI02",
                4,
                data_entrega="09/12/2026",
                pedido="55003",
                entrega_pedido="10/12/2026",
                representante="0",
            ),
            _ordem_row("22002", "8PES003", "PES ACABA", 4, data_entrega="15/06/2030"),
            _ordem_row("22003", "2PE003", "PEZINHO", 4, data_entrega="04/12/2026"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("22001", "8PES003", 4),
            _cons_row("22002", "2PE003", 4),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens,
        cons,
        _df_estoque([]),
        _DIVISAO_SOFA_TESTE,
        data_referencia=DATA_REF,
        config_fabricas=comportamento_fabricas.CONFIG_PADRAO_FABRICAS,
    )

    pes = av["ordens_por_numero"]["22002"]
    assert pes["adotou_abertura_2030"] is True
    assert pes["data_limite_teorica"] == "07/12/2026"
    assert pes["data_abertura_sugerida"] == "03/12/2026"
    assert pes["status"] == "CRITICA"
    assert pes["variacao_dias_uteis"] < 0

    pezinho = av["ordens_por_numero"]["22003"]
    assert pezinho["data_limite_teorica"] == "26/11/2026"
    assert pezinho["data_sugerida"] == "03/12/2026"
    assert pezinho["status"] == "CRITICA"


def test_pes_acaba_nao_2030_em_modo_paralelo_classificacoes_e_lt_filho_maior_que_pai():
    # Parte 1: LE FABRI02 (9 d.u., pronto 05/01/2027, ab_teor 09/12/2026) -> PES ACABA (7 d.u., alvo paralelo 18/12/2026)
    # Parte 2: CADEIRAS (4 d.u., entrega 17/12/2026, ab_teor 11/12/2026) -> PES ACABA (7 d.u. > 4 d.u.)
    #   ab_max_caber = 17/12 - 7 d.u. = 08/12/2026 (< 11/12/2026) => dt_ab_filho = 08/12/2026, dt_alvo_filho = 17/12/2026
    ordens = _df_ordens(
        [
            _ordem_row(
                "23001",
                "1SOFA_PAR_A",
                "LE FABRI02",
                12,
                data_entrega="05/01/2027",
                pedido="55010",
                entrega_pedido="06/01/2027",
                representante="0",
            ),
            _ordem_row("23002", "8PES_ADIANT", "PES ACABA", 4, data_entrega="10/12/2026"),
            _ordem_row("23003", "8PES_ATRAS", "PES ACABA", 4, data_entrega="04/01/2027"),
            _ordem_row("23004", "8PES_EXATO", "PES ACABA", 4, data_entrega="18/12/2026"),
            _ordem_row("23010", "8CAD_LT4", "CADEIRAS", 5, data_entrega="17/12/2026", pedido="55011"),
            _ordem_row("23011", "8PES_LT7", "PES ACABA", 5, data_entrega="17/12/2026"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("23001", "8PES_ADIANT", 4),
            _cons_row("23001", "8PES_ATRAS", 4),
            _cons_row("23001", "8PES_EXATO", 4),
            _cons_row("23010", "8PES_LT7", 5),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens,
        cons,
        _df_estoque([]),
        _DIVISAO_SOFA_TESTE,
        data_referencia=DATA_REF,
        config_fabricas=comportamento_fabricas.CONFIG_PADRAO_FABRICAS,
    )

    adiant = av["ordens_por_numero"]["23002"]
    assert adiant["modo_programacao"] == "paralela"
    assert adiant["data_limite_teorica"] == "18/12/2026"
    assert adiant["status"] == "PODE_POSTERGAR"
    assert adiant["variacao_dias_uteis"] > 0

    atras = av["ordens_por_numero"]["23003"]
    assert atras["data_limite_teorica"] == "18/12/2026"
    assert atras["status"] == "CRITICA"
    assert atras["variacao_dias_uteis"] < 0

    exato = av["ordens_por_numero"]["23004"]
    assert exato["data_limite_teorica"] == "18/12/2026"
    assert exato["status"] == "MANTER"
    assert exato["variacao_dias_uteis"] == 0

    lt_maior = av["ordens_por_numero"]["23011"]
    assert lt_maior["adotou_abertura_pai"] is True
    assert lt_maior["data_abertura_sugerida"] == "08/12/2026"
    assert lt_maior["data_limite_teorica"] == "17/12/2026"
    assert lt_maior["status"] == "MANTER"


def test_filtro_fabricas_consumidoras_paralelo_e_offset_dias_uteis():
    # Configura PES ACABA paralela apenas para LE FABRI02 (e sequencial para ESTOF UL)
    cfg_filtro = {
        "PES ACABA": comportamento_fabricas.ConfigComportamentoFabrica(
            fabrica="PES ACABA",
            modo_programacao="paralela",
            fabricas_consumidoras_paralelo=("LE FABRI02",),
            comportamento_2030="adotar_abertura_pai",
            offset_dias_uteis=0,
        )
    }
    ordens_base = _df_ordens(
        [
            _ordem_row(
                "24001",
                "1SOFA_LE2",
                "LE FABRI02",
                4,
                data_entrega="05/01/2027",
                pedido="55020",
                entrega_pedido="06/01/2027",
                representante="0",
            ),
            _ordem_row(
                "24002",
                "1SOFA_UL2",
                "ESTOF UL",
                4,
                data_entrega="05/01/2027",
                pedido="55021",
                entrega_pedido="06/01/2027",
                representante="0",
            ),
            _ordem_row("24003", "8PES_PAR", "PES ACABA", 4, data_entrega="18/12/2026"),
            _ordem_row("24004", "8PES_SEQ", "PES ACABA", 4, data_entrega="09/12/2026"),
        ]
    )
    cons_base = _df_cons(
        [
            _cons_row("24001", "8PES_PAR", 4),
            _cons_row("24002", "8PES_SEQ", 4),
        ]
    )
    av_filtro = manutencao_ordens.avaliar_manutencao_ordens(
        ordens_base,
        cons_base,
        _df_estoque([]),
        _DIVISAO_SOFA_TESTE,
        data_referencia=DATA_REF,
        config_fabricas=cfg_filtro,
    )

    r_par = av_filtro["ordens_por_numero"]["24003"]
    assert r_par["modo_programacao"] == "paralela"
    assert r_par["adotou_abertura_pai"] is True
    assert r_par["data_limite_teorica"] == "18/12/2026"

    r_seq = av_filtro["ordens_por_numero"]["24004"]
    assert r_seq["modo_programacao"] == "sequencial"
    assert r_seq["adotou_abertura_pai"] is False
    assert r_seq["data_limite_teorica"] == "09/12/2026"

    # Testa offset_dias_uteis +2 (antecipa 2 d.u.) e -2 (posterga 2 d.u.) em modo paralelo e sequencial
    # Pai CADEIRAS (4 d.u.): entrega 15/12/2026 -> pronto 15/12, ab_teor = 09/12/2026
    # Filho PES ACABA (7 d.u., paralelo):
    #   offset +2 -> limite_fim = 11/12/2026, ab_max = 02/12/2026, dt_alvo_filho = 11/12/2026
    #   offset -2 -> limite_fim = 17/12/2026, ab_max = 08/12/2026, dt_alvo_filho = 17/12/2026
    # Filho CC FABRI03 (sequencial, ab_teor = 09/12/2026):
    #   offset +2 -> dt_alvo_filho = 07/12/2026
    #   offset -2 -> dt_alvo_filho = 11/12/2026
    ordens_off = _df_ordens(
        [
            _ordem_row("24101", "8CAD_OFF", "CADEIRAS", 4, data_entrega="15/12/2026", pedido="55022"),
            _ordem_row("24102", "8PES_OFF", "PES ACABA", 4, data_entrega="15/12/2026"),
            _ordem_row("24103", "8CADEPETD002CC", "CC FABRI03", 4, data_entrega="09/12/2026"),
        ]
    )
    cons_off = _df_cons(
        [
            _cons_row("24101", "8PES_OFF", 4),
            _cons_row("24101", "8CADEPETD002CC", 4),
        ]
    )

    cfg_mais2 = {
        "PES ACABA": comportamento_fabricas.ConfigComportamentoFabrica(
            fabrica="PES ACABA",
            modo_programacao="paralela",
            offset_dias_uteis=2,
        ),
        "CC FABRI03": comportamento_fabricas.ConfigComportamentoFabrica(
            fabrica="CC FABRI03",
            modo_programacao="sequencial",
            offset_dias_uteis=2,
        ),
    }
    av_mais2 = manutencao_ordens.avaliar_manutencao_ordens(
        ordens_off,
        cons_off,
        _df_estoque([]),
        _DIVISAO_SOFA_TESTE,
        data_referencia=DATA_REF,
        config_fabricas=cfg_mais2,
    )
    assert av_mais2["ordens_por_numero"]["24102"]["data_limite_teorica"] == "11/12/2026"
    assert av_mais2["ordens_por_numero"]["24103"]["data_limite_teorica"] == "07/12/2026"

    cfg_menos2 = {
        "PES ACABA": comportamento_fabricas.ConfigComportamentoFabrica(
            fabrica="PES ACABA",
            modo_programacao="paralela",
            offset_dias_uteis=-2,
        ),
        "CC FABRI03": comportamento_fabricas.ConfigComportamentoFabrica(
            fabrica="CC FABRI03",
            modo_programacao="sequencial",
            offset_dias_uteis=-2,
        ),
    }
    av_menos2 = manutencao_ordens.avaliar_manutencao_ordens(
        ordens_off,
        cons_off,
        _df_estoque([]),
        _DIVISAO_SOFA_TESTE,
        data_referencia=DATA_REF,
        config_fabricas=cfg_menos2,
    )
    assert av_menos2["ordens_por_numero"]["24102"]["data_limite_teorica"] == "17/12/2026"
    assert av_menos2["ordens_por_numero"]["24103"]["data_limite_teorica"] == "11/12/2026"


def test_endpoints_fastapi_configuracao_fabricas(tmp_path, monkeypatch):
    arquivo_tmp = tmp_path / "COMPORTAMENTO_FABRICAS.json"
    monkeypatch.setattr(settings, "COMPORTAMENTO_FABRICAS_FILE", arquivo_tmp)
    service._invalidar_cache_manutencao()

    client = TestClient(main.app)
    try:
        # 1. GET/obter inicial (sem arquivo -> default PES ACABA paralelo)
        resp_get = client.post(
            "/ver_estoque/api/call/obter_configuracao_fabricas",
            json={"payload": {}},
        )
        assert resp_get.status_code == 200
        dados_get = resp_get.json()
        assert dados_get["resumo"]["total_fabricas"] > 0
        por_fab = {item["fabrica"]: item for item in dados_get["itens"]}
        assert por_fab["PES ACABA"]["modo_programacao"] == "paralela"
        assert por_fab["PES ACABA"]["comportamento_2030"] == "adotar_abertura_pai"

        # 2. Salvar configuração customizada e confirmar invalidação do cache em memória
        service._global_cache_manutencao_ordens = {"marcador_cache": True}
        resp_save = client.post(
            "/ver_estoque/api/call/salvar_configuracao_fabricas",
            json={
                "payload": {
                    "regras": {
                        "PES ACABA": {
                            "modo_programacao": "sequencial",
                            "comportamento_2030": "prioridade_urgente",
                            "offset_dias_uteis": 0,
                        },
                        "METALURGIA": {
                            "modo_programacao": "paralela",
                            "fabricas_consumidoras_paralelo": ["LE FABRI02"],
                            "comportamento_2030": "adotar_abertura_pai",
                            "offset_dias_uteis": 2,
                            "observacao": "Teste endpoint",
                        },
                    }
                }
            },
        )
        assert resp_save.status_code == 200
        dados_save = resp_save.json()
        assert dados_save["status"] == "ok"
        assert arquivo_tmp.exists()
        assert service._global_cache_manutencao_ordens is None

        por_fab_save = {item["fabrica"]: item for item in dados_save["itens"]}
        assert por_fab_save["PES ACABA"]["modo_programacao"] == "sequencial"
        assert por_fab_save["METALURGIA"]["modo_programacao"] == "paralela"
        assert por_fab_save["METALURGIA"]["fabricas_consumidoras_paralelo"] == ["LE FABRI02"]
        assert por_fab_save["METALURGIA"]["offset_dias_uteis"] == 2

        # 3. Erro de validação tratado pelo endpoint
        resp_err = client.post(
            "/ver_estoque/api/call/salvar_configuracao_fabricas",
            json={
                "payload": {
                    "regras": {
                        "METALURGIA": {"modo_programacao": "invalido"},
                    }
                }
            },
        )
        assert resp_err.status_code == 200
        assert "erro" in resp_err.json()

        # 4. Restaurar padrão e confirmar invalidação do cache
        service._global_cache_manutencao_ordens = {"marcador_cache": True}
        resp_rest = client.post(
            "/ver_estoque/api/call/restaurar_configuracao_fabricas_padrao",
            json={"payload": {}},
        )
        assert resp_rest.status_code == 200
        dados_rest = resp_rest.json()
        assert dados_rest["status"] == "ok"
        assert service._global_cache_manutencao_ordens is None

        por_fab_rest = {item["fabrica"]: item for item in dados_rest["itens"]}
        assert por_fab_rest["PES ACABA"]["modo_programacao"] == "paralela"
        assert por_fab_rest["PES ACABA"]["comportamento_2030"] == "adotar_abertura_pai"
        assert por_fab_rest["METALURGIA"]["modo_programacao"] == "sequencial"
        assert por_fab_rest["METALURGIA"]["customizada"] is False
    finally:
        service._invalidar_cache_manutencao()


def test_metricas_saldos_por_cenario():
    # Raiz 13001 (CADEIRAS 4 d.u., Entrega 04/12/2026) -> nec 30/11/2026 (< DATA_REF 03/12)
    # Raiz 13002 (CADEIRAS 4 d.u., Entrega 17/12/2026) -> nec 11/12/2026
    ordens = _df_ordens(
        [
            _ordem_row("13001", "8CAD13A", "CADEIRAS", 12.5, data_entrega="04/12/2026", pedido="9801"),
            _ordem_row("13002", "8CAD13B", "CADEIRAS", 30.0, data_entrega="17/12/2026", pedido="9802"),
            # CRITICA + em_atraso + prazo_pendente (8MEP0001CC em CC FABRI03)
            _ordem_row("13101", "8MEP0001CC", "CC FABRI03", 12.5, data_entrega="01/12/2026"),
            # PODE_POSTERGAR + em_atraso + pode_desdobrar (consome 5 de 20 -> sobra 15 sem demanda)
            _ordem_row("13102", "8CADEPETD002CC", "CC FABRI03", 20.0, data_entrega="01/12/2026"),
            # PODE_POSTERGAR (sem atraso, sem desdobramento)
            _ordem_row("13103", "8CADEPETD003CC", "CC FABRI03", 7.25, data_entrega="04/12/2026"),
            # MANTER
            _ordem_row("13104", "8CADEPETD004CC", "CC FABRI03", 8.0, data_entrega="11/12/2026"),
            # PRIORIDADE_2030
            _ordem_row("13105", "8CADEPETD005CC", "CC FABRI03", 5.0, data_entrega="10/06/2030"),
            # SEM_DEMANDA + em_atraso
            _ordem_row("13106", "8CADEPETD006CC", "CC FABRI03", 3.75, data_entrega="02/12/2026"),
        ]
    )
    cons = _df_cons(
        [
            _cons_row("13001", "8MEP0001CC", 12.5),
            _cons_row("13002", "8CADEPETD002CC", 5.0),
            _cons_row("13002", "8CADEPETD003CC", 7.25),
            _cons_row("13002", "8CADEPETD004CC", 8.0),
            _cons_row("13002", "8CADEPETD005CC", 5.0),
        ]
    )
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens,
        cons,
        _df_estoque([]),
        _DIVISAO_FABRICAS_TESTE,
        data_referencia=DATA_REF,
        config_fabricas={},
    )

    res_todos = manutencao_ordens.filtrar_e_paginar_manutencao(av)
    m = res_todos["metricas"]

    assert m["total_avaliadas"] == 6
    assert m["total_em_atraso"] == 3
    assert m["total_pode_postergar"] == 2
    assert m["total_atrasadas_postergaveis"] == 1
    assert m["total_criticas"] == 1
    assert m["total_manter"] == 1
    assert m["total_sem_demanda"] == 1
    assert m["total_prioridade_2030"] == 1
    assert m["total_desdobramento"] == 1
    assert m["total_prazo_pendente"] == 1

    assert m["saldo_avaliadas"] == 56.5
    assert m["saldo_em_atraso"] == 36.25
    assert m["saldo_pode_postergar"] == 27.25
    assert m["saldo_atrasadas_postergaveis"] == 20.0
    assert m["saldo_criticas"] == 12.5
    assert m["saldo_manter"] == 8.0
    assert m["saldo_sem_demanda"] == 3.75
    assert m["saldo_prioridade_2030"] == 5.0
    assert m["saldo_desdobramento"] == 20.0
    assert m["saldo_prazo_pendente"] == 12.5

    assert (
        round(
            m["saldo_pode_postergar"]
            + m["saldo_criticas"]
            + m["saldo_manter"]
            + m["saldo_sem_demanda"]
            + m["saldo_prioridade_2030"],
            2,
        )
        == m["saldo_avaliadas"]
    )

    res_crit = manutencao_ordens.filtrar_e_paginar_manutencao(av, {"status": "CRITICA"})
    mc = res_crit["metricas"]
    assert mc["total_avaliadas"] == 1
    assert mc["total_criticas"] == 1
    assert mc["total_pode_postergar"] == 0
    assert mc["saldo_avaliadas"] == 12.5
    assert mc["saldo_criticas"] == 12.5
    assert mc["saldo_em_atraso"] == 12.5
    assert mc["saldo_prazo_pendente"] == 12.5
    assert mc["saldo_pode_postergar"] == 0.0


def test_filtros_periodo_e_2030_manutencao_ordens():
    # Raiz 1401 (CADEIRAS, Rep 0 -> margem 1, LT 4 d.u., Entrega Pedido = 18/12/2026)
    # -> data_alvo_pronto = 17/12/2026 -> abertura teorica = 11/12/2026
    # Filha 1402 (CC FABRI03): abertura 01/12/2026, entrega atual 10/12/2026, sugerida 11/12/2026, entrega pedido raiz 18/12/2026
    # Filha 1403 (CC FABRI03): abertura 04/12/2026, entrega atual 15/12/2026, sem demanda (sugerida vazia), entrega_pedido propria 22/12/2026
    # Filha 1404 (CC FABRI03, 2030): abertura 19/09/2030, entrega atual 15/06/2030, sem demanda
    ordens = _df_ordens(
        [
            _ordem_row(
                "1401",
                "8CAD14",
                "CADEIRAS",
                10,
                data_abertura="02/12/2026",
                data_entrega="17/12/2026",
                pedido="9401",
                entrega_pedido="18/12/2026",
                representante="0",
            ),
            _ordem_row(
                "1402",
                "8CADEPETD002CC",
                "CC FABRI03",
                10,
                data_abertura="01/12/2026",
                data_entrega="10/12/2026",
            ),
            _ordem_row(
                "1403",
                "8CADEPETD002CC",
                "CC FABRI03",
                5,
                data_abertura="04/12/2026",
                data_entrega="15/12/2026",
                entrega_pedido="22/12/2026",
            ),
            _ordem_row(
                "1404",
                "8CADEPETD004CC",
                "CC FABRI03",
                5,
                data_abertura="19/09/2030",
                data_entrega="15/06/2030",
            ),
        ]
    )
    cons = _df_cons([_cons_row("1401", "8CADEPETD002CC", 10)])
    av = manutencao_ordens.avaliar_manutencao_ordens(
        ordens,
        cons,
        _df_estoque([]),
        _DIVISAO_FABRICAS_TESTE,
        data_referencia=DATA_REF,
        config_fabricas={},
    )

    # 1. Abertura da OP ('abertura_op') estrita
    res_ab = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {"tipo_data": "abertura_op", "data_inicio": "2026-12-03", "data_fim": "2026-12-10"},
    )
    assert {r["ordem"] for r in res_ab["itens"]} == {"1403"}

    # 2. Entrega da OP ('entrega_op' e alias legado 'entrega_atual')
    res_ent_op = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {"tipo_data": "entrega_op", "data_inicio": "2026-12-01", "data_fim": "2026-12-12"},
    )
    res_ent_atual = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {"tipo_data": "entrega_atual", "data_inicio": "2026-12-01", "data_fim": "2026-12-12"},
    )
    assert {r["ordem"] for r in res_ent_op["itens"]} == {"1402"}
    assert {r["ordem"] for r in res_ent_atual["itens"]} == {"1402"}

    # 3. Entrega do Pedido ('entrega_pedido' e alias legado 'entrega_pedido_raiz')
    res_ent_ped = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {"tipo_data": "entrega_pedido", "data_inicio": "2026-12-18", "data_fim": "2026-12-19"},
    )
    res_ent_ped_leg = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {"tipo_data": "entrega_pedido_raiz", "data_inicio": "2026-12-18", "data_fim": "2026-12-19"},
    )
    assert {r["ordem"] for r in res_ent_ped["itens"]} == {"1402"}
    assert {r["ordem"] for r in res_ent_ped_leg["itens"]} == {"1402"}

    # Fallback para entrega_pedido própria da OP (1403 sem gargalo)
    res_ent_ped_fb = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {"tipo_data": "entrega_pedido", "data_inicio": "2026-12-20", "data_fim": "2026-12-25"},
    )
    assert {r["ordem"] for r in res_ent_ped_fb["itens"]} == {"1403"}

    # 4. Data Sugerida ('data_sugerida')
    res_sug = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {"tipo_data": "data_sugerida", "data_inicio": "2026-12-11", "data_fim": "2026-12-11"},
    )
    assert {r["ordem"] for r in res_sug["itens"]} == {"1402"}

    # 5. Regras de Ordens 2030 frente ao período ('todos', 'incluir_fora_periodo', 'excluir_2030', 'apenas_2030')
    res_2030_inc = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {
            "tipo_data": "abertura_op",
            "data_inicio": "2026-12-03",
            "data_fim": "2026-12-10",
            "filtro_2030": "incluir_fora_periodo",
        },
    )
    assert {r["ordem"] for r in res_2030_inc["itens"]} == {"1403", "1404"}

    res_2030_exc = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {"filtro_2030": "excluir_2030"},
    )
    assert {r["ordem"] for r in res_2030_exc["itens"]} == {"1402", "1403"}

    res_2030_apenas_per = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {
            "tipo_data": "entrega_op",
            "data_inicio": "2030-06-01",
            "data_fim": "2030-06-30",
            "filtro_2030": "apenas_2030",
        },
    )
    assert {r["ordem"] for r in res_2030_apenas_per["itens"]} == {"1404"}

    res_2030_apenas_fora = manutencao_ordens.filtrar_e_paginar_manutencao(
        av,
        {
            "tipo_data": "entrega_op",
            "data_inicio": "2026-12-01",
            "data_fim": "2026-12-31",
            "filtro_2030": "apenas_2030",
        },
    )
    assert res_2030_apenas_fora["itens"] == []
