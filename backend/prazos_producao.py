"""Cálculo, consulta e validação de prazos nominais de produção por local e código/descrição/data do item.

Regras calibradas integralmente contra 177.761 ordens de `Ordens 2026 (Tipo 5 Com Descrição).csv`
(176.833 registros válidos em 0..60 d.u., ano de 2026) utilizando modelagem de
envelope inferior nominal: ordens que sofreram manutenções/reprogramações têm
seus prazos dilatados à direita (`du_real > du_nominal`) e são tratadas como
exceções isoladas na validação, preservando o lead time nominal real da engenharia.

O calendário fabril conta apenas dias úteis (segunda a sexta), descontando
feriados nacionais e recessos/carnaval listados em `backend/feriados.txt`.
"""

from dataclasses import asdict, dataclass
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple
import unicodedata

import numpy as np
import pandas as pd

if __package__:
    from . import settings
else:
    import settings

PRAZO_FALLBACK_DU: int = 7


@dataclass(frozen=True)
class SubRegraPrazo:
    """Sub-regra específica por código do item, descrição, especificação ou período."""

    prefixos: Tuple[str, ...]
    prazo_du: int
    descricao: str
    sufixo: Optional[str] = None
    len_min: Optional[int] = None
    len_max: Optional[int] = None
    excluir_prefixos: Tuple[str, ...] = ()
    status: str = "definida"  # "definida" | "pendente"
    motivo_pendencia: str = ""
    termos_descricao: Tuple[str, ...] = ()
    prefixos_descricao: Tuple[str, ...] = ()
    excluir_termos_descricao: Tuple[str, ...] = ()
    incluir_especificacao: bool = False
    modo_combinacao: str = "AND"  # "AND" | "OR" entre código e descrição
    data_inicio: Optional[str] = None
    data_fim: Optional[str] = None
    somente_sem_descricao: bool = False
    prioridade: int = 0


@dataclass(frozen=True)
class ConfigFabricaPrazo:
    """Configuração de prazo nominal padrão e sub-regras para um local de produção."""

    fabrica: str
    status: str  # "definida" | "pendente"
    prazo_padrao_du: int
    observacao: str
    motivo_pendencia: str = ""
    subregras: Tuple[SubRegraPrazo, ...] = ()


@dataclass(frozen=True)
class ResultadoPrazo:
    """Resultado detalhado da resolução de prazo nominal para (local_producao, codigo_item)."""

    local_producao: str
    codigo_item: str
    prazo_du: int
    status: str  # "definida" | "pendente" | "fallback"
    pendente: bool
    regra_aplicada: str
    observacao: str
    motivo_pendencia: str


