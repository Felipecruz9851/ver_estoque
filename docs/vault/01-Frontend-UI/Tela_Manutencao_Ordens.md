---
modulo: "Tela_Manutencao_Ordens"
tipo: "frontend"
linguagem: "javascript"
data_atualizacao: 2026-12-07
tags: [frontend, react, ui, manutencao-ordens, lider-design, acessibilidade]
---

# Tela: Manutenção de Ordens

**Responsabilidade:** Interface gerencial implementada em `./frontend/src/screens/ManutencaoOrdens.jsx` (navegável via `Sidebar` e orquestrada por `./frontend/src/VerEstoque.jsx`) no padrão visual **Líder Design** para inspeção ordem a ordem da folga/criticidade, oportunidades de desdobramento, cadeia multinível e tabela de prazos/pendências.

## Recursos da Interface

- **KPIs Gerenciais (5 cards clicáveis):** Ordens Avaliadas (com contagem em atraso), Podem Postergar (destacando atrasadas postergáveis), Críticas, Sem Demanda Ativa e Desdobramento Possível.
- **Filtros:** Seletor de Fábricas/Locais reutilizando `[[Modal_Filtro_Fabrica_Local]]` (pré-selecionado nos grupos de componentes `UNILIDER COMPONENTES`, `ESTOFADOS COMPONENTES`, `SALA DE JANTAR`), chips de status (`PODE_POSTERGAR`, `CRITICA`, `MANTER`, `SEM_DEMANDA`, `PRIORIDADE_2030`), toggles (`Apenas Atrasadas`, `Com Desdobramento`, `Prazo Provisório`), seletor `Ordens 2030`, âncora, busca livre debounced, período de datas e ordenação.
- **Tabela Responsiva (`responsive-table`):** container com `tabIndex={0}`, `role="region"`, `<thead>` `sticky top-0 z-10`, paginação incremental e badges `ATRASO`, `2030`, `Lote/Estoque`, `Prazo provisório`.
- **Modal Drill-Down (`<dialog closedby="any">`):** barra proporcional de desdobramento em 3 segmentos distintos (`Crítica / Imediata` = `qtd_critica`, `Postergável (futuro)` = `max(0, qtd_postergavel - qtd_sem_demanda)`, `Sem Demanda` = `qtd_sem_demanda`), tabela de fatias, stepper vertical nível a nível da árvore de impacto e lista FIFO das demais OPs do mesmo item.
- **Modal Documentação: Prazos, Pendências & Guia (`<dialog closedby="any">`):** aberto pelo botão **Documentação & Prazos** na `Topbar`, possui `role="tablist"` em linha única com navegação por teclado (`ArrowLeft`, `ArrowRight`, `Home`, `End` com *selection follows focus*, roving `tabIndex`, `scrollIntoView` e indicador visual em `::after` via `aria-selected`, WCAG 1.4.1):
  1. **Regras por Fábrica (`43`):** tabela filtrável com os prazos nominais de `./backend/prazos_producao.py` e sub-regras por prefixo/sufixo/comprimento.
  2. **Pendências (`PEND-01..06`):** cards das 6 pendências abertas de engenharia/dados.
  3. **Guia de Status & Nomenclaturas:** glossário visual interativo diretamente na interface explicando:
     - **5 Status de Manutenção:** `PODE_POSTERGAR`, `CRITICA`, `MANTER`, `SEM_DEMANDA` e `PRIORIDADE_2030` (comparação entre base efetiva `máx(Entrega Atual, Data Ref)` vs `Limite Teórico` + bloqueio de `PODE_POSTERGAR` para elos `2030` e necessidades vencidas, e ação para o PCP);
     - **Nomenclatura & Simbologia do Desdobramento:** leitura da fração `X / Y` (`qtd_critica / saldo`), `+Z p/ DD/MM/AAAA`, diferença entre lote divisível / indivisível (`X / Y`) / ocioso (`0 / Y`), legenda da barra proporcional de 3 cores, badges de fatia (`Ativa` vs `Sobra s/ demanda`) e exemplo prático ilustrado;
     - **Selos Operacionais:** `ATRASO`, `2030`, `Lote/Estoque`, `Entrega Pedido` e `Prazo provisório`;
     - **Colunas e Fórmulas Top-Down:** `Saldo / Est. L` (sem `TERCEIROS`), `Data Sugerida` vs `Teór:` (piso operacional na data de referência), `Variação (d.u.)`, `Nível • LT` e rastreamento de `Gargalo`.
- **Exportação Excel:** gera `.xlsx` com abas `Manutencao_Ordens` e `Detalhamento_Fatias`.

## Dependências

- **⬅️ Orquestrado por:** `[[VerEstoque_Componente]]`, `[[API_Client_Frontend]]`.
- **➡️ Consome RPCs:** `obter_manutencao_ordens`, `obter_detalhe_manutencao_ordem`, `exportar_manutencao_ordens_excel`, `obter_regras_prazos_producao` em `[[API_FastAPI_Main]]`.
- **🔗 Relacionado:** `[[Manutencao_Ordens_Componentes]]`, `[[Prazos_Producao_Por_Fabrica]]`.
