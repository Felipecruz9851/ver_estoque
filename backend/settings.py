"""Configuração autônoma do módulo ver_estoque (sem dependência de `app`)."""

import json
import os
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent


def _carregar_dotenv(env_paths: Optional[Iterable[Path]] = None) -> None:
    """
    Carrega variáveis de ambiente a partir de arquivos `.env` locais (sem dependências externas),
    preservando variáveis já definidas no ambiente do sistema operacional (`os.environ.setdefault`).
    """
    caminhos = (
        list(env_paths)
        if env_paths is not None
        else [PROJECT_ROOT / ".env", BACKEND_DIR / ".env"]
    )
    for caminho in caminhos:
        try:
            if not caminho.is_file():
                continue
            for linha_raw in caminho.read_text(encoding="utf-8").splitlines():
                linha = linha_raw.strip()
                if not linha or linha.startswith("#"):
                    continue
                if linha.startswith("export "):
                    linha = linha[7:].strip()
                if "=" not in linha:
                    continue
                chave, valor = linha.split("=", 1)
                chave = chave.strip()
                valor = valor.strip()
                if not chave:
                    continue
                if len(valor) >= 2 and (
                    (valor[0] == '"' and valor[-1] == '"')
                    or (valor[0] == "'" and valor[-1] == "'")
                ):
                    valor = valor[1:-1]
                os.environ.setdefault(chave, valor)
        except Exception as exc:
            print(f"[settings] Aviso ao ler '{caminho}': {exc}")


_carregar_dotenv()

DATA_DIR = Path(os.environ.get("VER_ESTOQUE_DATA_DIR", BACKEND_DIR / "data"))
# Pasta onde os snapshots são armazenados e consumidos.
SNAPSHOTS_DIR = Path(os.environ.get("VER_ESTOQUE_SNAPSHOTS_DIR", DATA_DIR / "snapshots"))
SNAPSHOT_PADRAO_NOME = os.environ.get("VER_ESTOQUE_SNAPSHOT_NOME", "snapshot_Geral")

INTRANET_BASE_URL = os.environ.get("VER_ESTOQUE_INTRANET_URL", "http://192.168.0.6").rstrip("/")
TEMPOS_EXTRACAO_FILE = DATA_DIR / "tempos_extracao.json"
EXTRACAO_MAX_WORKERS = int(os.environ.get("VER_ESTOQUE_EXTRACAO_WORKERS", "12"))

AUTO_REFRESH_ENABLED = os.environ.get(
    "VER_ESTOQUE_AUTO_REFRESH", "true"
).lower() in ("1", "true", "yes")
AUTO_REFRESH_INTERVAL_SECONDS = int(
    os.environ.get("VER_ESTOQUE_AUTO_REFRESH_INTERVAL", str(60 * 30))
)
AUTO_REFRESH_STARTUP_DELAY_SECONDS = float(
    os.environ.get("VER_ESTOQUE_AUTO_REFRESH_STARTUP_DELAY", "5")
)
AUTO_REFRESH_RUN_ON_STARTUP = os.environ.get(
    "VER_ESTOQUE_AUTO_REFRESH_ON_STARTUP", "false"
).lower() in ("1", "true", "yes")

EXPORTS_DIR = DATA_DIR / "exports"
OC_CACHE_FILE = DATA_DIR / "oc_abertas_cache.pkl"
OC_CACHE_TTL_SECONDS = int(os.environ.get("VER_ESTOQUE_OC_CACHE_TTL", str(60 * 30)))  # 30 min
TECIDOS_CUSTOMIZADOS_CACHE_FILE = DATA_DIR / "tecidos_customizados_cache.pkl"
DIVISAO_FABRICAS_FILE = DATA_DIR / "DIVISAO_FABRICAS.json"
COMPORTAMENTO_FABRICAS_FILE = DATA_DIR / "COMPORTAMENTO_FABRICAS.json"
TECIDOS_CUSTOMIZADOS_URL = os.environ.get(
    "VER_ESTOQUE_TECIDOS_CUSTOMIZADOS_URL", f"{INTRANET_BASE_URL}/pcp/tecidos_customizados3.php"
)