# Tabela calibrada por envelope inferior nominal contra 175.865 ordens válidas (43 locais)
REGRAS_PRAZOS_FABRICA: Dict[str, ConfigFabricaPrazo] = {
    # ------------------------------------------------------------------
    # 1. Regras Nominais Únicas Definidas (35 locais)
    # ------------------------------------------------------------------
    "AT INSUMO": ConfigFabricaPrazo(
        fabrica="AT INSUMO",
        status="definida",
        prazo_padrao_du=0,
        observacao="Prazo nominal 0 d.u. (96,9% exato; dilatações acima são exceções).",
    ),
    "AT KIT": ConfigFabricaPrazo(
        fabrica="AT KIT",
        status="definida",
        prazo_padrao_du=0,
        observacao="Prazo nominal 0 d.u. (93,2% exato).",
    ),
    "CORTE AT": ConfigFabricaPrazo(
        fabrica="CORTE AT",
        status="definida",
        prazo_padrao_du=0,
        observacao="Envelope inferior nominal 0 d.u. (faixa 0–1 d.u. em 75,8% / 4 d.u. em 21,0% com mesmo texto).",
    ),
    "AT SOFA": ConfigFabricaPrazo(
        fabrica="AT SOFA",
        status="definida",
        prazo_padrao_du=1,
        observacao="Prazo nominal 1 d.u. (87,1% exato).",
    ),
    "AT VIDRO": ConfigFabricaPrazo(
        fabrica="AT VIDRO",
        status="definida",
        prazo_padrao_du=3,
        observacao="3 d.u. a partir de 01/06/2026 (92,3% exato em Set–Dez); 4 d.u. no período Jan–Mai/2026 (88,9% exato).",
        subregras=(
            SubRegraPrazo(
                prefixos=(),
                prazo_du=4,
                descricao="Regime vigente de 01/01/2026 a 31/05/2026 (88,9% exato em 4 d.u.).",
                data_inicio="2026-01-01",
                data_fim="2026-05-31",
                prioridade=10,
            ),
        ),
    ),
    "CORTE": ConfigFabricaPrazo(
        fabrica="CORTE",
        status="definida",
        prazo_padrao_du=3,
        observacao="Prazo nominal 3 d.u. (<3d=0,0%; 73,9% exato, restante dilatado por manutenção/carga).",
    ),
    "VIDRACARIA": ConfigFabricaPrazo(
        fabrica="VIDRACARIA",
        status="definida",
        prazo_padrao_du=4,
        observacao="Prazo nominal 4 d.u. (97,4% exato; Set-Dez 99,9%).",
    ),
    "PLASMA": ConfigFabricaPrazo(
        fabrica="PLASMA",
        status="definida",
        prazo_padrao_du=4,
        observacao="Envelope inferior nominal 4 d.u. (faixa 4–9 d.u.; mesmo texto em todas as faixas, <4d=0,0%).",
    ),
    "CADEIRAS": ConfigFabricaPrazo(
        fabrica="CADEIRAS",
        status="definida",
        prazo_padrao_du=4,
        observacao="4 d.u. para OSSO (den_item/des_espf_item) ou BASE/BANCO; 15 d.u. para COMPENSADO/ASSENTO/*S4CC sem OSSO.",
        subregras=(
            SubRegraPrazo(
                prefixos=(),
                prazo_du=4,
                descricao="Itens OSSO em den_item ou des_espf_item (prevalece sobre COMPENSADO/ASSENTO; n=1.633).",
                termos_descricao=("OSSO",),
                incluir_especificacao=True,
                prioridade=30,
            ),
            SubRegraPrazo(
                prefixos=(),
                sufixo="S4CC",
                prazo_du=15,
                descricao="COMPENSADO, ASSENTO ou sufixo *S4CC sem OSSO (faixa 15–20 d.u., mediana 15–16 d.u.; n=649).",
                termos_descricao=("COMPENSADO", "ASSENTO"),
                excluir_termos_descricao=("OSSO",),
                incluir_especificacao=True,
                modo_combinacao="OR",
                prioridade=20,
            ),
            SubRegraPrazo(
                prefixos=(),
                prazo_du=4,
                descricao="Estruturas BASE / BANCO sem COMPENSADO/ASSENTO (4 d.u.).",
                termos_descricao=("BASE", "BANCO"),
                excluir_termos_descricao=("COMPENSADO", "ASSENTO"),
                prioridade=10,
            ),
        ),
    ),
    "ALMOFADAS": ConfigFabricaPrazo(
        fabrica="ALMOFADAS",
        status="definida",
        prazo_padrao_du=5,
        observacao="Prazo nominal 5 d.u. (93,0% exato; <5d=0,0%).",
    ),
    "COLMEIAS": ConfigFabricaPrazo(
        fabrica="COLMEIAS",
        status="definida",
        prazo_padrao_du=5,
        observacao="Prazo nominal 5 d.u. (92,5% exato).",
    ),
    "CORTE LE": ConfigFabricaPrazo(
        fabrica="CORTE LE",
        status="definida",
        prazo_padrao_du=5,
        observacao="Prazo nominal 5 d.u. (89,0% exato; <5d=0,1%).",
    ),
    "LE FABRI01": ConfigFabricaPrazo(
        fabrica="LE FABRI01",
        status="definida",
        prazo_padrao_du=5,
        observacao="Prazo nominal 5 d.u. (75,5% exato; <5d=0,0%).",
    ),
    "UL-ALMOX05": ConfigFabricaPrazo(
        fabrica="UL-ALMOX05",
        status="definida",
        prazo_padrao_du=5,
        observacao="5 d.u. a partir de 01/06/2026 (90,0% exato em Jun–Dez); 15 d.u. de 01/01/2026 a 31/05/2026 (88,5% exato).",
        subregras=(
            SubRegraPrazo(
                prefixos=(),
                prazo_du=15,
                descricao="Regime vigente de 01/01/2026 a 31/05/2026 (88,5% exato em 15 d.u.; mudança de parâmetro no 2º semestre).",
                data_inicio="2026-01-01",
                data_fim="2026-05-31",
                prioridade=10,
            ),
        ),
    ),
    "METALURGIA": ConfigFabricaPrazo(
        fabrica="METALURGIA",
        status="definida",
        prazo_padrao_du=5,
        observacao="Envelope inferior nominal 5 d.u. (faixa 5–9 d.u.; FERRAGEM/REFORCO/TAMPO/JANTAR tendem a 5 d.u. em 85%–90%).",
    ),
    "ALUMINIO": ConfigFabricaPrazo(
        fabrica="ALUMINIO",
        status="definida",
        prazo_padrao_du=5,
        observacao="Envelope inferior nominal 5 d.u. (faixa 5–9 d.u.; TUBO/TRAVE/SAPATEIRA/FIXACAO tendem a 5 d.u. em 92%–94%).",
    ),
    "INOX": ConfigFabricaPrazo(
        fabrica="INOX",
        status="definida",
        prazo_padrao_du=5,
        observacao="Envelope inferior nominal 5 d.u. (faixa 5–9 d.u.; LATAO/EMBUTIR/MASCARA/FORNO tendem a 5 d.u. em 88%–95%).",
    ),
    "TAPA FURO": ConfigFabricaPrazo(
        fabrica="TAPA FURO",
        status="definida",
        prazo_padrao_du=7,
        observacao="Prazo nominal 7 d.u. (95,9% exato).",
    ),
    "PES ACABA": ConfigFabricaPrazo(
        fabrica="PES ACABA",
        status="definida",
        prazo_padrao_du=7,
        observacao="Prazo nominal 7 d.u. (94,2% exato; Set-Dez 99,2%).",
    ),
    "TAMPOS UL": ConfigFabricaPrazo(
        fabrica="TAMPOS UL",
        status="definida",
        prazo_padrao_du=7,
        observacao="Prazo nominal 7 d.u. (91,9% exato; <7d=0,0%).",
    ),
    "ACESSORIOS": ConfigFabricaPrazo(
        fabrica="ACESSORIOS",
        status="definida",
        prazo_padrao_du=7,
        observacao="Prazo nominal 7 d.u. (87,5% exato; <7d=0,0%).",
    ),
    "PORTAS": ConfigFabricaPrazo(
        fabrica="PORTAS",
        status="definida",
        prazo_padrao_du=7,
        observacao="Prazo nominal 7 d.u. (85,8% exato; Set-Dez <7d=0,0%).",
    ),
    "OSSOPAINEL": ConfigFabricaPrazo(
        fabrica="OSSOPAINEL",
        status="definida",
        prazo_padrao_du=7,
        observacao="Prazo nominal 7 d.u. (79,1% exato; Set-Dez 100,0%).",
    ),
    "LE FABRI06": ConfigFabricaPrazo(
        fabrica="LE FABRI06",
        status="definida",
        prazo_padrao_du=7,
        observacao="Prazo nominal 7 d.u. (75,9% exato; <7d=0,0%).",
    ),
    "UL FABRI01": ConfigFabricaPrazo(
        fabrica="UL FABRI01",
        status="definida",
        prazo_padrao_du=7,
        observacao="Envelope inferior nominal 7 d.u. (<7d=0,3%; Set-Dez 0,0%).",
    ),
    "UL ACABA01": ConfigFabricaPrazo(
        fabrica="UL ACABA01",
        status="definida",
        prazo_padrao_du=7,
        observacao="Envelope inferior nominal 7 d.u. (<7d=0,7%; dilatações acima por manutenção/reprogramação).",
    ),
    "CC ACABA01": ConfigFabricaPrazo(
        fabrica="CC ACABA01",
        status="definida",
        prazo_padrao_du=7,
        observacao="Envelope inferior nominal 7 d.u. (<7d=0,7%; dilatações acima por manutenção/reprogramação).",
    ),
    "ATELIE": ConfigFabricaPrazo(
        fabrica="ATELIE",
        status="definida",
        prazo_padrao_du=7,
        observacao="Envelope inferior nominal 7 d.u. (faixa 7–11 d.u.; oscila por mês sem separador no texto).",
    ),
    "ATELIE2": ConfigFabricaPrazo(
        fabrica="ATELIE2",
        status="definida",
        prazo_padrao_du=7,
        observacao="Envelope inferior nominal 7 d.u. (faixa 7–13 d.u.; base pequena n=85, sem separador no texto).",
    ),
    "ESTOF UL": ConfigFabricaPrazo(
        fabrica="ESTOF UL",
        status="definida",
        prazo_padrao_du=9,
        observacao="Envelope inferior nominal 9 d.u. (<9d=1,2%; Nov 48%).",
    ),
    "LE FABRI02": ConfigFabricaPrazo(
        fabrica="LE FABRI02",
        status="definida",
        prazo_padrao_du=9,
        observacao="Envelope inferior nominal 9 d.u. (faixa 9–14 d.u.; oscila por mês para 11–14 d.u. em jan/abr/jun/jul).",
    ),
    "FIBRA": ConfigFabricaPrazo(
        fabrica="FIBRA",
        status="definida",
        prazo_padrao_du=9,
        observacao="Envelope inferior nominal 9 d.u. (faixa 9–22 d.u.; alta dispersão sem critério no código/descrição).",
    ),
    "LE FABRI03": ConfigFabricaPrazo(
        fabrica="LE FABRI03",
        status="definida",
        prazo_padrao_du=9,
        observacao="Envelope inferior nominal 9 d.u. (faixa 9–20 d.u.; base pequena n=44, alta dispersão).",
    ),
    "PLAN_ESP": ConfigFabricaPrazo(
        fabrica="PLAN_ESP",
        status="definida",
        prazo_padrao_du=14,
        observacao="Envelope inferior nominal 14 d.u. (faixa 14–22 d.u.; base pequena n=28, sem padrão por texto).",
    ),
    "PLANEJADOS": ConfigFabricaPrazo(
        fabrica="PLANEJADOS",
        status="definida",
        prazo_padrao_du=15,
        observacao="Envelope inferior nominal 15 d.u. (<15d=1,3%; Nov 83%).",
    ),
    # ------------------------------------------------------------------
    # 2. Regras Nominais com Sub-regras por Código, Descrição ou Período
    # ------------------------------------------------------------------
    "LE ESPUMA": ConfigFabricaPrazo(
        fabrica="LE ESPUMA",
        status="definida",
        prazo_padrao_du=6,
        observacao="1 d.u. para 1ESP...; 11 d.u. para 2ESF...; 6 d.u. para 2ESP.../2CAS....",
        subregras=(
            SubRegraPrazo(
                prefixos=("1ESP",),
                prazo_du=1,
                descricao="Espumas avulsas/cortes diretos 1ESP... (100,0% exato — 555/555).",
            ),
            SubRegraPrazo(
                prefixos=("2ESF",),
                prazo_du=11,
                descricao="Subconjuntos 2ESF... (61,0%–73,2% em 11 d.u.; n=41).",
            ),
            SubRegraPrazo(
                prefixos=("2ESP", "2CAS"),
                prazo_du=6,
                descricao="Subconjuntos/lotes 2ESP.../2CAS... (83,8%–91,2% em 6 d.u.; n=228).",
            ),
        ),
    ),
    "CAPAS LE": ConfigFabricaPrazo(
        fabrica="CAPAS LE",
        status="definida",
        prazo_padrao_du=6,
        observacao="4 d.u. para 2TAPCO... / TAPETE INTERNO / 9CAPAC...; 6 d.u. para demais capas 9....",
        subregras=(
            SubRegraPrazo(
                prefixos=("2TAPCO",),
                prazo_du=4,
                descricao="Tapetes/tampões 2TAPCO... ou den_item contendo TAPETE INTERNO (90,3% exato; n=62).",
                termos_descricao=("TAPETE INTERNO",),
                modo_combinacao="OR",
                prioridade=20,
            ),
            SubRegraPrazo(
                prefixos=("9CAPAC",),
                prazo_du=4,
                descricao="Capas 9CAPAC... de 4 d.u. (76,0%–85,7% exato; n=25).",
                prioridade=20,
            ),
            SubRegraPrazo(
                prefixos=("9",),
                prazo_du=6,
                descricao="Capas padrão 9... (6 d.u., 71,6%–74,4% exato; ~5% pontuais em 4 d.u. em PEND-05).",
                prioridade=10,
            ),
        ),
    ),
    "PEZINHO": ConfigFabricaPrazo(
        fabrica="PEZINHO",
        status="definida",
        prazo_padrao_du=5,
        observacao="2 d.u. para 2LT...; 15 d.u. para 2STR/2PEAPO/2PEZIM/2PEZMN/2TRBAN/2RP1 ou RIMA/TRAY/#PE DE APOIO; 5 d.u. padrão.",
        subregras=(
            SubRegraPrazo(
                prefixos=("2LT",),
                prazo_du=2,
                descricao="Peças prefixo 2LT... (92,7% exato — 408/440).",
                prioridade=20,
            ),
            SubRegraPrazo(
                prefixos=("2STR", "2PEAPO", "2PEZIM", "2PEZMN", "2TRBAN", "2RP1"),
                prazo_du=15,
                descricao="Linhas 2STR/2PEAPO/2PEZIM/2PEZMN/2TRBAN/2RP1 ou den_item contendo RIMA, TRAY ou #PE DE APOIO (90%–100% em 15 d.u.).",
                termos_descricao=("RIMA", "TRAY", "#PE DE APOIO"),
                modo_combinacao="OR",
                prioridade=20,
            ),
        ),
    ),
    "KIT": ConfigFabricaPrazo(
        fabrica="KIT",
        status="definida",
        prazo_padrao_du=3,
        observacao="8 d.u. para 5KIT com ambiente planejado/AUTORIZADO na descrição (ou len>=13 sem descrição); 3 d.u. para demais 2KIT/5KIT.",
        subregras=(
            SubRegraPrazo(
                prefixos=("5KITIN0",),
                prazo_du=3,
                descricao="Subgrupo 5KITIN0 >=13 chars (mistura 3 d.u. [36%] e 8 d.u. [47%] sem separador na descrição).",
                len_min=13,
                status="pendente",
                motivo_pendencia="5KITIN0 (631 ordens) tem descrição única 'KIT DE MONTAGEM ASSISTENCIA TECNICA (CLIENTE)' dividida entre 3 e 8 d.u.",
                prioridade=30,
            ),
            SubRegraPrazo(
                prefixos=("5KIT",),
                prazo_du=8,
                descricao="Kits planejados 5KIT com ambiente/AUTORIZADO em den_item (BANHEIRO, DORMITORIO, COZINHA, SALA, CLOSET, ESCRITORIO, AREA, GOURMET, HOME, LAVANDERIA, AUTORIZADO, CORPORATIVO, ROUPARIA, HOSPEDE, DESPENSA).",
                termos_descricao=(
                    "BANHEIRO",
                    "DORMITORIO",
                    "COZINHA",
                    "SALA",
                    "CLOSET",
                    "ESCRITORIO",
                    "AREA",
                    "GOURMET",
                    "HOME",
                    "LAVANDERIA",
                    "AUTORIZADO",
                    "COORPORATIVO",
                    "CORPORATIVO",
                    "ROUPARIA",
                    "HOSPEDE",
                    "DESPENSA",
                ),
                modo_combinacao="AND",
                prioridade=20,
            ),
            SubRegraPrazo(
                prefixos=("5KIT",),
                prazo_du=8,
                descricao="Fallback retrocompatível: 5KIT >=13 caracteres quando den_item não é informada (exceto 5KITIN0).",
                len_min=13,
                excluir_prefixos=("5KITIN0",),
                somente_sem_descricao=True,
                prioridade=15,
            ),
            SubRegraPrazo(
                prefixos=("2KIT", "5KIT"),
                prazo_du=3,
                descricao="Demais kits 2KIT ou 5KIT sem termos de ambiente (77%–86% exato em 3 d.u.).",
                prioridade=10,
            ),
        ),
    ),
    "AT MOVEIS": ConfigFabricaPrazo(
        fabrica="AT MOVEIS",
        status="definida",
        prazo_padrao_du=7,
        observacao="0 d.u. para 1CORTE000AMAD/PLANO DE CORTE sem ACAB; 4 d.u. para 1CORTE000ACAB; 15 d.u. para 1PROI1; 7 d.u. para 1INS e 1PROIN.",
        subregras=(
            SubRegraPrazo(
                prefixos=("1CORTE000ACAB",),
                prazo_du=4,
                descricao="Corte com acabamento 1CORTE000ACAB (87,1% exato; n=93).",
                prioridade=30,
            ),
            SubRegraPrazo(
                prefixos=("1CORTE000AMAD",),
                prazo_du=0,
                descricao="1CORTE000AMAD ou den_item contendo PLANO DE CORTE sem ACAB (81,7% exato em 0 d.u.; n=1.124).",
                termos_descricao=("PLANO DE CORTE",),
                excluir_termos_descricao=("ACAB",),
                modo_combinacao="OR",
                prioridade=20,
            ),
            SubRegraPrazo(
                prefixos=("1PROI1",),
                prazo_du=15,
                descricao="Projetos 1PROI1... (46,9% em 15 d.u.; n=32).",
                prioridade=20,
            ),
            SubRegraPrazo(
                prefixos=("1INS",),
                prazo_du=7,
                descricao="Insumos de assistência móveis 1INS... (85,3% exato; n=557).",
                prioridade=10,
            ),
            SubRegraPrazo(
                prefixos=("1PROIN",),
                prazo_du=7,
                descricao="Peças produzidas 1PROIN... (piso nominal 7 d.u. [41,2%], alternando com 10 d.u. [38,5%] sem separador no texto).",
                prioridade=10,
            ),
        ),
    ),
    # ------------------------------------------------------------------
    # 3. Locais com Sub-regras Puras Definidas + Resíduo Pendente (2 locais)
    # ------------------------------------------------------------------
    "CC FABRI03": ConfigFabricaPrazo(
        fabrica="CC FABRI03",
        status="pendente",
        prazo_padrao_du=4,
        observacao="71 prefixos puros definidos (43 em 11 d.u., 28 em 4 d.u.); resíduo usa heurística provisória por descrição (4 vs 11 d.u.).",
        motivo_pendencia="Prefixos residuais (~3,6k ordens após heurística de descrição) misturam itens nominais de 4 e 11 d.u.; aplicado piso nominal seguro de 4 d.u.",
        subregras=(
            SubRegraPrazo(
                prefixos=(
                    "8CAD", "8CAA", "8MET", "8CAC", "8RAT", "8BND", "8CAF",
                    "8MEQ", "8BNT", "8BUC", "8POA", "8CAM", "8MEO", "8BCT",
                    "8BCR", "8BNR", "8BCP", "8POF", "8CAB", "8BUA", "8MCO",
                    "8POK", "8BNF", "8ESM", "8CAV", "8APA", "8BAE", "8BCA",
                    "8CAU", "8CPA", "8ECR", "8CMC", "8CBM", "8BAP", "8CAT",
                    "8CAL", "8CAP", "8ESP", "8PEP", "8POB", "8POE", "8TPM",
                    "8TPP",
                ),
                prazo_du=11,
                descricao="43 prefixos puros com envelope inferior nominal de 11 d.u. (<10d <= 8%).",
                status="definida",
                prioridade=30,
            ),
            SubRegraPrazo(
                prefixos=(
                    "8CMF", "8MEA", "8BAJ", "8MDP", "8ECC", "8MED", "8TPR",
                    "8EST", "8CBS", "8BUL", "8MEG", "8ESF", "8ESE", "8BCO",
                    "8CBG", "8BAC", "8BJE", "8PEF", "8MEL", "8BAV", "8MEN",
                    "8POR", "8BCC", "8CBR", "8AUR", "8BUD", "8ESA", "8ESL",
                ),
                prazo_du=4,
                descricao="28 prefixos puros com envelope inferior nominal de 4 d.u.",
                status="definida",
                prioridade=30,
            ),
            SubRegraPrazo(
                prefixos=(),
                prazo_du=4,
                descricao="Heurística residual CC FABRI03: den_item inicia com # ou contém AREZZO, FILO, CAMA, FECHAMENTO ou LATERAIS -> 4 d.u. provisório.",
                prefixos_descricao=("#",),
                termos_descricao=("AREZZO", "FILO", "CAMA", "FECHAMENTO", "LATERAIS"),
                status="pendente",
                motivo_pendencia="Resíduo CC FABRI03 roteado heuristicamente para 4 d.u. pela descrição; confirmar regra exata com o PCP (PEND-01).",
                prioridade=15,
            ),
            SubRegraPrazo(
                prefixos=(),
                prazo_du=11,
                descricao="Heurística residual CC FABRI03: den_item contém CADEIRA, POLTRONA, BANQUETA, RACK, APARADOR, ESTANTE, PE TRASEIRO ou PE FRONTAL -> 11 d.u. provisório.",
                termos_descricao=(
                    "CADEIRA",
                    "POLTRONA",
                    "BANQUETA",
                    "RACK",
                    "APARADOR",
                    "ESTANTE",
                    "PE TRASEIRO",
                    "PE FRONTAL",
                ),
                status="pendente",
                motivo_pendencia="Resíduo CC FABRI03 roteado heuristicamente para 11 d.u. pela descrição (~77%–86% >= 11 d.u.); confirmar regra exata com o PCP (PEND-01).",
                prioridade=10,
            ),
        ),
    ),
    "CC FABRI01": ConfigFabricaPrazo(
        fabrica="CC FABRI01",
        status="pendente",
        prazo_padrao_du=3,
        observacao="Prefixos 4... e 28 prefixos 2... definidos (3 ou 4 d.u.); resíduo oscila por mês (3 d.u. mar–jul, 4 d.u. fev/set–dez, 7 d.u. jan/ago).",
        motivo_pendencia="Prefixos residuais 2... (~4,7k ordens, ex.: 2MEP, 2MEV, 2MEM) variam entre 3 e 4 d.u. por mês/carga; aplicado piso seguro de 3 d.u.",
        subregras=(
            SubRegraPrazo(
                prefixos=("4", "2BJE", "2ESF", "2ESL", "2PEF", "2CBR", "2CDB", "2TPB"),
                prazo_du=3,
                descricao="Itens 4... e 7 prefixos 2... puros de 3 d.u.",
                status="definida",
                prioridade=20,
            ),
            SubRegraPrazo(
                prefixos=(
                    "2MET", "2BUC", "2MEQ", "2PEP", "2BAS", "2APS", "2MEO",
                    "2MCO", "2BAE", "2BCT", "2COL", "2APM", "2CML", "2PRR",
                    "2BUA", "2RAT", "2BAP", "2BNA", "2CBM", "2TPP", "2APA",
                ),
                prazo_du=4,
                descricao="21 prefixos 2... puros de 4 d.u. (<4d <= 3%).",
                status="definida",
                prioridade=20,
            ),
        ),
    ),
    # ------------------------------------------------------------------
    # 4. Local Totalmente Pendente por Dependência Externa (1 local)
    # ------------------------------------------------------------------
    "REVENDA": ConfigFabricaPrazo(
        fabrica="REVENDA",
        status="pendente",
        prazo_padrao_du=20,
        observacao="Valor provisório 20 d.u. (faixa 20–31 d.u.; itens com # na descrição sobem para ~25–39 d.u.).",
        motivo_pendencia="473 ordens de 3 a 40+ d.u. variando conforme lead time do fornecedor externo; integrar via apoio_compras/ERP.",
    ),
}

