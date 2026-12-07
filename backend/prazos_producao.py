"""Cálculo, consulta e validação de prazos nominais de produção por local e código do item.

Regras calibradas integralmente contra 176.791 ordens de `relatorio ordens.csv`
(175.865 registros válidos em 0..60 d.u., ano de 2026) utilizando modelagem de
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

import numpy as np
import pandas as pd

if __package__:
    from . import settings
else:
    import settings

PRAZO_FALLBACK_DU: int = 7


@dataclass(frozen=True)
class SubRegraPrazo:
    """Sub-regra específica por prefixo/sufixo/comprimento de código do item."""

    prefixos: Tuple[str, ...]
    prazo_du: int
    descricao: str
    sufixo: Optional[str] = None
    len_min: Optional[int] = None
    len_max: Optional[int] = None
    excluir_prefixos: Tuple[str, ...] = ()
    status: str = "definida"  # "definida" | "pendente"
    motivo_pendencia: str = ""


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
        observacao="Envelope inferior nominal 0 d.u. (min=p05=p10=0; 57,4% exato, restante dilatado).",
    ),
    "AT SOFA": ConfigFabricaPrazo(
        fabrica="AT SOFA",
        status="definida",
        prazo_padrao_du=1,
        observacao="Prazo nominal 1 d.u. (87,2% exato).",
    ),
    "AT VIDRO": ConfigFabricaPrazo(
        fabrica="AT VIDRO",
        status="definida",
        prazo_padrao_du=3,
        observacao="Prazo nominal 3 d.u. (regime vigente desde Jun/2026; Set-Dez 92,3% exato, <3d=0,0%).",
    ),
    "CORTE": ConfigFabricaPrazo(
        fabrica="CORTE",
        status="definida",
        prazo_padrao_du=3,
        observacao="Prazo nominal 3 d.u. (<3d=0,0%; 73,7% exato, restante dilatado por manutenção/carga).",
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
        observacao="Envelope inferior nominal 4 d.u. (<4d=0,0%; Set-Dez 57,5%, Nov 98%).",
    ),
    "CADEIRAS": ConfigFabricaPrazo(
        fabrica="CADEIRAS",
        status="definida",
        prazo_padrao_du=4,
        observacao="Envelope inferior nominal 4 d.u. (<4d=2,6%; picos em 15/20 d.u. correspondem a dilatações).",
    ),
    "ALMOFADAS": ConfigFabricaPrazo(
        fabrica="ALMOFADAS",
        status="definida",
        prazo_padrao_du=5,
        observacao="Prazo nominal 5 d.u. (92,9% exato; <5d=0,0%).",
    ),
    "COLMEIAS": ConfigFabricaPrazo(
        fabrica="COLMEIAS",
        status="definida",
        prazo_padrao_du=5,
        observacao="Prazo nominal 5 d.u. (92,3% exato).",
    ),
    "CORTE LE": ConfigFabricaPrazo(
        fabrica="CORTE LE",
        status="definida",
        prazo_padrao_du=5,
        observacao="Prazo nominal 5 d.u. (88,9% exato; <5d=0,1%).",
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
        observacao="Prazo nominal 5 d.u. (regime vigente desde Jun/2026; Set-Dez 92,5% exato).",
    ),
    "METALURGIA": ConfigFabricaPrazo(
        fabrica="METALURGIA",
        status="definida",
        prazo_padrao_du=5,
        observacao="Envelope inferior nominal 5 d.u. (<5d=0,0%; Nov 56%, cauda por manutenção/lote).",
    ),
    "ALUMINIO": ConfigFabricaPrazo(
        fabrica="ALUMINIO",
        status="definida",
        prazo_padrao_du=5,
        observacao="Envelope inferior nominal 5 d.u. (<5d=0,0%; Set-Dez 48,5%).",
    ),
    "INOX": ConfigFabricaPrazo(
        fabrica="INOX",
        status="definida",
        prazo_padrao_du=5,
        observacao="Envelope inferior nominal 5 d.u. (<5d=0,0%; Set-Dez 53,8%).",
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
        observacao="Prazo nominal 7 d.u. (94,4% exato; Set-Dez 99,2%).",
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
        observacao="Prazo nominal 7 d.u. (87,3% exato; <7d=0,0%).",
    ),
    "PORTAS": ConfigFabricaPrazo(
        fabrica="PORTAS",
        status="definida",
        prazo_padrao_du=7,
        observacao="Prazo nominal 7 d.u. (85,9% exato; Set-Dez <7d=0,0%).",
    ),
    "OSSOPAINEL": ConfigFabricaPrazo(
        fabrica="OSSOPAINEL",
        status="definida",
        prazo_padrao_du=7,
        observacao="Prazo nominal 7 d.u. (78,6% ano; Set-Dez 100,0%).",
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
        observacao="Envelope inferior nominal 7 d.u. (<7d=0,4%; Nov 76%).",
    ),
    "ATELIE2": ConfigFabricaPrazo(
        fabrica="ATELIE2",
        status="definida",
        prazo_padrao_du=7,
        observacao="Envelope inferior nominal 7 d.u. (p05=p10=7; demais são dilatações).",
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
        observacao="Envelope inferior nominal 9 d.u. (<9d=0,1%; Set-Dez 46,7%, Nov 52%).",
    ),
    "FIBRA": ConfigFabricaPrazo(
        fabrica="FIBRA",
        status="definida",
        prazo_padrao_du=9,
        observacao="Envelope inferior nominal 9 d.u. (<9d=0,6%, p05=9; restante dilatado).",
    ),
    "LE FABRI03": ConfigFabricaPrazo(
        fabrica="LE FABRI03",
        status="definida",
        prazo_padrao_du=9,
        observacao="Envelope inferior nominal 9 d.u. (<9d=0,0%, min=9).",
    ),
    "PLAN_ESP": ConfigFabricaPrazo(
        fabrica="PLAN_ESP",
        status="definida",
        prazo_padrao_du=14,
        observacao="Envelope inferior nominal 14 d.u. (p05=p10=14; apenas 1/28 abaixo).",
    ),
    "PLANEJADOS": ConfigFabricaPrazo(
        fabrica="PLANEJADOS",
        status="definida",
        prazo_padrao_du=15,
        observacao="Envelope inferior nominal 15 d.u. (<15d=1,3%; Nov 83%).",
    ),
    # ------------------------------------------------------------------
    # 2. Regras Nominais com Sub-regras por Código do Item (5 locais)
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
                descricao="Subconjuntos 2ESF... (73,2% em 11 d.u.; 97,6% em 10-11 d.u.).",
            ),
            SubRegraPrazo(
                prefixos=("2ESP", "2CAS"),
                prazo_du=6,
                descricao="Subconjuntos/lotes 2ESP.../2CAS... (91,2% em 6 d.u.).",
            ),
        ),
    ),
    "CAPAS LE": ConfigFabricaPrazo(
        fabrica="CAPAS LE",
        status="definida",
        prazo_padrao_du=6,
        observacao="4 d.u. para 2TAPCO... e 9CAPAC...; 6 d.u. para demais capas 9....",
        subregras=(
            SubRegraPrazo(
                prefixos=("2TAPCO", "9CAPAC"),
                prazo_du=4,
                descricao="Tampões/capas de 4 d.u. (2TAPCO 90,3%; 9CAPAC 85,7%).",
            ),
            SubRegraPrazo(
                prefixos=("9",),
                prazo_du=6,
                descricao="Capas padrão 9... (6 d.u.; ~5% pontuais em 4 d.u. registrados em PEND-05).",
            ),
        ),
    ),
    "PEZINHO": ConfigFabricaPrazo(
        fabrica="PEZINHO",
        status="definida",
        prazo_padrao_du=5,
        observacao="2 d.u. para 2LT...; 15 d.u. para linhas 2PEZIM/2PEAPO/2PEZMN/2STRA/2TRBAN/2RP1; 5 d.u. nominal geral.",
        subregras=(
            SubRegraPrazo(
                prefixos=("2LT",),
                prazo_du=2,
                descricao="Peças prefixo 2LT... (92,5% exato — 395/427).",
            ),
            SubRegraPrazo(
                prefixos=("2PEZIM", "2PEAPO", "2PEZMN", "2STRA", "2TRBAN", "2RP1"),
                prazo_du=15,
                descricao="Linhas de pés/bases com prazo nominal 15 d.u. (~90% exato).",
            ),
        ),
    ),
    "KIT": ConfigFabricaPrazo(
        fabrica="KIT",
        status="definida",
        prazo_padrao_du=3,
        observacao="3 d.u. nominal geral (inclusive 2KIT >=13 e 1KIT, onde 8d é dilatação); 8 d.u. para 5KIT >=13 chars (exceto 5KITIN0).",
        subregras=(
            SubRegraPrazo(
                prefixos=("2KIT", "5KIT"),
                prazo_du=3,
                descricao="Kits de linha/soltos com até 12 caracteres (93% exato).",
                len_max=12,
            ),
            SubRegraPrazo(
                prefixos=("5KIT",),
                prazo_du=8,
                descricao="Kits planejados sob medida 5KIT >=13 caracteres (exceto 5KITIN0; <8d=4,0%).",
                len_min=13,
                excluir_prefixos=("5KITIN0",),
            ),
            SubRegraPrazo(
                prefixos=("5KITIN0",),
                prazo_du=3,
                descricao="Subgrupo 5KITIN0 >=13 caracteres (mistura 3 d.u. e 8 d.u. no envelope inferior).",
                len_min=13,
                status="pendente",
                motivo_pendencia="5KITIN0 (631 ordens) mistura 3 d.u. (36%) e 8 d.u. (47%) no envelope inferior sem separador no código.",
            ),
        ),
    ),
    "AT MOVEIS": ConfigFabricaPrazo(
        fabrica="AT MOVEIS",
        status="definida",
        prazo_padrao_du=7,
        observacao="0 d.u. para 1CORTE000AMAD; 4 d.u. para 1CORTE000ACAB; 7 d.u. nominal para 1INSMOV e 1PROIN.",
        subregras=(
            SubRegraPrazo(
                prefixos=("1CORTE000AMAD",),
                prazo_du=0,
                descricao="Corte rápido de madeira/amadeirado (82% em 0 d.u.; 99% em 0-1 d.u.).",
            ),
            SubRegraPrazo(
                prefixos=("1CORTE000ACAB",),
                prazo_du=4,
                descricao="Corte com acabamento (87,1% exato).",
            ),
            SubRegraPrazo(
                prefixos=("1INSMOV",),
                prazo_du=7,
                descricao="Insumos de assistência móveis (85,3% exato).",
            ),
            SubRegraPrazo(
                prefixos=("1PROIN",),
                prazo_du=7,
                descricao="Peças produzidas 1PROIN... (piso nominal 7 d.u., <7d=0,7%; 10 d.u. é dilatação/SLA).",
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
        observacao="59 prefixos puros já definidos (35 em 11 d.u. e 24 em 4 d.u.); resíduo usa piso seguro 4 d.u.",
        motivo_pendencia="Prefixos residuais (~7,5k ordens, ex.: 8MEP, 8ESC, 8MCC, 8APL) misturam itens nominais de 4 d.u. e 11 d.u.; aplicado piso nominal seguro de 4 d.u.",
        subregras=(
            SubRegraPrazo(
                prefixos=(
                    "8CAD", "8CAA", "8MET", "8CAC", "8RAT", "8BND", "8CAF",
                    "8MEQ", "8BNT", "8BUC", "8POA", "8CAM", "8MEO", "8BCT",
                    "8BCR", "8BNR", "8BCP", "8POF", "8CAB", "8BUA", "8MCO",
                    "8POK", "8BNF", "8ESM", "8CAV", "8APA", "8BAE", "8BCA",
                    "8CAU", "8CPA", "8ECR", "8CMC", "8CBM", "8BAP", "8CAT",
                ),
                prazo_du=11,
                descricao="35 prefixos puros com envelope inferior nominal de 11 d.u. (<10d <= 5%).",
                status="definida",
            ),
            SubRegraPrazo(
                prefixos=(
                    "8CMF", "8MEA", "8BAJ", "8MDP", "8ECC", "8MED", "8TPR",
                    "8EST", "8CBS", "8BUL", "8MEG", "8ESF", "8ESE", "8BCO",
                    "8CBG", "8BAC", "8BJE", "8PEF", "8MEL", "8BAV", "8MEN",
                    "8POR", "8BCC", "8CBR",
                ),
                prazo_du=4,
                descricao="24 prefixos puros com envelope inferior nominal de 4 d.u.",
                status="definida",
            ),
        ),
    ),
    "CC FABRI01": ConfigFabricaPrazo(
        fabrica="CC FABRI01",
        status="pendente",
        prazo_padrao_du=3,
        observacao="Prefixos 4... e 21 prefixos 2... já definidos (3 ou 4 d.u.); resíduo 2... usa piso seguro 3 d.u.",
        motivo_pendencia="Prefixos residuais 2... (~4,9k ordens, ex.: 2MEP, 2MEV, 2MEM) alternam piso entre 3 e 4 d.u.; aplicado piso nominal seguro de 3 d.u. (<3d=0,11%).",
        subregras=(
            SubRegraPrazo(
                prefixos=("4", "2BJE", "2ESF", "2ESL", "2PEF", "2CBR", "2CDB"),
                prazo_du=3,
                descricao="Itens 4... e prefixos 2... puros de 3 d.u.",
                status="definida",
            ),
            SubRegraPrazo(
                prefixos=(
                    "2MET", "2BUC", "2MEQ", "2PEP", "2BAS", "2APS", "2MEO",
                    "2MCO", "2BAE", "2BCT", "2COL", "2APM", "2CML", "2PRR",
                    "2BUA",
                ),
                prazo_du=4,
                descricao="15 prefixos puros de 4 d.u. (<4d <= 2%).",
                status="definida",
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
        observacao="Valor provisório 20 d.u. (moda histórica); depende de lead time do fornecedor.",
        motivo_pendencia="458 ordens de 3 a 40+ d.u. variando conforme lead time de cada fornecedor externo; integrar via apoio_compras/ERP.",
    ),
}

# Lista enxuta de pendências remanescentes após eliminação de exceções dilatadas
PENDENCIAS_PRAZOS: Tuple[Dict[str, Any], ...] = (
    {
        "id": "PEND-01",
        "prioridade": "CRITICA",
        "local_producao": "CC FABRI03",
        "volume_ordens": 7485,
        "prazo_provisorio_du": 4,
        "tipo": "subgrupo_residual",
        "descricao": "59 prefixos puros já foram definidos (35 em 11 d.u., 24 em 4 d.u.), mas prefixos residuais (~7.485 ordens, ex.: 8MEP, 8ESC, 8MCC, 8APL) misturam itens de 4 e 11 d.u.",
        "acao_necessaria": "Confirmar com o PCP a regra que separa 4 d.u. de 11 d.u. dentro dos prefixos residuais (ou mapear item a item via engenharia).",
    },
    {
        "id": "PEND-02",
        "prioridade": "MEDIA",
        "local_producao": "CC FABRI01",
        "volume_ordens": 4919,
        "prazo_provisorio_du": 3,
        "tipo": "subgrupo_residual",
        "descricao": "Prefixos 4... e 21 prefixos 2... já foram separados entre 3 e 4 d.u., mas ~4.919 ordens residuais (ex.: 2MEP, 2MEV, 2MEM) alternam piso de 3 vs 4 d.u. (1 d.u. de diferença).",
        "acao_necessaria": "Confirmar com o PCP se o padrão nominal da CC FABRI01 para esses itens é 3 ou 4 d.u.",
    },
    {
        "id": "PEND-03",
        "prioridade": "ALTA",
        "local_producao": "REVENDA",
        "volume_ordens": 458,
        "prazo_provisorio_du": 20,
        "tipo": "dependencia_externa",
        "descricao": "Ordens variam de 3 a 40+ d.u. conforme o lead time de cada fornecedor externo.",
        "acao_necessaria": "Integrar lead time por item/fornecedor a partir de apoio_compras ou cadastro do ERP.",
    },
    {
        "id": "PEND-04",
        "prioridade": "ALTA",
        "local_producao": "KIT",
        "volume_ordens": 631,
        "prazo_provisorio_du": 3,
        "tipo": "subregra_parcial",
        "descricao": "Apenas o subgrupo 5KITIN0 (>=13 chars) mistura 3 d.u. (36%) e 8 d.u. (47%) no envelope inferior sem distinção no código.",
        "acao_necessaria": "Obter atributo que diferencia kit linha (3 d.u.) de kit planejado (8 d.u.) nos códigos 5KITIN0.",
    },
    {
        "id": "PEND-05",
        "prioridade": "BAIXA",
        "local_producao": "CAPAS LE / AT MOVEIS",
        "volume_ordens": 1809,
        "prazo_provisorio_du": 6,
        "tipo": "validacao_excecoes",
        "descricao": "Em CAPAS LE, ~520 ordens 9... saem em 4 d.u. (abaixo do piso nominal 6 d.u.); em AT MOVEIS, 1PROIN (1.289 ordens) tem pico em 7 d.u. (532) e pico secundário em 10 d.u. (496).",
        "acao_necessaria": "Validar se as 9... de 4 d.u. em CAPAS LE e os 10 d.u. em 1PROIN são regras específicas de urgência/SLA.",
    },
    {
        "id": "PEND-06",
        "prioridade": "DADOS",
        "local_producao": "MOSTRUARIO / PRODUTO / LOCAIS_NUMERICOS",
        "volume_ordens": 934,
        "prazo_provisorio_du": 7,
        "tipo": "anomalia_dados",
        "descricao": "No CSV completo há 29 ordens com du < 0 (dat_entrega em 1969), 894 com du > 60 (inclui 21 em 2030/2060), 3 linhas com cod_local_prod numérico ('0', '181853', '202489') e 8 em MOSTRUARIO/PRODUTO.",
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


def _casa_subregra(item_norm: str, sub: SubRegraPrazo) -> Optional[str]:
    """Retorna o prefixo casado se `item_norm` satisfizer todos os critérios da sub-regra."""
    if sub.sufixo and not item_norm.endswith(sub.sufixo):
        return None
    tam = len(item_norm)
    if sub.len_min is not None and tam < sub.len_min:
        return None
    if sub.len_max is not None and tam > sub.len_max:
        return None
    if sub.excluir_prefixos and any(item_norm.startswith(exc) for exc in sub.excluir_prefixos):
        return None
    for pref in sub.prefixos:
        if item_norm.startswith(pref):
            return pref
    return None


def consultar_prazo_producao(local_producao: Any, codigo_item: Any = "") -> ResultadoPrazo:
    """Retorna o prazo nominal detalhado (em dias úteis) para um local de produção e código de item."""
    local_norm = normalizar_local_producao(local_producao)
    item_norm = normalizar_codigo_item(codigo_item)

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

    if item_norm and config.subregras:
        melhor_score: Optional[Tuple[int, int, int, int]] = None
        melhor_sub: Optional[SubRegraPrazo] = None
        melhor_prefixo = ""
        for sub in config.subregras:
            pref = _casa_subregra(item_norm, sub)
            if pref is None:
                continue
            score = (
                len(pref),
                1 if sub.sufixo else 0,
                1 if (sub.len_min is not None or sub.len_max is not None) else 0,
                1 if sub.excluir_prefixos else 0,
            )
            if melhor_score is None or score > melhor_score:
                melhor_score = score
                melhor_sub = sub
                melhor_prefixo = pref
        if melhor_sub is not None:
            suf_label = f"*{melhor_sub.sufixo}" if melhor_sub.sufixo else ""
            return ResultadoPrazo(
                local_producao=local_norm,
                codigo_item=item_norm,
                prazo_du=melhor_sub.prazo_du,
                status=melhor_sub.status,
                pendente=melhor_sub.status == "pendente",
                regra_aplicada=f"subregra:{melhor_prefixo}{suf_label}",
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


def obter_prazo_producao(local_producao: Any, codigo_item: Any = "") -> int:
    """Retorna apenas o prazo nominal em dias úteis para (local_producao, codigo_item)."""
    return consultar_prazo_producao(local_producao, codigo_item).prazo_du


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
) -> date:
    """Calcula a data de abertura/início subtraindo o prazo nominal da fábrica em dias úteis."""
    dt_iso = _converter_data_iso(data_entrega)
    prazo_du = obter_prazo_producao(local_producao, codigo_item)
    feriados_efetivos = list(_resolver_feriados(feriados))
    dt_inicio_np = np.busday_offset(dt_iso, -prazo_du, roll="backward", holidays=feriados_efetivos)
    return date.fromisoformat(str(dt_inicio_np))


def calcular_data_entrega_producao(
    data_abertura: Any,
    local_producao: Any,
    codigo_item: Any = "",
    feriados: Optional[Sequence[str]] = None,
) -> date:
    """Calcula a data prevista de entrega somando o prazo nominal da fábrica em dias úteis."""
    dt_iso = _converter_data_iso(data_abertura)
    prazo_du = obter_prazo_producao(local_producao, codigo_item)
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

    pares = df_val[["local_norm", "item_norm"]].drop_duplicates()
    cache_res: Dict[Tuple[str, str], Tuple[int, str, bool]] = {}
    for loc, it in zip(pares["local_norm"], pares["item_norm"]):
        r = consultar_prazo_producao(loc, it)
        cache_res[(loc, it)] = (r.prazo_du, r.status, r.pendente)

    pred_tuplas = [cache_res[(l, i)] for l, i in zip(df_val["local_norm"], df_val["item_norm"])]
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
