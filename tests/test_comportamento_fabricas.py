import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import comportamento_fabricas, prazos_producao  # noqa: E402


def test_defaults_config_padrao_pes_acaba():
    assert "PES ACABA" in comportamento_fabricas.CONFIG_PADRAO_FABRICAS
    cfg = comportamento_fabricas.CONFIG_PADRAO_FABRICAS["PES ACABA"]
    assert cfg.fabrica == "PES ACABA"
    assert cfg.modo_programacao == "paralela"
    assert cfg.fabricas_consumidoras_paralelo == ()
    assert cfg.comportamento_2030 == "adotar_abertura_pai"
    assert cfg.offset_dias_uteis == 0
    assert cfg.eh_padrao() is False

    padrao_seq = comportamento_fabricas.ConfigComportamentoFabrica(fabrica="CADEIRAS")
    assert padrao_seq.eh_padrao() is True
    assert padrao_seq.to_dict() == {
        "fabrica": "CADEIRAS",
        "modo_programacao": "sequencial",
        "fabricas_consumidoras_paralelo": [],
        "comportamento_2030": "prioridade_urgente",
        "offset_dias_uteis": 0,
        "observacao": "",
    }


def test_eh_paralela_para_regras():
    cfg_todas = comportamento_fabricas.ConfigComportamentoFabrica(
        fabrica="PES ACABA",
        modo_programacao="paralela",
        fabricas_consumidoras_paralelo=(),
    )
    assert cfg_todas.eh_paralela_para("LE FABRI02") is True
    assert cfg_todas.eh_paralela_para("ESTOF UL") is True

    cfg_restrita = comportamento_fabricas.ConfigComportamentoFabrica(
        fabrica="PES ACABA",
        modo_programacao="paralela",
        fabricas_consumidoras_paralelo=("LE FABRI02", "CADEIRAS"),
    )
    assert cfg_restrita.eh_paralela_para("le fabri02") is True
    assert cfg_restrita.eh_paralela_para("  CADEIRAS. ") is True
    assert cfg_restrita.eh_paralela_para("ESTOF UL") is False

    cfg_seq = comportamento_fabricas.ConfigComportamentoFabrica(
        fabrica="PES ACABA",
        modo_programacao="sequencial",
        fabricas_consumidoras_paralelo=("LE FABRI02",),
    )
    assert cfg_seq.eh_paralela_para("LE FABRI02") is False
    assert cfg_seq.eh_paralela_para("ESTOF UL") is False


def test_validar_e_normalizar_regra_normalizacoes_e_limites():
    obs_longa = "X" * 350
    cfg = comportamento_fabricas.validar_e_normalizar_regra(
        "  pes   acaba. ",
        {
            "modo_programacao": " PARALELA ",
            "comportamento_2030": " ADOTAR_ABERTURA_PAI ",
            "offset_dias_uteis": "3",
            "fabricas_consumidoras_paralelo": [
                " le  fabri02 ",
                "PES ACABA",
                "ul-almox05",
                "LE FABRI02",
                "",
            ],
            "observacao": f"  {obs_longa}  ",
        },
    )
    assert cfg.fabrica == "PES ACABA"
    assert cfg.modo_programacao == "paralela"
    assert cfg.comportamento_2030 == "adotar_abertura_pai"
    assert cfg.offset_dias_uteis == 3
    # Remove auto-referência ("PES ACABA"), normaliza, deduplica e ordena
    assert cfg.fabricas_consumidoras_paralelo == ("LE FABRI02", "UL-ALMOX05")
    assert len(cfg.observacao) == comportamento_fabricas.OBS_MAX_LEN
    assert cfg.observacao == "X" * comportamento_fabricas.OBS_MAX_LEN

    # String separada por vírgula e limpeza automática quando sequencial
    cfg_seq = comportamento_fabricas.validar_e_normalizar_regra(
        "metalurgia",
        {
            "modo_programacao": "sequencial",
            "fabricas_consumidoras_paralelo": "LE FABRI02, CADEIRAS, METALURGIA",
            "offset_dias_uteis": -30,
        },
    )
    assert cfg_seq.fabrica == "METALURGIA"
    assert cfg_seq.modo_programacao == "sequencial"
    assert cfg_seq.fabricas_consumidoras_paralelo == ()
    assert cfg_seq.offset_dias_uteis == -30

    # Limite superior +30 e offset vazio -> 0
    cfg_lim = comportamento_fabricas.validar_e_normalizar_regra(
        "cadeiras", {"offset_dias_uteis": 30}
    )
    assert cfg_lim.offset_dias_uteis == 30
    cfg_vazio = comportamento_fabricas.validar_e_normalizar_regra(
        "cadeiras", {"offset_dias_uteis": ""}
    )
    assert cfg_vazio.offset_dias_uteis == 0