# Lista enxuta de pendências remanescentes após eliminação de exceções dilatadas
PENDENCIAS_PRAZOS: Tuple[Dict[str, Any], ...] = (
    {
        "id": "PEND-01",
        "prioridade": "CRITICA",
        "local_producao": "CC FABRI03",
        "volume_ordens": 6268,
        "prazo_provisorio_du": 4,
        "tipo": "subgrupo_residual",
        "descricao": "71 prefixos puros já definidos (43 em 11 d.u., 28 em 4 d.u.), restando 6.268 ordens residuais (2.718 roteadas heuristicamente pela descrição para 4 ou 11 d.u. e 3.550 sem match usando piso 4 d.u.).",
        "acao_necessaria": "Confirmar com o PCP a regra exata que separa 4 d.u. de 11 d.u. nos prefixos residuais (8MEP, 8MEM, 8ESC, 8MCC, 8APL) para promover a heurística de descrição a regra definitiva.",
    },
    {
        "id": "PEND-02",
        "prioridade": "MEDIA",
        "local_producao": "CC FABRI01",
        "volume_ordens": 4725,
        "prazo_provisorio_du": 3,
        "tipo": "subgrupo_residual",
        "descricao": "Prefixos 4... e 28 prefixos 2... puros já foram separados entre 3 e 4 d.u., restando 4.725 ordens residuais (ex.: 2MEP, 2MEV, 2MEM) que oscilam por mês (3 d.u. mar–jul, 4 d.u. fev/set–dez, 7 d.u. jan/ago).",
        "acao_necessaria": "Confirmar com o PCP se o padrão nominal da CC FABRI01 para esses itens é 3 ou 4 d.u.",
    },
    {
        "id": "PEND-03",
        "prioridade": "ALTA",
        "local_producao": "REVENDA",
        "volume_ordens": 473,
        "prazo_provisorio_du": 20,
        "tipo": "dependencia_externa",
        "descricao": "473 ordens variam de 3 a 40+ d.u. conforme o lead time de cada fornecedor externo (itens com # em den_item sobem para ~25–39 d.u.).",
        "acao_necessaria": "Integrar lead time por item/fornecedor a partir de apoio_compras ou cadastro do ERP.",
    },
    {
        "id": "PEND-04",
        "prioridade": "ALTA",
        "local_producao": "KIT",
        "volume_ordens": 631,
        "prazo_provisorio_du": 3,
        "tipo": "subregra_parcial",
        "descricao": "Apenas o subgrupo 5KITIN0 (>=13 chars, 631 ordens) mistura 3 d.u. (36%) e 8 d.u. (47%) com descrição única 'KIT DE MONTAGEM ASSISTENCIA TECNICA (CLIENTE)'.",
        "acao_necessaria": "Obter atributo que diferencia kit linha (3 d.u.) de kit planejado (8 d.u.) nos códigos 5KITIN0.",
    },
    {
        "id": "PEND-05",
        "prioridade": "BAIXA",
        "local_producao": "CAPAS LE / AT MOVEIS",
        "volume_ordens": 1864,
        "prazo_provisorio_du": 6,
        "tipo": "validacao_excecoes",
        "descricao": "Em CAPAS LE, 573 ordens 9... (não 9CAPAC) saem abaixo de 6 d.u. (4 d.u.); em AT MOVEIS, 1PROIN (1.291 ordens) alterna entre 7 d.u. (532) e 10 d.u. (497) sem diferenciador no texto.",
        "acao_necessaria": "Validar se as 9... abaixo de 6 d.u. em CAPAS LE e os 10 d.u. em 1PROIN são regras específicas de urgência/SLA.",
    },
    {
        "id": "PEND-06",
        "prioridade": "DADOS",
        "local_producao": "MOSTRUARIO / PRODUTO / LOCAIS_NUMERICOS",
        "volume_ordens": 936,
        "prazo_provisorio_du": 7,
        "tipo": "anomalia_dados",
        "descricao": "No CSV completo há 51 ordens com du < 0, 874 com du > 60 (inclui datas 2030/2060), 3 linhas com cod_local_prod numérico e 8 em MOSTRUARIO/PRODUTO.",
        "acao_necessaria": "Manter descarte das anomalias de data e aplicar fallback padrão de 7 d.u. para locais não fabris.",
    },
)


