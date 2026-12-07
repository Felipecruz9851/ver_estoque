from datetime import date
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import prazos_producao  # noqa: E402


@pytest.mark.parametrize(
    ("fabrica", "codigo_item", "prazo_esperado"),
    [
        ("AT INSUMO", "1INSUMO0ATMOV", 0),
        ("AT KIT", "1INSUMO0ATPLA", 0),
        ("CORTE AT", "1PRO0001", 0),
        ("AT SOFA", "1INSUMO0ATEST", 1),
        ("AT VIDRO", "1INSVDRAT001", 3),
        ("CORTE", "4PAINELUL001", 3),
        ("CORTE", "4CDAE12TP001", 3),
        ("VIDRACARIA", "4VDR0001", 4),
        ("PLASMA", "2CHA0001", 4),
        ("CADEIRAS", "2COMPCAPM04CC", 4),
        ("ALMOFADAS", "1ALM0001", 5),
        ("COLMEIAS", "4COL0001", 5),
        ("CORTE LE", "2OUTRO01", 5),
        ("CORTE LE", "2PEZ0001", 5),
        ("CORTE LE", "2COMPMIMO01", 5),
        ("LE FABRI01", "2MPR0001", 5),
        ("UL-ALMOX05", "1TP0001MM", 5),
        ("METALURGIA", "2EST0001", 5),
        ("ALUMINIO", "2SUPNEO001", 5),
        ("INOX", "2PER0001", 5),
        ("TAPA FURO", "2TPF0001", 7),
        ("PES ACABA", "2CASI0001", 7),
        ("TAMPOS UL", "2TMP0001", 7),
        ("ACESSORIOS", "2ACE0001", 7),
        ("PORTAS", "2PRT0001", 7),
        ("OSSOPAINEL", "4PAIN0001", 7),
        ("LE FABRI06", "1INSESTAT001", 7),
        ("UL FABRI01", "4GRADE001", 7),
        ("UL ACABA01", "1ROU0001", 7),
        ("CC ACABA01", "1MEHTA0001", 7),
        ("ATELIE", "1ALBS0001", 7),
        ("ATELIE2", "1ALM0001", 7),
        ("ESTOF UL", "1SOFA0001", 9),
        ("LE FABRI02", "1CMLW140003039", 9),
        ("FIBRA", "1FIB0001", 9),
        ("LE FABRI03", "1EST0001", 9),
        ("PLAN_ESP", "1PLA0001", 14),
        ("PLANEJADOS", "1PLA0001", 15),
    ],
)
def test_regras_nominais_unicas_definidas(fabrica, codigo_item, prazo_esperado):
    res = prazos_producao.consultar_prazo_producao(fabrica, codigo_item)
    assert res.prazo_du == prazo_esperado
    assert res.status == "definida"
    assert res.pendente is False