@pytest.mark.parametrize(
    "fabrica,dados",
    [
        ("", {}),
        ("   ", {}),
        ("PES ACABA", "nao_eh_dict"),
        ("PES ACABA", {"modo_programacao": "hibrida"}),
        ("PES ACABA", {"comportamento_2030": "ignorar_tudo"}),
        ("PES ACABA", {"offset_dias_uteis": True}),
        ("PES ACABA", {"offset_dias_uteis": False}),
        ("PES ACABA", {"offset_dias_uteis": "abc"}),
        ("PES ACABA", {"offset_dias_uteis": -31}),
        ("PES ACABA", {"offset_dias_uteis": 31}),
        ("PES ACABA", {"modo_programacao": "paralela", "fabricas_consumidoras_paralelo": 123}),
    ],
)
def test_validar_e_normalizar_regra_erros(fabrica, dados):
    with pytest.raises(ValueError):
        comportamento_fabricas.validar_e_normalizar_regra(fabrica, dados)


def test_carregar_e_salvar_configuracao_atomica(tmp_path):
    arquivo = tmp_path / "COMPORTAMENTO_FABRICAS.json"

    # Arquivo inexistente retorna CONFIG_PADRAO_FABRICAS
    inicial = comportamento_fabricas.carregar_configuracao_fabricas(caminho=arquivo)
    assert set(inicial.keys()) == set(comportamento_fabricas.CONFIG_PADRAO_FABRICAS.keys())
    assert inicial["PES ACABA"].modo_programacao == "paralela"
    assert not arquivo.exists()

    # Salvar descartando entradas 100% padrão
    salvas = comportamento_fabricas.salvar_configuracao_fabricas(
        {
            "cadeiras": {
                "modo_programacao": "sequencial",
                "fabricas_consumidoras_paralelo": [],
                "comportamento_2030": "prioridade_urgente",
                "offset_dias_uteis": 0,
                "observacao": "   ",
            },
            "pes acaba": {
                "modo_programacao": "paralela",
                "fabricas_consumidoras_paralelo": ["LE FABRI02", "PES ACABA"],
                "comportamento_2030": "adotar_abertura_pai",
                "offset_dias_uteis": 2,
                "observacao": "Regra customizada",
            },
        },
        caminho=arquivo,
    )
    assert list(salvas.keys()) == ["PES ACABA"]
    assert salvas["PES ACABA"].fabricas_consumidoras_paralelo == ("LE FABRI02",)
    assert salvas["PES ACABA"].offset_dias_uteis == 2

    # Nenhum arquivo temporário deixado no diretório
    assert [p.name for p in tmp_path.iterdir()] == ["COMPORTAMENTO_FABRICAS.json"]

    bruto = json.loads(arquivo.read_text(encoding="utf-8"))
    assert bruto["versao"] == 1
    assert bruto["atualizado_em"]
    assert list(bruto["fabricas"].keys()) == ["PES ACABA"]
    assert "CADEIRAS" not in bruto["fabricas"]

    recarregado = comportamento_fabricas.carregar_configuracao_fabricas(caminho=arquivo)
    assert recarregado == salvas

    # Arquivo existente com fabricas vazio retorna {} (não aplica padrão implícito)
    arquivo_vazio = tmp_path / "VAZIO.json"
    arquivo_vazio.write_text(
        json.dumps({"versao": 1, "atualizado_em": "2026-12-03T10:00:00", "fabricas": {}}),
        encoding="utf-8",
    )
    assert comportamento_fabricas.carregar_configuracao_fabricas(caminho=arquivo_vazio) == {}

    # Salvar todas padrão gera arquivo vazio de customizações
    salvas_vazias = comportamento_fabricas.salvar_configuracao_fabricas(
        {"CADEIRAS": {"modo_programacao": "sequencial"}},
        caminho=arquivo,
    )
    assert salvas_vazias == {}
    assert comportamento_fabricas.carregar_configuracao_fabricas(caminho=arquivo) == {}

    with pytest.raises(ValueError):
        comportamento_fabricas.salvar_configuracao_fabricas(["invalido"], caminho=arquivo)  # type: ignore[arg-type]