def normalizar_local_producao(local: Any) -> str:
    """Normaliza o nome do local de produção preservando hífens internos (ex.: 'UL-ALMOX05')."""
    if local is None:
        return ""
    if isinstance(local, float) and np.isnan(local):
        return ""
    texto = str(local).strip().rstrip(".")
    if not texto or texto.lower() in ("nan", "none", "nat", ""):
        return ""
    texto = re.sub(r"\s*-\s*[A-Za-z]$", "", texto).strip()
    texto = re.sub(r"\s+", " ", texto)
    return texto.upper()


def normalizar_codigo_item(codigo_item: Any) -> str:
    """Normaliza o código do item removendo sufixos de unidade (-UN, -M2, etc.) e espaços."""
    if codigo_item is None:
        return ""
    if isinstance(codigo_item, float) and np.isnan(codigo_item):
        return ""
    texto = str(codigo_item).strip()
    if not texto or texto.lower() in ("nan", "none", "nat", ""):
        return ""
    return texto.split("-")[0].strip().upper()


def normalizar_texto_item(texto: Any) -> str:
    """Normaliza descrição/especificação do item (maiúsculas, sem acentos e espaços colapsados)."""
    if texto is None:
        return ""
    if isinstance(texto, float) and np.isnan(texto):
        return ""
    s = str(texto).strip()
    if not s or s.lower() in ("nan", "none", "nat", "."):
        return ""
    s_nfkd = unicodedata.normalize("NFKD", s.upper())
    sem_acentos = "".join(ch for ch in s_nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", sem_acentos).strip()


def _converter_data_iso_opcional(data_valor: Any) -> str:
    """Converte data opcional para 'YYYY-MM-DD', retornando '' se ausente ou inválida."""
    if data_valor is None:
        return ""
    if isinstance(data_valor, float) and np.isnan(data_valor):
        return ""
    if isinstance(data_valor, str) and not data_valor.strip():
        return ""
    try:
        return _converter_data_iso(data_valor)
    except ValueError:
        return ""


def _casa_subregra(
    item_norm: str,
    den_norm: str,
    espf_norm: str,
    data_ab_iso: str,
    sub: SubRegraPrazo,
) -> Optional[Tuple[str, str]]:
    """Retorna `(prefixo_ou_codigo_casado, termo_ou_prefixo_desc_casado)` se `sub` aplicar."""
    if sub.somente_sem_descricao and den_norm:
        return None

    if sub.data_inicio or sub.data_fim:
        if not data_ab_iso:
            return None
        if sub.data_inicio and data_ab_iso < sub.data_inicio:
            return None
        if sub.data_fim and data_ab_iso > sub.data_fim:
            return None

    texto_alvo = f"{den_norm} {espf_norm}".strip() if sub.incluir_especificacao else den_norm

    if sub.excluir_prefixos and item_norm and any(item_norm.startswith(exc) for exc in sub.excluir_prefixos):
        return None
    if sub.excluir_termos_descricao and texto_alvo and any(t in texto_alvo for t in sub.excluir_termos_descricao):
        return None

    has_code = bool(sub.prefixos or sub.sufixo or sub.len_min is not None or sub.len_max is not None)
    code_ok = False
    pref_hit = ""
    if has_code:
        if item_norm:
            tam = len(item_norm)
            cond_ok = True
            if sub.sufixo and not item_norm.endswith(sub.sufixo):
                cond_ok = False
            if cond_ok and sub.len_min is not None and tam < sub.len_min:
                cond_ok = False
            if cond_ok and sub.len_max is not None and tam > sub.len_max:
                cond_ok = False
            if cond_ok:
                if sub.prefixos:
                    for pref in sub.prefixos:
                        if item_norm.startswith(pref):
                            code_ok = True
                            pref_hit = pref
                            break
                else:
                    code_ok = True
                    pref_hit = f"*{sub.sufixo}" if sub.sufixo else f"[{sub.len_min or ''}..{sub.len_max or ''}]"

    has_desc = bool(sub.termos_descricao or sub.prefixos_descricao)
    desc_ok = False
    desc_hit = ""
    if has_desc:
        if den_norm:
            for p_desc in sub.prefixos_descricao:
                if den_norm.startswith(p_desc):
                    desc_ok = True
                    desc_hit = f"prefix:{p_desc}"
                    break
        if not desc_ok and texto_alvo:
            for termo in sub.termos_descricao:
                if termo in texto_alvo:
                    desc_ok = True
                    desc_hit = termo
                    break

    if has_code and has_desc:
        if sub.modo_combinacao.upper() == "OR":
            if not (code_ok or desc_ok):
                return None
        elif not (code_ok and desc_ok):
            return None
    elif has_code:
        if not code_ok:
            return None
    elif has_desc:
        if not desc_ok:
            return None

    return pref_hit, desc_hit


def consultar_prazo_producao(
    local_producao: Any,
    codigo_item: Any = "",
    descricao_item: Any = "",
    especificacao_item: Any = "",
    data_abertura: Any = None,
) -> ResultadoPrazo:
    """Retorna o prazo nominal detalhado (em dias úteis) para local, item, descrição/especificação e data de abertura."""
    local_norm = normalizar_local_producao(local_producao)
    item_norm = normalizar_codigo_item(codigo_item)
    den_norm = normalizar_texto_item(descricao_item)
    espf_norm = normalizar_texto_item(especificacao_item)
    data_ab_iso = _converter_data_iso_opcional(data_abertura)

    config = REGRAS_PRAZOS_FABRICA.get(local_norm)
    if config is None:
        return ResultadoPrazo(
            local_producao=local_norm,
            codigo_item=item_norm,
            prazo_du=PRAZO_FALLBACK_DU,
            status="fallback",
            pendente=True,
            regra_aplicada="fallback_padrao",
            observacao=f"Local '{local_norm or 'N/I'}' sem regra específica; aplicado fallback de {PRAZO_FALLBACK_DU} d.u.",
            motivo_pendencia=f"Local '{local_norm or 'N/I'}' não mapeado na base de regras.",
        )

    if config.subregras:
        melhor_score: Optional[Tuple[int, int, int, int, int, int, int, int]] = None
        melhor_sub: Optional[SubRegraPrazo] = None
        melhor_pref = ""
        melhor_desc = ""
        for sub in config.subregras:
            matched = _casa_subregra(item_norm, den_norm, espf_norm, data_ab_iso, sub)
            if matched is None:
                continue
            pref_hit, desc_hit = matched
            score = (
                sub.prioridade,
                len(pref_hit),
                1 if (pref_hit and desc_hit and sub.modo_combinacao.upper() == "AND") else 0,
                1 if sub.sufixo else 0,
                1 if (sub.len_min is not None or sub.len_max is not None) else 0,
                1 if desc_hit else 0,
                1 if (sub.data_inicio or sub.data_fim) else 0,
                1 if (sub.excluir_prefixos or sub.excluir_termos_descricao) else 0,
            )
            if melhor_score is None or score > melhor_score:
                melhor_score = score
                melhor_sub = sub
                melhor_pref = pref_hit
                melhor_desc = desc_hit
        if melhor_sub is not None:
            suf_label = (
                f"*{melhor_sub.sufixo}"
                if (melhor_sub.sufixo and not melhor_pref.startswith("*"))
                else ""
            )
            if melhor_pref and melhor_desc and melhor_sub.modo_combinacao.upper() == "AND":
                regra_lbl = f"subregra:{melhor_pref}+desc:{melhor_desc}"
            elif melhor_pref:
                regra_lbl = f"subregra:{melhor_pref}{suf_label}"
            elif melhor_desc:
                regra_lbl = f"subregra:desc:{melhor_desc}"
            else:
                regra_lbl = f"subregra:periodo:{melhor_sub.data_inicio or ''}..{melhor_sub.data_fim or ''}"
            return ResultadoPrazo(
                local_producao=local_norm,
                codigo_item=item_norm,
                prazo_du=melhor_sub.prazo_du,
                status=melhor_sub.status,
                pendente=melhor_sub.status == "pendente",
                regra_aplicada=regra_lbl,
                observacao=melhor_sub.descricao,
                motivo_pendencia=melhor_sub.motivo_pendencia,
            )

    return ResultadoPrazo(
        local_producao=local_norm,
        codigo_item=item_norm,
        prazo_du=config.prazo_padrao_du,
        status=config.status,
        pendente=config.status == "pendente",
        regra_aplicada="padrao_fabrica",
        observacao=config.observacao,
        motivo_pendencia=config.motivo_pendencia,
    )


def obter_prazo_producao(
    local_producao: Any,
    codigo_item: Any = "",
    descricao_item: Any = "",
    especificacao_item: Any = "",
    data_abertura: Any = None,
) -> int:
    """Retorna apenas o prazo nominal em dias úteis para o local/item/descrição/data informados."""
    return consultar_prazo_producao(
        local_producao,
        codigo_item,
        descricao_item=descricao_item,
        especificacao_item=especificacao_item,
        data_abertura=data_abertura,
    ).prazo_du


@lru_cache(maxsize=4)
def _carregar_feriados_arquivo(caminho_str: str, mtime: float) -> Tuple[str, ...]:
    """Lê e ordena as datas YYYY-MM-DD de um arquivo de feriados."""
    _ = mtime
    arq = Path(caminho_str)
    if not arq.exists():
        return ()
    datas = set()
    for linha in arq.read_text(encoding="utf-8").splitlines():
        s = linha.strip()
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            datas.add(s)
    return tuple(sorted(datas))


def carregar_feriados(caminho_feriados: Optional[Path] = None) -> Tuple[str, ...]:
    """Carrega a lista de feriados/recessos YYYY-MM-DD de `backend/feriados.txt`."""
    arq = Path(caminho_feriados) if caminho_feriados is not None else (settings.BACKEND_DIR / "feriados.txt")
    if not arq.exists():
        return ()
    return _carregar_feriados_arquivo(str(arq.resolve()), arq.stat().st_mtime)


def _converter_data_iso(data_valor: Any) -> str:
    """Converte date/datetime/Timestamp/str ('DD/MM/YYYY' ou 'YYYY-MM-DD') em string ISO 'YYYY-MM-DD'."""
    if data_valor is None or (isinstance(data_valor, float) and np.isnan(data_valor)):
        raise ValueError("Data vazia ou inválida para cálculo de prazo.")
    if isinstance(data_valor, datetime):
        return data_valor.date().isoformat()
    if isinstance(data_valor, date):
        return data_valor.isoformat()
    if isinstance(data_valor, pd.Timestamp):
        if pd.isna(data_valor):
            raise ValueError("Timestamp NaT inválido para cálculo de prazo.")
        return data_valor.date().isoformat()

    texto = str(data_valor).strip().rstrip(".")
    if not texto or texto.lower() in ("nan", "nat", "none"):
        raise ValueError(f"Data inválida: {data_valor!r}")

    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})", texto)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"

    m_br = re.match(r"^(\d{2})/(\d{2})/(\d{4})", texto)
    if m_br:
        return f"{m_br.group(3)}-{m_br.group(2)}-{m_br.group(1)}"

    dt_parsed = pd.to_datetime(texto, errors="coerce", dayfirst="/" in texto)
    if pd.isna(dt_parsed):
        raise ValueError(f"Não foi possível interpretar a data: {data_valor!r}")
    return dt_parsed.date().isoformat()