@pytest.mark.parametrize(
    ("fabrica", "codigo_item", "prazo_esperado", "status_esp", "pendente_esp", "regra_esp"),
    [
        # LE ESPUMA
        ("LE ESPUMA", "1ESP293X193X3LE", 1, "definida", False, "subregra:1ESP"),
        ("LE ESPUMA", "2ESF0001LE", 11, "definida", False, "subregra:2ESF"),
        ("LE ESPUMA", "2ESPU001LE", 6, "definida", False, "subregra:2ESP"),
        ("LE ESPUMA", "2CAS0001LE", 6, "definida", False, "subregra:2CAS"),
        # CAPAS LE
        ("CAPAS LE", "2TAPCO0001", 4, "definida", False, "subregra:2TAPCO"),
        ("CAPAS LE", "9CAPAC400C22", 4, "definida", False, "subregra:9CAPAC"),
        ("CAPAS LE", "9CAPA0001", 6, "definida", False, "subregra:9"),
        # PEZINHO
        ("PEZINHO", "2LT00123", 2, "definida", False, "subregra:2LT"),
        ("PEZINHO", "2PEZIM1331002CC", 15, "definida", False, "subregra:2PEZIM"),
        ("PEZINHO", "2PEAPOIM00002CC", 15, "definida", False, "subregra:2PEAPO"),
        ("PEZINHO", "2PEZMN12312CC", 15, "definida", False, "subregra:2PEZMN"),
        ("PEZINHO", "2STRA5001", 15, "definida", False, "subregra:2STRA"),
        ("PEZINHO", "2TRBAN001", 15, "definida", False, "subregra:2TRBAN"),
        ("PEZINHO", "2RP122001", 15, "definida", False, "subregra:2RP1"),
        ("PEZINHO", "2PEZWOD001", 5, "definida", False, "padrao_fabrica"),
        ("PEZINHO", "2QULA1001", 5, "definida", False, "padrao_fabrica"),
        # KIT
        ("KIT", "2KIT00MEDP16", 3, "definida", False, "subregra:2KIT"),
        ("KIT", "5KIT00MEDP16", 3, "definida", False, "subregra:5KIT"),
        ("KIT", "2KITANO3DIZ18E", 3, "definida", False, "padrao_fabrica"),
        ("KIT", "1KITFER0000001", 3, "definida", False, "padrao_fabrica"),
        ("KIT", "5KITANO3DIZ18E", 8, "definida", False, "subregra:5KIT"),
        ("KIT", "5KITOZIC0S3LFK", 8, "definida", False, "subregra:5KIT"),
        ("KIT", "5KITIN00000001", 3, "pendente", True, "subregra:5KITIN0"),
        # AT MOVEIS
        ("AT MOVEIS", "1CORTE000AMAD", 0, "definida", False, "subregra:1CORTE000AMAD"),
        ("AT MOVEIS", "1CORTE000ACAB", 4, "definida", False, "subregra:1CORTE000ACAB"),
        ("AT MOVEIS", "1INSMOVAT001", 7, "definida", False, "subregra:1INSMOV"),
        ("AT MOVEIS", "1PROIN0388759", 7, "definida", False, "subregra:1PROIN"),
        # CC FABRI03: sub-regras puras definidas + resíduo pendente
        ("CC FABRI03", "8CADEPETD002CC", 11, "definida", False, "subregra:8CAD"),
        ("CC FABRI03", "8MEA0001CC", 4, "definida", False, "subregra:8MEA"),
        ("CC FABRI03", "8MEP0001CC", 4, "pendente", True, "padrao_fabrica"),
        # CC FABRI01: sub-regras puras definidas + resíduo pendente
        ("CC FABRI01", "4PXD0001", 3, "definida", False, "subregra:4"),
        ("CC FABRI01", "2BJEQ4250X1800", 3, "definida", False, "subregra:2BJE"),
        ("CC FABRI01", "2MET0001CC", 4, "definida", False, "subregra:2MET"),
        ("CC FABRI01", "2MEP0001CC", 3, "pendente", True, "padrao_fabrica"),
    ],
)
def test_regras_com_subregras_por_item(
    fabrica, codigo_item, prazo_esperado, status_esp, pendente_esp, regra_esp
):
    res = prazos_producao.consultar_prazo_producao(fabrica, codigo_item)
    assert res.prazo_du == prazo_esperado
    assert res.status == status_esp
    assert res.pendente is pendente_esp
    assert res.regra_aplicada == regra_esp


def test_revenda_pendente():
    res = prazos_producao.consultar_prazo_producao("REVENDA", "1REV0001")
    assert res.prazo_du == 20
    assert res.status == "pendente"
    assert res.pendente is True
    assert res.motivo_pendencia != ""


def test_normalizacao_e_fallback():
    res = prazos_producao.consultar_prazo_producao("  ul-almox05 - L ", "1tp0001mm-un")
    assert res.local_producao == "UL-ALMOX05"
    assert res.codigo_item == "1TP0001MM"
    assert res.prazo_du == 5
    assert res.status == "definida"

    res_fb = prazos_producao.consultar_prazo_producao("FABRICA_INEXISTENTE", "ABC")
    assert res_fb.prazo_du == prazos_producao.PRAZO_FALLBACK_DU
    assert res_fb.status == "fallback"
    assert res_fb.pendente is True
    assert res_fb.regra_aplicada == "fallback_padrao"


