---
modulo: "settings.py"
tipo: "backend"
linguagem: "python"
data_atualizacao: 2026-12-18
tags: [codigo, backend, python, configuracao, settings, env]
---

# Módulo: settings.py

**Responsabilidade:** Módulo centralizador de parâmetros de ambiente (com carregamento automático de `.env` local sem dependências externas), caminhos de diretórios de dados e exportações, catálogos de extração local do ERP, agendamento de atualização automática (30 min), portas e hosts HTTP, credenciais da Intranet e configurações de isolamento de sessão por cookies.

## Principais Funções / Métodos
* `_carregar_dotenv(env_paths)`: Carrega variáveis de `./.env` e `./backend/.env` usando `os.environ.setdefault` (variáveis do sistema operacional têm prioridade sobre o `.env`).
* Constantes de Caminhos: `BACKEND_DIR`, `PROJECT_ROOT`, `DATA_DIR`, `SNAPSHOTS_DIR`, `EXPORTS_DIR`, `FRONTEND_DIST`, `TEMPOS_EXTRACAO_FILE`.
* Parâmetros de Extração Local e Snapshots: `SNAPSHOT_PADRAO_NOME` (`snapshot_Geral`), `INTRANET_BASE_URL` (`http://192.168.0.6`), `EXTRACAO_MAX_WORKERS` (`12`), `FAMILIAS_EXTRACAO` (38 famílias), `LOCAIS_EXTRACAO` (52 locais) e `obter_locais_extracao()` (união com `DIVISAO_FABRICAS.json`).
* Parâmetros de Atualização Automática: `AUTO_REFRESH_ENABLED` (`True`), `AUTO_REFRESH_INTERVAL_SECONDS` (`1800` = 30 min), `AUTO_REFRESH_STARTUP_DELAY_SECONDS` (`5`), `AUTO_REFRESH_RUN_ON_STARTUP` (`False`).
* Parâmetros de Servidor: `HOST` (`0.0.0.0`), `PORT` (`8687`).
* Parâmetros de Sessão: `SESSION_COOKIE_NAME` (`ver_estoque_session`), `SESSION_COOKIE_MAX_AGE` (30 dias), `SESSION_TTL_SECONDS` (48 horas).
* Regras de Filtragem e Negócio:
  * `PEDIDOS_DESCONSIDERADOS_INT` / `PEDIDOS_DESCONSIDERADOS_STR`: Pedidos internos/fictícios tratados como sem pedido (`0`, `100`, `1000`).
  * `LOCAIS_ESTOQUE_DESCONSIDERADOS`: `frozenset({"TERCEIROS"})` — define os locais de estoque físico cujo saldo deve ser desconsiderado no cálculo de disponibilidade e no abatimento da fila.
  * `PRAZOS_EXPEDICAO` e `prazo_por_representante(rep)`: Mapeamento de prazos de expedição (em dias) por código de representante.
  * `MARGEM_EXPEDICAO_DIAS` (`1`), `FABRICAS_COMPONENTES_PADRAO` (`{"UNILIDER COMPONENTES", "ESTOFADOS COMPONENTES", "SALA DE JANTAR"}`) e `COMPORTAMENTO_FABRICAS_FILE` (`./backend/data/COMPORTAMENTO_FABRICAS.json`): Parâmetros de âncora, escopo padrão e persistência da rotina de Manutenção de Ordens.
* Credenciais da Intranet: `INTRANET_DEFAULT_USER` e `INTRANET_DEFAULT_PASS` lidos exclusivamente de `VER_ESTOQUE_INTRANET_USER` / `VER_ESTOQUE_INTRANET_PASS` (via ambiente ou `.env` local; sem senha fixa no código-fonte). Template em `./.env.example`.

## Dependências (Grafo)
**⬅️ Quem chama este módulo (Entrada):**
* [[API_FastAPI_Main]]
* [[Servico_Orquestrador_Service]]
* [[Gerenciador_Snapshots]]
* [[Extrator_ERP_Local]]
* [[Atualizacao_Automatica_30min]]
* [[Scraper_Intranet_PCP]]

**➡️ Quem este módulo chama (Saída/Uso):**
* Diretórios do sistema operacional (`./backend/data`, `./backend/data/snapshots`, `./backend/data/exports`).
* **Bibliotecas Externas:** `os`, `json`, `pathlib`.