def _resolver_feriados(feriados: Optional[Sequence[str]]) -> Tuple[str, ...]:
    if feriados is not None:
        return tuple(sorted({str(f).strip() for f in feriados if str(f).strip()}))
    return carregar_feriados()


def calcular_data_inicio_producao(
    data_entrega: Any,
    local_producao: Any,
    codigo_item: Any = "",
    feriados: Optional[Sequence[str]] = None,
    descricao_item: Any = "",
    especificacao_item: Any = "",
    data_abertura: Any = None,
) -> date:
    """Calcula a data de abertura/início subtraindo o prazo nominal da fábrica em dias úteis."""
    dt_iso = _converter_data_iso(data_entrega)
    prazo_du = obter_prazo_producao(
        local_producao,
        codigo_item,
        descricao_item=descricao_item,
        especificacao_item=especificacao_item,
        data_abertura=data_abertura,
    )
    feriados_efetivos = list(_resolver_feriados(feriados))
    dt_inicio_np = np.busday_offset(dt_iso, -prazo_du, roll="backward", holidays=feriados_efetivos)
    return date.fromisoformat(str(dt_inicio_np))


def calcular_data_entrega_producao(
    data_abertura: Any,
    local_producao: Any,
    codigo_item: Any = "",
    feriados: Optional[Sequence[str]] = None,
    descricao_item: Any = "",
    especificacao_item: Any = "",
) -> date:
    """Calcula a data prevista de entrega somando o prazo nominal da fábrica em dias úteis."""
    dt_iso = _converter_data_iso(data_abertura)
    prazo_du = obter_prazo_producao(
        local_producao,
        codigo_item,
        descricao_item=descricao_item,
        especificacao_item=especificacao_item,
        data_abertura=dt_iso,
    )
    feriados_efetivos = list(_resolver_feriados(feriados))
    dt_entrega_np = np.busday_offset(dt_iso, prazo_du, roll="forward", holidays=feriados_efetivos)
    return date.fromisoformat(str(dt_entrega_np))