FAMILIAS_EXTRACAO: Tuple[str, ...] = (
    "MMC", "LBO", "REV", "MIN", "FEC", "ACE", "FER", "LAM", "FND", "EPM",
    "EMB", "DBR", "AVI", "PRF", "COL", "FNC", "VPE", "CST", "MAN", "ABR",
    "ARM", "CRD", "CSD", "VSN", "FOR", "VRG", "LNH", "FIB", "NEC", "ETI",
    "PUX", "PEZ", "RDZ", "GIR", "GAS", "MIC", "IDA", "CHI",
)

LOCAIS_EXTRACAO: frozenset = frozenset({
    "COLCHOES", "BOX", "ESTOF UL", "CC ACABA01", "ARMARIO UL", "UL ACABA01",
    "COZINHA", "PES ACABA", "VIDRACARIA", "PORTAS", "LAMINAD UL", "TAMPOS UL",
    "UL FABRI01", "CORTE", "CADEIRAS", "CC FABRI01", "CORTE LE", "PEZINHO",
    "CC FABRI03", "PLANEJADOS", "LE FABRI02", "LE FABRI03", "LE FABRI06",
    "FIBRA", "ALMOFADAS", "CAPAS LE", "METALURGIA", "ALUMINIO", "INOX",
    "PLASMA", "ATELIE", "ATELIE2", "UL-ALMOX05", "REVENDA", "AT INSUMO",
    "AT SOFA", "AT MOVEIS", "AT KIT", "AT VIDRO", "KIT", "TAPA FURO",
    "ACESSORIOS", "COLMEIAS", "C PILOTO", "MOSTRUARIO", "LAMINACAO1",
    "EMBALAGEM", "OSSOPAINEL", "TAPETES", "LE FABRI01", "PLAN_ESP", "CORTE AT",
})


def obter_locais_extracao() -> List[str]:
    """Retorna a união ordenada de `LOCAIS_EXTRACAO` com os locais definidos em `DIVISAO_FABRICAS.json`."""
    locais = set(LOCAIS_EXTRACAO)
    if DIVISAO_FABRICAS_FILE.exists():
        try:
            with open(DIVISAO_FABRICAS_FILE, "r", encoding="utf-8") as f:
                conteudo = json.load(f)
            for item in conteudo.get("dados", []) if isinstance(conteudo, dict) else []:
                if isinstance(item, dict):
                    loc = str(item.get("Local") or "").strip()
                    if loc:
                        locais.add(loc)
        except Exception as exc:
            print(f"[settings] Aviso ao ler locais de {DIVISAO_FABRICAS_FILE.name}: {exc}")
    return sorted(locais)

INTRANET_DEFAULT_USER = os.environ.get("VER_ESTOQUE_INTRANET_USER", "").strip()
INTRANET_DEFAULT_PASS = os.environ.get("VER_ESTOQUE_INTRANET_PASS", "")

FRONTEND_DIST = Path(
    os.environ.get(
        "FRONTEND_DIST", PROJECT_ROOT / "frontend" / "dist"
    )
)

HOST = os.environ.get("VER_ESTOQUE_HOST", "0.0.0.0")
PORT = int(os.environ.get("VER_ESTOQUE_PORT", "8687"))

# Configurações de Sessão e Isolamento por Cookies
SESSION_COOKIE_NAME = os.environ.get("VER_ESTOQUE_SESSION_COOKIE", "ver_estoque_session")
SESSION_COOKIE_MAX_AGE = int(os.environ.get("VER_ESTOQUE_SESSION_MAX_AGE", str(86400 * 30)))  # 30 dias
SESSION_TTL_SECONDS = int(os.environ.get("VER_ESTOQUE_SESSION_TTL", str(86400 * 2)))  # 48h inatividade