def test_calendario_fabril_cruzando_carnaval_2026():
    feriados = prazos_producao.carregar_feriados()
    assert "2026-02-16" in feriados
    assert "2026-02-17" in feriados

    dt_entrega = prazos_producao.calcular_data_entrega_producao(date(2026, 2, 13), "VIDRACARIA")
    assert dt_entrega == date(2026, 2, 23)

    dt_inicio = prazos_producao.calcular_data_inicio_producao("23/02/2026", "VIDRACARIA")
    assert dt_inicio == date(2026, 2, 13)

    assert prazos_producao.contar_dias_uteis(date(2026, 2, 13), date(2026, 2, 23)) == 4
    assert prazos_producao.calcular_data_inicio_producao("23/02/2026", "AT INSUMO", "1INSUMO0ATMOV") == date(2026, 2, 23)


def test_listar_regras_e_pendencias_serializaveis():
    regras = prazos_producao.listar_regras_prazos()
    assert len(regras) == 43
    assert "ALMOFADAS" in regras
    assert "UL-ALMOX05" in regras
    statuses = {cfg["status"] for cfg in regras.values()}
    assert statuses <= {"definida", "pendente"}

    pendencias = prazos_producao.listar_pendencias()
    assert len(pendencias) == 6
    texto_pend = json.dumps(pendencias, ensure_ascii=False)
    for termo in ("CC FABRI03", "CC FABRI01", "REVENDA", "5KITIN0"):
        assert termo in texto_pend


def test_validar_contra_csv_sintetico_com_dilatacoes(tmp_path):
    csv_arq = tmp_path / "ordens_teste.csv"
    linhas = [
        "num_ordem;cod_item;dat_entrega;dat_abert;cod_local_prod",
        # VIDRACARIA 4 d.u. (02/03 -> 06/03 = 4 du) - exato
        "1001;4VDR0001;6/3/26 00:00;2/3/26 00:00;VIDRACARIA",
        # VIDRACARIA dilatada por manutencao (02/03 -> 10/03 = 6 du > 4 du)
        "1002;4VDR0002;10/3/26 00:00;2/3/26 00:00;VIDRACARIA",
        # CC FABRI03 8MEP (pendente residual, piso 4 d.u., real 4 d.u.)
        "1003;8MEP0001CC;6/3/26 00:00;2/3/26 00:00;CC FABRI03",
        # Anomalia: local numerico
        "1004;1ABC;6/3/26 00:00;2/3/26 00:00;181853",
        # Anomalia: du negativo
        "1005;4VDR0001;1/3/26 00:00;2/3/26 00:00;VIDRACARIA",
    ]
    csv_arq.write_text("\n".join(linhas), encoding="latin1")

    res = prazos_producao.validar_contra_csv(csv_arq, data_recente="2026-01-01")
    assert res["total_linhas"] == 5
    assert res["validas"] == 3
    assert res["exatas"] == 2
    assert res["dilatadas_manutencao"] == 1
    assert res["abaixo_nominal"] == 0
    assert res["aderencia_nominal_pct"] == 100.0
    assert res["acuracia_sem_dilatadas_pct"] == 100.0
    assert res["anomalias"]["local_numerico_ou_vazio"] == 1
    assert res["anomalias"]["du_negativo"] == 1
    assert res["ordens_pendentes"] == 1
    assert res["sem_pendencias"]["validas"] == 2
    assert res["sem_pendencias"]["exatas"] == 1
    assert res["sem_pendencias"]["dilatadas_manutencao"] == 1
    assert res["sem_pendencias"]["acuracia_sem_dilatadas_pct"] == 100.0
