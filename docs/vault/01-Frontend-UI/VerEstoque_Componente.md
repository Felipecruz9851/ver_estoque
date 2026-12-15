---
modulo: "VerEstoque.jsx"
tipo: "frontend"
linguagem: "javascript"
data_atualizacao: 2026-12-15
tags: [codigo, frontend, javascript, react, ui]
---

# Módulo: VerEstoque.jsx

**Responsabilidade:** Orquestrador principal da interface em React/Vite do Ver Estoque, com code-splitting (`React.lazy` + `<Suspense>`) para telas secundárias e modais, cancelamento de requisições concorrentes via `AbortController`, ícones SVG inline (`./frontend/src/components/Icon.jsx`), notificações via `./frontend/src/components/Toast.jsx`, sidebar desktop colapsável e drawer mobile nativo em `<dialog>`, listagem paginada de itens finais (`DisponibilidadeEstoque.jsx`), tela de Itens Faltantes (`ResumoFaltantes.jsx`), detalhamento gerencial de insumos (`DetalhamentoInsumos.jsx`), resumo executivo de pedidos (`ResumoPedido.jsx`) e Matriz Pivot (`MatrizFaltasProduzidos.jsx`).

## Principais Funções / Métodos
* `carregarDados(resetar, paginaAlvo, recarregarCache)`: Dispara busca paginada com `AbortController` + `reqSeqRef` (preservando `loadingMoreRef` na rolagem infinita limitada por `max-h-[65vh] lg:max-h-none` em mobile), filtros ativos (`todas_ops`, `escopo_abatimento` — com `global` (`Fila Global`) e `filtrado` rotulado como **`Simular só no Filtro`** acompanhado de banner de alerta âmbar e atalho `Voltar para Fila Global` em `DisponibilidadeEstoque.jsx` / `DetalhamentoInsumos.jsx` / `MatrizFaltasProduzidos.jsx`, `filtroFamilias` para itens comprados em `3`, `filtroLocaisComponente` / `locais_componente` para componentes produzidos `Tipo == 'P'`, `filtroTipoData` com `abertura_op`/`entrega_op`/`entrega_pedido` e `filtro2030` — exibindo seletor explícito **Ordens 2030** e controle **Fábrica (P)** em `DisponibilidadeEstoque.jsx` com chip removível e formatação `DD/MM/AAAA` nos chips de período), atualizando `locaisComponentesP` no reset (`page == 0`), preenchendo os KPIs `100% Disponíveis na Fila` e `Com Componentes Faltando` com o **saldo das ordens** (`saldo_disponiveis` / `saldo_com_falta`) e percentual sobre o saldo total em destaque principal e a quantidade de ordens na linha secundária (`Ordens: N (P%)`), e sincronizando `dataOc` exibido na `Sidebar`.
* `handleAbrirModalFiltroLocalComponente()`: Abre `ModalFiltroFabricaLocal.jsx` com `modalLocalAlvo="componente"` sobre `locaisComponentesP` (com fallback RPC `obter_locais_componentes_p`) para filtrar componentes produzidos (`Tipo == 'P'`) por fábrica/local (ex.: `CADEIRAS`), repassando `filtroLocaisComponente` também para `carregarDetalhes`, `carregarResumoPedido`, `montarFiltrosFaltantes` e `handleExportarExcel`.
* `handleRecarregarGlobal()`: Acionado pelo botão da Sidebar; aguarda `carregarDados(true, 0, true)` e reatualiza automaticamente a tela secundária ativa (`faltantes`, `detalhes` ou `resumo`).
* `carregarFaltantes(forcarRecarga)`: Consulta `obter_resumo_faltantes` com `AbortController`, `JSON.stringify(debouncedColFiltros)` estável e filtros espelhados em [[Tela_Itens_Faltantes]].
* `montarFiltrosEscopoAtual()`: Empacota os filtros restritivos da fila para repasse coerente a `carregarDetalhes` e `carregarResumoPedido` quando `filtroEscopoAbatimento === "filtrado"`.
* `abrirModalSimulador()` / `fecharModalSimulador()`: Controla o diálogo nativo `<dialog>` (`SimuladorModal.jsx`) para inserção de pedidos de teste em fila.
* `handleConfirmarSimulacao()` / `handleRemoverPedidoSimulado(numPedido)` / `handleLimparSimulacao()`: Gerenciam pedidos simulados da sessão com feedback não-bloqueante via `Toast`.
* `handleExportarExcel()`: Solicita a geração e download da planilha Excel com a análise completa de atendimento e insumos.
* `abrirResumoPedido(numPedido, itemFinalOpcional)`: Consulta o endpoint gerencial e exibe `ResumoPedido.jsx` com 3 cards alinhados (`lg:grid-cols-[1.35fr_1fr_1fr]`), badge sem colisão e faltas agrupadas via `SecaoGerencialInsumos.jsx`.
* `abrirMatrizFaltantes()` / `carregarMatrizFaltantes()` / `handleExportarMatrizExcel()`: Controla `MatrizFaltasProduzidos.jsx` com `useDebounce(250)`, seletor de referência de período (`matrizTipoData`: `entrega_pedido`, `abertura_op` ou `entrega_op`), `gruposBase`/`gruposFiltrados` memoizados, accordions iniciando com apenas o 1º grupo aberto, `deferred-table-card`, import dinâmico de `exportarImagemMatriz.js` e exportação Excel/PNG.
* `abrirDetalhes(item)`: Abre `DetalhamentoInsumos.jsx` com cabeçalho responsivo, `role="tab"` acessível e inspeção detalhada dos insumos do item final.

## Dependências (Grafo)
**⬅️ Quem chama este módulo (Entrada):**
* [[Main_Montagem_React]]

**➡️ Quem este módulo chama (Saída/Uso):**
* [[API_Client_Frontend]]
* [[API_FastAPI_Main]]
* [[Servico_Orquestrador_Service]]
* [[Modal_Filtro_Fabrica_Local]]
* [[Modal_Filtro_Familia_Componente]]
* [[Tela_Itens_Faltantes]]
* **Bibliotecas Externas:** `react`, `react-dom`, `tailwindcss`.