def test_restaurar_padrao_fabricas(tmp_path):
    arquivo = tmp_path / "COMPORTAMENTO_FABRICAS.json"
    comportamento_fabricas.salvar_configuracao_fabricas(
        {
            "METALURGIA": {"modo_programacao": "paralela", "offset_dias_uteis": -1},
        },
        caminho=arquivo,
    )
    assert "PES ACABA" not in comportamento_fabricas.carregar_configuracao_fabricas(caminho=arquivo)

    restaurado = comportamento_fabricas.restaurar_padrao_fabricas(caminho=arquivo)
    assert set(restaurado.keys()) == set(comportamento_fabricas.CONFIG_PADRAO_FABRICAS.keys())
    assert restaurado["PES ACABA"].modo_programacao == "paralela"
    assert restaurado["PES ACABA"].comportamento_2030 == "adotar_abertura_pai"

    lido = comportamento_fabricas.carregar_configuracao_fabricas(caminho=arquivo)
    assert set(lido.keys()) == {"PES ACABA"}


def test_listar_fabricas_com_configuracao_mescla_e_resumo(tmp_path):
    arquivo = tmp_path / "COMPORTAMENTO_FABRICAS.json"
    comportamento_fabricas.salvar_configuracao_fabricas(
        {
            "PES ACABA": {
                "modo_programacao": "paralela",
                "comportamento_2030": "adotar_abertura_pai",
                "observacao": "Padrão paralelo",
            },
            "FABRICA_CUSTOM": {
                "modo_programacao": "paralela",
                "fabricas_consumidoras_paralelo": ["LE FABRI02"],
                "comportamento_2030": "prioridade_urgente",
                "offset_dias_uteis": 1,
            },
        },
        caminho=arquivo,
    )

    divisao = {
        "metadados_fabricas": {
            "ESTOFADOS COMPONENTES": {"nome": "Estofados Componentes", "ordem": 1},
            "ESTOFADOS ACABADOS": {"nome": "Estofados Acabados", "ordem": 2},
        },
        "dados": [
            {"Local": "PES ACABA", "Fabrica": "ESTOFADOS COMPONENTES"},
            {"Local": "LE FABRI02", "Fabrica": "ESTOFADOS ACABADOS"},
        ],
    }

    res = comportamento_fabricas.listar_fabricas_com_configuracao(
        divisao_fabricas=divisao,
        locais_snapshot=["FABRICA_SNAP", "  le fabri02  "],
        caminho=arquivo,
    )

    por_fab = {item["fabrica"]: item for item in res["itens"]}
    expected_total = len(
        set(prazos_producao.REGRAS_PRAZOS_FABRICA.keys()) | {"FABRICA_CUSTOM", "FABRICA_SNAP"}
    )
    assert res["resumo"] == {
        "total_fabricas": expected_total,
        "total_paralelas": 2,
        "total_adotar_2030": 1,
        "total_customizadas": 2,
    }
    assert res["atualizado_em"]
    assert res["fabricas_disponiveis"] == [i["fabrica"] for i in res["itens"]]

    assert por_fab["PES ACABA"]["fabrica_grupo"] == "ESTOFADOS COMPONENTES"
    assert por_fab["PES ACABA"]["grupo_nome"] == "Estofados Componentes"
    assert por_fab["PES ACABA"]["prazo_padrao_du"] == 7
    assert por_fab["PES ACABA"]["customizada"] is True

    assert por_fab["LE FABRI02"]["fabrica_grupo"] == "ESTOFADOS ACABADOS"
    assert por_fab["LE FABRI02"]["prazo_padrao_du"] == 9
    assert por_fab["LE FABRI02"]["customizada"] is False

    assert por_fab["FABRICA_SNAP"]["fabrica_grupo"] == "OUTROS"
    assert por_fab["FABRICA_SNAP"]["prazo_padrao_du"] is None
    assert por_fab["FABRICA_SNAP"]["modo_programacao"] == "sequencial"
    assert por_fab["FABRICA_SNAP"]["customizada"] is False

    assert por_fab["FABRICA_CUSTOM"]["fabricas_consumidoras_paralelo"] == ["LE FABRI02"]
    assert por_fab["FABRICA_CUSTOM"]["offset_dias_uteis"] == 1

    # Grupos ordenados por ordem (1, 2, ..., 99 OUTROS)
    codigos_grupos = [g["codigo"] for g in res["grupos_disponiveis"]]
    assert codigos_grupos[:2] == ["ESTOFADOS COMPONENTES", "ESTOFADOS ACABADOS"]
    assert codigos_grupos[-1] == "OUTROS"
