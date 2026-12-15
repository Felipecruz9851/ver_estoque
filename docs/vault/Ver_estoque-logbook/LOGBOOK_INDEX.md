# Índice Geral do Diário de Bordo

| Data | Foco Principal | Status Final | Nota Diária |
| :--- | :--- | :--- | :--- |
| 2026-12-15 | Filtro por fábrica/local de **componentes produzidos (`Tipo == 'P'`)** (`locais_componente` / **Fábrica (P)**), omissão de ordens sem componentes (`0/0`) e exibição do **saldo das ordens** (`saldo_disponiveis` / `saldo_com_falta`) nos KPIs de Disponibilidade (`./backend/service.py`, `./backend/main.py`, `./frontend/src/`, `13 passed` em `pytest`, `oxlint` 0 erros, build Vite OK) | CONCLUIDO | [[2026-12-15]] |
| 2026-12-09 | Inclusão da opção **Entrega da OP (`entrega_op`)** nos filtros por período de todas as telas, alinhamento dos critérios de período/`Ordens 2030` e exibição do **saldo das ordens por cenário** nos KPIs da Manutenção de Ordens (`./backend/manutencao_ordens.py`, `./frontend/src/screens/ManutencaoOrdens.jsx`, `./frontend/src/VerEstoque.jsx`, `4 passed` em `test_manutencao_ordens.py`, `oxlint` 0 erros, build Vite OK) | CONCLUIDO | [[2026-12-09]] |
| 2026-12-08 | Tela de Configuração de Comportamento das Fábricas (`./frontend/src/screens/ConfiguracaoFabricas.jsx`), suporte sequencial/paralelo e regra 2030 no motor (`./backend/comportamento_fabricas.py`, `./backend/manutencao_ordens.py`) e filtro de período estrito com seletor explícito **Ordens 2030** (`./backend/service.py`, `DisponibilidadeEstoque.jsx`, `ResumoFaltantes.jsx`, `34 passed`, `oxlint` 0 erros, build Vite OK) | CONCLUIDO | [[2026-12-08]] |
| 2026-12-07 | Revisão das regras de prazos com código, descrição, especificação e período (`./backend/prazos_producao.py` calibrado em `177.761` ordens, propagação em `./backend/manutencao_ordens.py`, UI `ManutencaoOrdens.jsx` e `177 passed` no `pytest`) | CONCLUIDO | [[2026-12-07]] |
| 2026-12-04 | Correção do filtro por família que excluía itens simulados | CONCLUIDO | [[2026-12-04]] |
| 2026-11-26 | Exclusão de saldo de estoque do local `TERCEIROS` (preservando metadados e locais com hífen como `UL-ALMOX05`) e invalidação versionada de `_cons_calculado.parquet` via `_cons_calculado.meta.json` | CONCLUIDO | [[2026-11-26]] |
| 2026-11-25 | Otimização completa de performance backend/frontend, acessibilidade (`<dialog>`, `<main>`, `<h1>`), SVG inline (`Icon.jsx`), code-splitting, layout responsivo Desktop/Mobile e realocação de OPs 2030 para `op_saldo_apos_d1` | CONCLUIDO | [[2026-11-25]] |
| 2026-11-24 | Correção do bug de datetime em scraper.py, modo Todas as OPs, visão Por Local → Item/Pedido em Faltantes, desconsideração dos pedidos 100/1000, sincronização de OCs (`oc_atrasadas-lgx.php`, `vidrosoc.php`, saldo sem x1000, TTL 30min, Tipo F e CST), Opção A (`Abatimento: Fila Global \| Apenas no Filtro`) e barra única condensada de filtros em Disponibilidade de Estoque | CONCLUIDO | [[2026-11-24]] |
| 2026-11-18 | Colunas de saldo de OPs (<= hoje+1 e > hoje+1) na Matriz Pivot e regra de prioridade máxima para OPs em 2030 | CONCLUIDO | [[2026-11-18]] |
| 2026-11-17 | Otimização completa de desempenho (Scraping concorrente, calc_data vetorizado, parquet cache, numpy e debounces) | CONCLUIDO | [[2026-11-17]] |
| 2026-11-13 | Nova tela Itens Faltantes (resumo por local de produção e tipo P/C com filtros espelhados) | CONCLUIDO | [[2026-11-13]] |
| 2026-11-12 | Filtro avançado e recálculo do consumo por famílias de componentes iniciados em 3 (Líder Design) | CONCLUIDO | [[2026-11-12]] |
| 2026-11-11 | Aplicação da identidade visual Líder Design, desacoplamento modular do frontend e conversão de modais para telas principais | CONCLUIDO | [[2026-11-11]] |
| 2026-11-10 | Linha de subtotal no topo das tabelas de componentes faltantes por fábrica e ajuste correspondente na imagem PNG | CONCLUIDO | [[2026-11-10]] |
| 2026-11-09 | Padronização para 2 casas decimais, KPI Total de Itens Avaliados e Tela de Matriz Pivot de Componentes Produzidos Faltantes (Local Pai × Local Comp × Prazo Expedição) | CONCLUIDO | [[2026-11-09]] |
| 2026-11-06 | Ajustes na tela de Resumo de Pedidos (soma do saldo de OCs até a abertura e cabeçalho fixo com transição suave entre MP e Componentes) | CONCLUIDO | [[2026-11-06]] |
| 2026-11-05 | Geração da estrutura completa do vault Obsidian (pastas 00 a 05) e grafo relacional da arquitetura | CONCLUIDO | [[2026-11-05]] |
| 2026-11-04 | Camada gerencial de insumos (OPs de componentes, OCs de matérias-primas com vínculo por pedido, saldo total, agrupamento por fábrica e Resumo do Pedido) | CONCLUIDO | [[2026-11-04]] |
| 2026-10-30 | Tratamento de itens fantasma (ies_tip_item = 'T') e promoção hierárquica de filhos no simulador | CONCLUIDO | [[2026-10-30]] |
| 2026-10-29 | Criação do projeto autônomo ver_estoque, Simulador de Pedidos e isolamento de sessão multiusuário via cookies | CONCLUIDO | [[2026-10-29]] |