def contar_dias_uteis(
    data_inicio: Any,
    data_fim: Any,
    feriados: Optional[Sequence[str]] = None,
) -> int:
    """Conta a quantidade de dias úteis entre `data_inicio` e `data_fim` descontando feriados."""
    dt_ini_iso = _converter_data_iso(data_inicio)
    dt_fim_iso = _converter_data_iso(data_fim)
    feriados_efetivos = list(_resolver_feriados(feriados))
    return int(np.busday_count(dt_ini_iso, dt_fim_iso, holidays=feriados_efetivos))


def listar_regras_prazos() -> Dict[str, Dict[str, Any]]:
    """Retorna todas as regras de prazos em estrutura serializável para API/UI."""
    return {fabrica: asdict(cfg) for fabrica, cfg in REGRAS_PRAZOS_FABRICA.items()}


def listar_pendencias() -> List[Dict[str, Any]]:
    """Retorna a lista estruturada de pendências remanescentes de definição de prazos."""
    return [dict(item) for item in PENDENCIAS_PRAZOS]


def _parse_data_csv_flex(serie: pd.Series) -> pd.Series:
    """Converte coluna textual de data do CSV (dd/mm/yy, dd/mm/yyyy ou yyyy-mm-dd) para datetime64."""
    s = serie.fillna("").astype(str).str.strip().str.split().str[0]
    dt = pd.to_datetime(s, format="%d/%m/%y", errors="coerce")
    falhos = dt.isna() & (s != "")
    if falhos.any():
        dt.loc[falhos] = pd.to_datetime(s[falhos], dayfirst=True, errors="coerce")
    return dt


