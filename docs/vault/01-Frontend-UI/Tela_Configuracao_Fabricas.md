---
modulo: "Tela_Configuracao_Fabricas"
tipo: "frontend"
linguagem: "javascript"
data_atualizacao: 2026-12-08
tags: [frontend, react, ui, configuracao-fabricas, manutencao-ordens, lider-design, acessibilidade]
---

# Tela: Configuração de Comportamento das Fábricas

**Responsabilidade:** Interface dedicada em `./frontend/src/screens/ConfiguracaoFabricas.jsx` (orquestrada por `./frontend/src/VerEstoque.jsx` via `telaAtiva === "manutencao_config"`, acessível pelo botão **Configurar Fábricas** no topo da `[[Tela_Manutencao_Ordens]]`) para parametrizar o comportamento de programação e tratamento `2030` de cada fábrica avaliada pelo motor `[[Manutencao_Ordens_Componentes]]`.

## Recursos da Interface

- **Topbar e Ações:** botão `Voltar para Manutenção` (com diálogo de confirmação `<dialog closedby="any">` caso existam alterações pendentes), `Restaurar Padrão` (com diálogo de confirmação) e `Salvar e Recalcular` (botão `submit` associado ao `<form>` via atributo `form={formId}`).
- **KPIs Resumo & Exemplo Guiado:** 4 cards clicáveis (Total de Fábricas, Programação Paralela, 2030 Adota Abertura do Pai, Regras Personalizadas) e bloco `<details>` retrátil ilustrando o caso `PEZINHO (Sequencial) → PES ACABA (Paralela + 2030 adota abertura do pai) → LE FABRI02 (Item Final)`.
- **Filtros (`<search>`):** busca livre por fábrica/grupo/observação, filtro por Grupo de Fábrica e chips (`Todas`, `Personalizadas`, `Paralela`, `2030 Adota Pai`).
- **Layout Master-Detail (`<form className="config-fabricas-form">`):**
  - **Lista de Fábricas (`.responsive-table`):** container rolável (`tabIndex={0}`, `role="region"`, `aria-labelledby`), cabeçalho `sticky`, `<th scope="row">`, LT nominal, badges de modo, regra `2030`, offset e indicador de alteração local pendente.
  - **Editor da Fábrica Selecionada:** `<fieldset>`/`<legend>` para **Modo de Programação** (`Sequencial` vs `Paralela`), **Fábricas Consumidoras em Paralelo** (todas vs lista filtrável de checkboxes quando `Paralela`), **Comportamento para OPs em 2030** (`Prioridade Urgente` vs `Adotar Abertura do Pai`), **Ajuste de Margem (`-30..+30` d.u.) e Observações (até 300 chars)**, botão `Redefinir esta fábrica` e card de pré-visualização dinâmica do impacto no motor MRP.
- **Acessibilidade & Fallbacks:** `accent-color: #8B5A2B` com fallback `@supports not` em `./frontend/src/index.css`, validação em `blur`/`submit` com `aria-invalid`/`aria-describedby`, anúncio `role="status"` (`aria-live="polite"`) e diálogos `<dialog closedby="any">` com fallback por coordenadas do backdrop.

## Dependências

- **⬅️ Orquestrado por:** `[[VerEstoque_Componente]]`, `[[Tela_Manutencao_Ordens]]`.
- **➡️ Consome RPCs:** `obter_configuracao_fabricas`, `salvar_configuracao_fabricas`, `restaurar_configuracao_fabricas_padrao` em `[[API_FastAPI_Main]]`.
- **🔗 Relacionado:** `[[Comportamento_Fabricas]]`, `[[Manutencao_Ordens_Componentes]]`.
