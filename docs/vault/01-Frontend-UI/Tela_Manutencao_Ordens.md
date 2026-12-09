---
modulo: "Tela_Manutencao_Ordens"
tipo: "frontend"
linguagem: "javascript"
data_atualizacao: 2026-12-09
tags: [frontend, react, ui, manutencao-ordens, lider-design, acessibilidade]
---

# Tela: Manutenção de Ordens

**Responsabilidade:** Interface gerencial implementada em `./frontend/src/screens/ManutencaoOrdens.jsx` (navegável via `Sidebar` e orquestrada por `./frontend/src/VerEstoque.jsx`) no padrão visual **Líder Design** para inspeção ordem a ordem da folga/criticidade, oportunidades de desdobramento, cadeia multinível, acesso à `[[Tela_Configuracao_Fabricas]]` e tabela de prazos/pendências.

## Recursos da Interface

- **Acesso à Configuração de Fábricas:** botão **Configurar Fábricas** na `Topbar` (com badge de contagem de fábricas customizadas via `configResumo`) abrindo `[[Tela_Configuracao_Fabricas]]`.
- **KPIs Gerenciais (5 cards clicáveis):** Ordens Avaliadas (com contagem e saldo em atraso), Podem Postergar (destacando quantidade e saldo de atrasadas com folga), Críticas, Sem Demanda Ativa e Desdobramento Possível — cada card exibe a quantidade de OPs e o respectivo saldo total (`saldo_*`) do cenário no recorte filtrado (`aria-pressed` e foco visível sem alteração de dimensões).
- **Filtros:** Seletor de Fábricas/Locais reutilizando `[[Modal_Filtro_Fabrica_Local]]` (pré-selecionado nos grupos de componentes `UNILIDER COMPONENTES`, `ESTOFADOS COMPONENTES`, `SALA DE JANTAR`), chips de status (`PODE_POSTERGAR`, `CRITICA`, `MANTER`, `SEM_DEMANDA`, `PRIORIDADE_2030`) e toggles (`Apenas Atrasadas`, `Com Desdobramento`, `Prazo Provisório`) com tooltips detalhando quantidade e saldo de cada cenário, seletor `Ordens 2030` alinhado às demais telas (`No período`, `Sempre incluir`, `Ocultar 2030`, `Apenas 2030`), âncora, busca livre debounced, período de datas padronizado (`Abertura da OP`, `Entrega da OP`, `Entrega do Pedido` e `Data Sugerida`) e ordenação.
- **Tabela Responsiva (`responsive-table`):** container com `tabIndex={0}`, `role="region"`, `<thead>` `sticky top-0 z-10`, paginação incremental e badges `ATRASO`, `2030`, `2030 → Pai`, `Paralela`, `Lote/Estoque`, `Prazo provisório` além de exibição discreta de `Ab. sug: DD/MM/AAAA`.
- **Modal Drill-Down (`<dialog closedby="any">`):** barra proporcional de desdobramento em 3 segmentos distintos (`Crítica / Imediata` = `qtd_critica`, `Postergável (futuro)` = `max(0, qtd_postergavel - qtd_sem_demanda)`, `Sem Demanda` = `qtd_sem_demanda`), abertura sugerida (`Ab. sug.`), tabela de fatias, stepper vertical nível a nível da árvore de impacto (com selos `Paralela`, `2030 → Adotou Abertura Pai` e `Ab. Teór`) e lista FIFO das demais OPs do mesmo item.
- **Modal Documentação: Prazos, Pendências & Guia (`<dialog closedby="any">`):** aberto pelo botão **Documentação & Prazos** na `Topbar`, possui `role="tablist"` em linha única com navegação por teclado (`ArrowLeft`, `ArrowRight`, `Home`, `End` com *selection follows focus*, roving `tabIndex`, `scrollIntoView` e indicador visual em `::after` via `aria-selected`, WCAG 1.4.1):
  1. **Regras por Fábrica (`43`):** tabela filtrável com os prazos nominais de `./backend/prazos_producao.py` e sub-regras por prefixo/sufixo/comprimento.
  2. **Pendências (`PEND-01..06`):** cards das 6 pendências abertas de engenharia/dados.
  3. **Guia de Status & Nomenclaturas:** glossário visual interativo incluindo agora a **Seção 5** dedicada à programação `Sequencial` vs `Paralela` e `2030 → Adotar Abertura do Pai`:
     - **5 Status de Manutenção:** `PODE_POSTERGAR`, `CRITICA`, `MANTER`, `SEM_DEMANDA` e `PRIORIDADE_2030`;
     - **Nomenclatura & Simbologia do Desdobramento:** leitura da fração `X / Y`, `+Z p/ DD/MM/AAAA`, legenda da barra proporcional de 3 cores e badges de fatia;
     - **Selos Operacionais:** `ATRASO`, `2030`, `2030 → Pai`, `Paralela`, `Lote/Estoque`, `Entrega Pedido` e `Prazo provisório`;
     - **Colunas e Fórmulas Top-Down:** `Saldo / Est. L`, `Data Sugerida` vs `Teór:`, `Variação (d.u.)`, `Nível • LT` e rastreamento de `Gargalo`.
- **Exportação Excel:** gera `.xlsx` com abas `Manutencao_Ordens` (incluindo `Abertura Sugerida` e `Modo Programação`) e `Detalhamento_Fatias`.

## Dependências

- **⬅️ Orquestrado por:** `[[VerEstoque_Componente]]`, `[[API_Client_Frontend]]`.
- **➡️ Consome RPCs:** `obter_manutencao_ordens`, `obter_detalhe_manutencao_ordem`, `exportar_manutencao_ordens_excel`, `obter_regras_prazos_producao` em `[[API_FastAPI_Main]]`.
- **🔗 Relacionado:** `[[Tela_Configuracao_Fabricas]]`, `[[Comportamento_Fabricas]]`, `[[Manutencao_Ordens_Componentes]]`, `[[Prazos_Producao_Por_Fabrica]]`.