# Números de pedido internos/fictícios no ERP tratados como sem pedido (lote/estoque)
PEDIDOS_DESCONSIDERADOS_INT = frozenset({0, 100, 1000})
PEDIDOS_DESCONSIDERADOS_STR = frozenset({"0", "100", "1000"})

# Locais de estoque desconsiderados do saldo disponível
LOCAIS_ESTOQUE_DESCONSIDERADOS = frozenset({"TERCEIROS"})

# Escopo padrão da rotina de Manutenção de Ordens (Fábricas de Componentes)
MARGEM_EXPEDICAO_DIAS = 1
FABRICAS_COMPONENTES_PADRAO = frozenset(
    {"UNILIDER COMPONENTES", "ESTOFADOS COMPONENTES", "SALA DE JANTAR"}
)

SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

# =====================================================================
# Regras de Prazo de Expedição por Representante
# =====================================================================
PRAZOS_EXPEDICAO = [
    # valores únicos
    {"tipo": "valores", "itens": [7, 9, 95, 762, 724], "prazo": 3},
    {"tipo": "valores", "itens": [201, 202, 203, 241, 261], "prazo": 3},
    {"tipo": "valores", "itens": [700], "prazo": 3},
    {"tipo": "valores", "itens": [601, 602, 603], "prazo": 10},
    # intervalos
    {"tipo": "intervalo", "de": 50, "ate": 90, "prazo": 3},
    {"tipo": "intervalo", "de": 1000, "ate": 1999, "prazo": 3},
    {"tipo": "intervalo", "de": 2000, "ate": 2999, "prazo": 3},
    {"tipo": "intervalo", "de": 3000, "ate": 3999, "prazo": 8},
    {"tipo": "intervalo", "de": 4000, "ate": 5999, "prazo": 8},
    {"tipo": "intervalo", "de": 6000, "ate": 6999, "prazo": 8},
    {"tipo": "intervalo", "de": 7000, "ate": 7999, "prazo": 8},
    {"tipo": "intervalo", "de": 9000, "ate": 9999, "prazo": 8},
    {"tipo": "intervalo", "de": 300, "ate": 499, "prazo": 10},
    {"tipo": "intervalo", "de": 8000, "ate": 8999, "prazo": 10},
]


def prazo_por_representante(rep) -> int:
    """
    Calcula o prazo de expedição (em dias) com base no código do Representante.
    Retorna 0 quando o representante é ausente, NaN ou 0.
    """
    if rep is None:
        return 0
    try:
        if isinstance(rep, float) and (rep != rep):  # NaN check
            return 0
        s = str(rep).strip().rstrip(".")
        if not s or s.lower() in ("nan", "none", "nat", ""):
            return 0
        rep_int = int(float(s))
    except (ValueError, TypeError):
        return 0

    if rep_int <= 0:
        return 0

    # Valores específicos primeiro
    for regra in PRAZOS_EXPEDICAO:
        if regra["tipo"] == "valores" and rep_int in regra["itens"]:
            return int(regra["prazo"])

    # Depois intervalos
    for regra in PRAZOS_EXPEDICAO:
        if regra["tipo"] == "intervalo" and regra["de"] <= rep_int <= regra["ate"]:
            return int(regra["prazo"])

    return 10  # fallback consistente


NOMES_PRAZO_EXPEDICAO = {
    3: "MG e franquia",
    8: "Fora de MG",
    10: "R. Multimarcas e Nordeste",
    0: "Sem Rep.",
}


def nome_prazo_expedicao(prazo: int) -> str:
    """
    Traduz o código numérico de prazo de expedição para a nomenclatura comercial:
      3  -> 'MG e franquia'
      8  -> 'Fora de MG'
      10 -> 'R. Multimarcas e Nordeste'
      0  -> 'Sem Rep.'
    """
    try:
        p = int(prazo)
    except (ValueError, TypeError):
        p = 0
    return NOMES_PRAZO_EXPEDICAO.get(p, f"{p} dias")
