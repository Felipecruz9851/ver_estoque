---
modulo: "extrator.py"
tipo: "backend"
linguagem: "python"
data_atualizacao: 2026-12-18
tags: [codigo, backend, python, extrator, erp, intranet, httpx, polars]
---

# Módulo: extrator.py

**Responsabilidade:** Extrator autônomo em paralelo (`httpx.AsyncClient` + `asyncio` + `lxml.html` + `Polars`) que coleta diretamente da Intranet PCP (`http://192.168.0.6`) exclusivamente as 4 tabelas necessárias ao `Ver_estoque`, eliminando a dependência externa do projeto `Analise_compras` e do servidor `366n:8001`.

## Escopo Coletado
* `ordens`: `/pcp/atrasadas.php` para todos os locais retornados por `settings.obter_locais_extracao()`.
* `cons`: `/pcp/consumo_alt.php` para todos os locais retornados por `settings.obter_locais_extracao()`.
* `estoque`: `/pcp/estoque_lote.php` nas situações `L` (Livre) e `I` (Inspeção/Interditado).
* `apoio_compras`: `/pcp/apoio_compras_pcp_lgx.php` para as 38 famílias em `settings.FAMILIAS_EXTRACAO`.

> [!NOTE]
> Tabelas exclusivas do `Analise_compras` (`conf`, `apont`, `estoque_R`) não são coletadas neste extrator.

## Principais Funções / Classes
* `ExtratorERP`: Gerencia login síncrono/assíncrono (`PHPSESSID`), geração de tarefas (`gerar_tarefas()`), pool de workers (`executar_paralelo_async(max_workers=12)` com retries exponenciais e renovação de sessão), histórico EMA de tempos em `./backend/data/tempos_extracao.json` e fachada síncrona segura (`executar()`).
* `_extract_table(html)`: Converte `<table border="1">` para `pl.DataFrame` via `lxml.html` (com fallback `BeautifulSoup` e deduplicação de colunas).
* `juntar_tabelas(resultados)`: Concatena DataFrames por grupo com `pl.concat(..., how="diagonal_relaxed")` e saneia código PHP espúrio na coluna `Ordem`.
* `validar_integridade_dfs(dfs)`: Garante presença e não-vacuidade de `ordens`, `cons`, `estoque` e `apoio_compras` antes da persistência.
* `extrair_dados_erp(...)`: Orquestra extração, consolidação e validação retornando `(dfs, duracao_seg)`. Inclui CLI (`python backend/extrator.py`).

## Dependências (Grafo)
**⬅️ Quem chama este módulo (Entrada):**
* [[Gerenciador_Snapshots]]

**➡️ Quem este módulo chama (Saída/Uso):**
* [[Configuracao_Settings]]
* Intranet PCP (`http://192.168.0.6`)
* **Bibliotecas Externas:** `httpx`, `lxml`, `beautifulsoup4`, `polars`, `pandas`, `asyncio`.