def _calcular_metricas_subconjunto(sub: pd.DataFrame) -> Dict[str, Any]:
    """Calcula métricas de aderência nominal separando ordens dilatadas por manutenção."""
    if sub.empty:
        return {
            "validas": 0,
            "exatas": 0,
            "dilatadas_manutencao": 0,
            "abaixo_nominal": 0,
            "exatas_pct": 0.0,
            "dilatadas_pct": 0.0,
            "abaixo_nominal_pct": 0.0,
            "acuracia_exata_pct": 0.0,
            "acuracia_tol1_pct": 0.0,
            "respeita_piso_pct": 0.0,
            "aderencia_nominal_pct": 0.0,
            "acuracia_sem_dilatadas_pct": 0.0,
        }
    total = int(len(sub))
    exatas = int(sub["exato"].sum())
    dilatadas = int(sub["dilatada"].sum())
    abaixo = int(sub["abaixo_nominal"].sum())
    base_sem_dil = exatas + abaixo
    ac_ex = round(exatas / total * 100, 2)
    ad_nom = round((exatas + dilatadas) / total * 100, 2)
    ac_sem_dil = round(exatas / base_sem_dil * 100, 2) if base_sem_dil > 0 else 100.0
    return {
        "validas": total,
        "exatas": exatas,
        "dilatadas_manutencao": dilatadas,
        "abaixo_nominal": abaixo,
        "exatas_pct": ac_ex,
        "dilatadas_pct": round(dilatadas / total * 100, 2),
        "abaixo_nominal_pct": round(abaixo / total * 100, 2),
        "acuracia_exata_pct": ac_ex,
        "acuracia_tol1_pct": round(float(sub["tol1"].mean() * 100), 2),
        "respeita_piso_pct": ad_nom,
        "aderencia_nominal_pct": ad_nom,
        "acuracia_sem_dilatadas_pct": ac_sem_dil,
    }


def validar_contra_csv(caminho_csv: Any, data_recente: str = "2026-09-01") -> Dict[str, Any]:
    """Valida as regras nominais contra `relatorio ordens.csv`, isolando ordens dilatadas por manutenção."""
    arq = Path(caminho_csv)
    if not arq.exists():
        raise FileNotFoundError(f"Arquivo CSV não encontrado: {arq}")

    df = pd.read_csv(arq, sep=";", dtype=str, encoding="latin1", on_bad_lines="skip")
    total_linhas = int(len(df))
    for col in ("num_ordem", "cod_item", "dat_entrega", "dat_abert", "cod_local_prod"):
        if col not in df.columns:
            raise ValueError(f"Coluna obrigatória ausente no CSV: {col}")
        df[col] = df[col].fillna("").astype(str).str.strip()
    for col_opt in ("den_item", "des_espf_item"):
        if col_opt in df.columns:
            df[col_opt] = df[col_opt].fillna("").astype(str).str.strip()
        else:
            df[col_opt] = ""

    df["dt_ab"] = _parse_data_csv_flex(df["dat_abert"])
    df["dt_en"] = _parse_data_csv_flex(df["dat_entrega"])
    datas_invalidas = int((df["dt_ab"].isna() | df["dt_en"].isna()).sum())
    df = df[df["dt_ab"].notna() & df["dt_en"].notna()].copy()

    feriados = list(carregar_feriados())
    df["du_real"] = np.busday_count(
        df["dt_ab"].values.astype("datetime64[D]"),
        df["dt_en"].values.astype("datetime64[D]"),
        holidays=feriados,
    )
    df["local_norm"] = df["cod_local_prod"].map(normalizar_local_producao)
    df["item_norm"] = df["cod_item"].map(normalizar_codigo_item)
    df["den_norm"] = df["den_item"].map(normalizar_texto_item)
    df["espf_norm"] = df["des_espf_item"].map(normalizar_texto_item)
    df["dt_ab_iso"] = df["dt_ab"].dt.strftime("%Y-%m-%d").fillna("")

    mask_du_neg = df["du_real"] < 0
    mask_du_extremo = df["du_real"] > 60
    mask_local_num = df["local_norm"].str.match(r"^\d+$") | (df["local_norm"] == "")
    mask_anomalia = mask_du_neg | mask_du_extremo | mask_local_num

    anomalias = {
        "datas_invalidas": datas_invalidas,
        "du_negativo": int(mask_du_neg.sum()),
        "du_acima_60": int(mask_du_extremo.sum()),
        "local_numerico_ou_vazio": int(mask_local_num.sum()),
        "total_descartadas": datas_invalidas + int(mask_anomalia.sum()),
    }

    df_val = df[~mask_anomalia].copy()
    if df_val.empty:
        vazio = _calcular_metricas_subconjunto(df_val)
        return {
            "total_linhas": total_linhas,
            "ordens_pendentes": 0,
            "anomalias": anomalias,
            **vazio,
            "sem_pendencias": vazio,
            "recente": {"data_corte": data_recente, **vazio},
            "recente_sem_pendencias": {"data_corte": data_recente, **vazio},
            "por_local": [],
        }

    locais_desc = {
        loc
        for loc, cfg in REGRAS_PRAZOS_FABRICA.items()
        if any(
            s.termos_descricao or s.prefixos_descricao or s.excluir_termos_descricao
            for s in cfg.subregras
        )
    }
    locais_periodo = {
        loc
        for loc, cfg in REGRAS_PRAZOS_FABRICA.items()
        if any(s.data_inicio or s.data_fim for s in cfg.subregras)
    }
    df_val["_k_den"] = np.where(df_val["local_norm"].isin(locais_desc), df_val["den_norm"], "")
    df_val["_k_espf"] = np.where(df_val["local_norm"].isin(locais_desc), df_val["espf_norm"], "")
    df_val["_k_dt"] = np.where(df_val["local_norm"].isin(locais_periodo), df_val["dt_ab_iso"], "")

    chaves = df_val[["local_norm", "item_norm", "_k_den", "_k_espf", "_k_dt"]].drop_duplicates()
    cache_res: Dict[Tuple[str, str, str, str, str], Tuple[int, str, bool]] = {}
    for loc, it, den, espf, dt_iso in zip(
        chaves["local_norm"],
        chaves["item_norm"],
        chaves["_k_den"],
        chaves["_k_espf"],
        chaves["_k_dt"],
    ):
        r = consultar_prazo_producao(
            loc,
            it,
            descricao_item=den,
            especificacao_item=espf,
            data_abertura=dt_iso or None,
        )
        cache_res[(loc, it, den, espf, dt_iso)] = (r.prazo_du, r.status, r.pendente)

    pred_tuplas = [
        cache_res[(l, i, d, e, dt_i)]
        for l, i, d, e, dt_i in zip(
            df_val["local_norm"],
            df_val["item_norm"],
            df_val["_k_den"],
            df_val["_k_espf"],
            df_val["_k_dt"],
        )
    ]
    df_val["du_pred"] = [t[0] for t in pred_tuplas]
    df_val["status_regra"] = [t[1] for t in pred_tuplas]
    df_val["pendente"] = [t[2] for t in pred_tuplas]
    df_val["exato"] = df_val["du_real"] == df_val["du_pred"]
    df_val["dilatada"] = df_val["du_real"] > df_val["du_pred"]
    df_val["abaixo_nominal"] = df_val["du_real"] < df_val["du_pred"]
    df_val["tol1"] = (df_val["du_real"] - df_val["du_pred"]).abs() <= 1

    sem_pend = df_val[~df_val["pendente"]]
    rec = df_val[df_val["dt_ab"] >= pd.Timestamp(data_recente)]
    rec_sem_pend = rec[~rec["pendente"]]

    por_local: List[Dict[str, Any]] = []
    for loc, grp in sorted(df_val.groupby("local_norm"), key=lambda x: -len(x[1])):
        cfg = REGRAS_PRAZOS_FABRICA.get(loc)
        m_loc = _calcular_metricas_subconjunto(grp)
        por_local.append({
            "local_producao": loc,
            "status_fabrica": cfg.status if cfg else "fallback",
            "prazo_padrao_du": cfg.prazo_padrao_du if cfg else PRAZO_FALLBACK_DU,
            "ordens": m_loc["validas"],
            "ordens_pendentes": int(grp["pendente"].sum()),
            "exatas": m_loc["exatas"],
            "dilatadas_manutencao": m_loc["dilatadas_manutencao"],
            "abaixo_nominal": m_loc["abaixo_nominal"],
            "acuracia_exata_pct": m_loc["acuracia_exata_pct"],
            "aderencia_nominal_pct": m_loc["aderencia_nominal_pct"],
            "acuracia_sem_dilatadas_pct": m_loc["acuracia_sem_dilatadas_pct"],
        })

    globais = _calcular_metricas_subconjunto(df_val)
    return {
        "total_linhas": total_linhas,
        "ordens_pendentes": int(df_val["pendente"].sum()),
        "anomalias": anomalias,
        **globais,
        "sem_pendencias": _calcular_metricas_subconjunto(sem_pend),
        "recente": {"data_corte": data_recente, **_calcular_metricas_subconjunto(rec)},
        "recente_sem_pendencias": {"data_corte": data_recente, **_calcular_metricas_subconjunto(rec_sem_pend)},
        "por_local": por_local,
    }
