# Manual de Uso — Ver Estoque

Guia operacional completo das telas, filtros, cálculos e funções da aplicação **Ver Estoque**, voltado às equipes de **PCP**, **Compras** e **Engenharia**.

---

## Sumário

1. [Visão Geral e Conceitos-Chave](#1-visão-geral-e-conceitos-chave)
2. [Navegação Global (Barra Lateral e Ações do Sistema)](#2-navegação-global-barra-lateral-e-ações-do-sistema)
3. [Disponibilidade de Estoque](#3-disponibilidade-de-estoque)
4. [Detalhamento de Insumos](#4-detalhamento-de-insumos)
5. [Faltas Produzidos (Matriz Pivot)](#5-faltas-produzidos-matriz-pivot)
6. [Itens Faltantes](#6-itens-faltantes)
7. [Resumo Gerencial do Pedido](#7-resumo-gerencial-do-pedido)
8. [Manutenção de Ordens (MRP Top-Down)](#8-manutenção-de-ordens-mrp-top-down)
9. [Configuração de Fábricas](#9-configuração-de-fábricas)
10. [Simulador de Pedidos (Intranet)](#10-simulador-de-pedidos-intranet)
11. [Roteiros Práticos do Dia a Dia](#11-roteiros-práticos-do-dia-a-dia)
12. [Tabela de Referência Rápida de Filtros por Tela](#12-tabela-de-referência-rápida-de-filtros-por-tela)

---

## 1. Visão Geral e Conceitos-Chave

O **Ver Estoque** analisa a disponibilidade de componentes e matérias-primas contra o estoque físico em carteira, cruzando estruturas de engenharia com Ordens de Produção (OPs) e Ordens de Compra (OCs) da Intranet (`http://192.168.0.6`).

Para interpretar corretamente os números exibidos nas telas, considere as regras centrais do motor:

* **Acesso à aplicação:** após iniciar o servidor (`iniciar.bat` ou `python backend/main.py`), acesse `http://localhost:8687/ver_estoque` ou `http://127.0.0.1:8687/ver_estoque`.
* **Fila cronológica FIFO:** o consumo do estoque segue a fila ordenada por **data de abertura da OP** (mais antigas primeiro). Quando um item tem estoque suficiente apenas para as primeiras ordens da fila, as ordens posteriores passam a apontar falta.
* **Estoque considerado (Situação `L`, sem `TERCEIROS`):** o cálculo principal utiliza o saldo livre em **Situação `L`**, desconsiderando estoques localizados em depósito `TERCEIROS`.
* **Origem do insumo — Comprado (`C`) vs. Produzido (`P`):**
  * **Matéria-Prima / Comprado (`C`):** itens adquiridos de fornecedores. São enriquecidos com as **Ordens de Compra (OCs)** abertas da Intranet, saldo de OC até a abertura da OP e vínculo específico com o pedido.
  * **Componente Produzido (`P`):** subconjuntos/peças fabricados internamente. São agrupados pela **fábrica produtora do componente** e enriquecidos com OPs abertas (vinculadas a pedido ou lote).
* **Itens Fantasma (`Tipo = T`):** nós virtuais da estrutura de engenharia não consomem estoque próprio; seus componentes filhos são promovidos automaticamente para o nível pai durante a expansão da estrutura (BFS multinível).
* **Tecidos da Família `CST`:** tecidos customizados da família `CST` têm a disponibilidade verificada na tabela de controle da Intranet (`tecidos_customizados3.php`), em vez de depender apenas do estoque físico comum (sinalizados com selo `CST` e situação como `TECIDO CHEGOU`, pedido interno e previsão).
* **Pedidos `0`, `100` e `1000`:** números internos/fictícios do ERP são tratados como ordens de **Lote / Sem Pedido** (não vinculados a pedido comercial específico).
* **Ordens `2030` (Prioridade Máxima):** convenção fabril do ERP para ordens com data programada no ano `2030`. Recebem tratamento prioritário na fila e possuem seletor dedicado nos filtros de período.
* **Sessão isolada por navegador:** cada usuário recebe uma sessão identificada por cookie (`ver_estoque_session`). Simulações de pedidos e consultas ficam isoladas na sua sessão, sem afetar outros usuários.
* **Atualização automática (30 minutos):** o backend executa em segundo plano a extração atualizada das tabelas do ERP (`ordens`, `cons`, `estoque`, `apoio_compras`) e renova os caches a cada 30 minutos (também é possível forçar manualmente pelo botão **Recarregar Dados**).

---

## 2. Navegação Global (Barra Lateral e Ações do Sistema)

A barra lateral esquerda (**Navegação do Sistema**) permanece acessível em todas as telas:

### Telas disponíveis
1. **Disponibilidade de Estoque** — painel principal com todas as ordens, barra condensada de filtros, KPIs e tabela infinita.
2. **Faltas Produzidos (Matriz)** — matriz pivot por fábrica produtora do componente (`Tipo P`) e faixas de prazo de expedição.
3. **Itens Faltantes** — consolidado de tudo o que está faltando (`P` e `C`), espelhando os filtros da tela principal, com visão por insumo ou por local → item/pedido.
4. **Resumo do Pedido** — visão gerencial focada em resolver um pedido completo ou um item específico dele.
5. **Manutenção de Ordens** — análise MRP top-down para identificar OPs de componentes que podem ser postergadas, antecipadas (críticas) ou desdobradas, além do acesso à **Configuração de Fábricas**.

### Ferramentas do menu lateral
* **Recolher / Expandir menu lateral** (desktop): o botão no topo da barra alterna entre o menu completo (`256px`) e o modo compacto por ícones (`68px`), salvando sua preferência no navegador. Em telas menores (`< 1024px`), o menu abre como gaveta superior pelo botão de menu.
* **Simulador de Pedidos:** abre a janela modal para consultar/simular pedidos específicos da Intranet na fila atual. Quando há pedidos simulados ativos, um contador numérico aparece ao lado do item.
* **Limpar Simulação:** exibido automaticamente abaixo do Simulador sempre que existir ao menos 1 pedido simulado ativo; remove todos os pedidos simulados da sessão.
* **Bloco de Metadados (rodapé do menu):**
  * **Sessão Isolada:** código curto da sua sessão atual (ex.: `ca644223`).
  * **Snapshot:** nome do snapshot carregado (ex.: `Geral`) e data/hora da última atualização.
  * **OCs Intranet:** data e hora da última sincronização das Ordens de Compra na Intranet.
* **Recarregar Dados:** força a ressincronização da Intranet (OCs, Tecidos CST e snapshots) e recalcula a fila de estoque e a tela ativa.
* **Exportar Excel:** gera e baixa a planilha `.xlsx` referente à tela em que você está no momento (**Disponibilidade de Estoque**, **Itens Faltantes**, **Faltas Produzidos (Matriz)** ou **Manutenção de Ordens**).

---

## 3. Disponibilidade de Estoque

É a tela inicial do sistema (`/ver_estoque`). Permite avaliar rapidamente quais ordens têm 100% dos insumos disponíveis na fila e quais possuem faltas.

### 3.1. Cartões de Indicadores (5 KPIs)
Todos os KPIs refletem dinamicamente os filtros aplicados na barra e nas colunas:

| Card | O que exibe |
| :--- | :--- |
| **Total de Ordens** | Quantidade de ordens avaliadas no recorte atual (ou quantidade de simulados ativos quando aplicável). |
| **Saldo das Ordens** | Soma das quantidades (saldo em aberto) de todas as ordens avaliadas no filtro. |
| **100% Disponíveis na Fila** | Saldo total e percentual das ordens sem nenhuma falta, além da contagem e `%` de ordens (`Ordens: X (Y%)`) com barra de progresso verde. |
| **Com Componentes Faltando** | Saldo total e percentual das ordens que têm pelo menos 1 insumo em falta, contagem de ordens com falta e link direto **`Ver resumo de itens faltantes →`** (abre a tela *Itens Faltantes* mantendo os mesmos filtros). |
| **Total de Pedidos** | Quantidade de pedidos distintos presentes no recorte atual. |

### 3.2. Barra Condensada de Filtros

#### Filtros em Modal (seleção múltipla avançada)

1. **Local** (`Fábricas e Locais de Produção`):
   * Filtra os **locais de produção das ordens exibidas na tabela** (itens finais ou OPs, conforme o **Escopo**).
   * Possui 3 modos de uso dentro do modal:
     * **Visão Geral (Fábricas):** cartões das fábricas industriais com checkbox **Todos** (suporta seleção total ou parcial) para marcar/desmarcar todos os locais de uma fábrica de uma vez.
     * **Drill-down (Locais da Fábrica):** clique no corpo de um cartão de fábrica para ver e selecionar seus locais individuais (com botões **Marcar Todos** / **Desmarcar Todos** e **Voltar para Fábricas**).
     * **Busca Direta Global:** digite no campo superior (ex.: `ESTOF`) para listar e marcar locais diretamente pelo nome ou fábrica.
   * Use o **✕** ao lado do botão `Local` na barra para limpar rapidamente apenas esse filtro.

2. **Família (3)** (`Filtrar por Família do Componente — Itens 3`):
   * Filtra **e recalcula** a disponibilidade e o consumo considerando exclusivamente os componentes cuja família (itens iniciados em `3`) foi selecionada (ex.: `CST`, `FEC`, `COL`, `EMB`).
   * Exibe o grupo e a quantidade de itens cadastrados por família (com selo `TECIDOS CST` na família `CST`).
   * Possui busca por código/grupo, **Selecionar Todas**, **Limpar** e botão **Aplicar Filtro**.

3. **Fábrica (P)** (`Filtrar por Fábrica do Componente — Produzidos (P)`):
   * Filtra **e recalcula** o consumo exclusivamente para componentes produzidos internamente (**Tipo `P`**) fabricados nos locais selecionados (ex.: `CADEIRAS`, `METALURGIA`, `VIDRACARIA`).
   * Usa a mesma interface em grade/drill-down/busca do modal de fábricas.
   * Quando ativo, aparece também nos chips de `Filtros Ativos`.

> **Importante:** os filtros **Família (3)** e **Fábrica (P)** atuam dentro do cálculo de consumo/disponibilidade dos componentes, não apenas escondendo linhas da tabela — ou seja, o percentual de disponibilidade e o status de cada item final passam a refletir apenas aqueles componentes filtrados.

#### Filtros Diretos na Barra

* **Período** (Referência de Data + Data Inicial `–` Data Final):
  * Escolha qual data será usada no intervalo:
    * **Abertura de OP**
    * **Entrega de OP**
    * **Entrega de Pedido**
  * Preencha a data inicial, a data final ou ambas.
* **Ordens 2030**: controla como ordens com abertura em `2030` reagem quando há filtro de período ativo:
  * **No período** *(padrão)*: trata as ordens 2030 estritamente conforme as datas informadas no período.
  * **Sempre incluir**: mantém as ordens 2030 visíveis mesmo quando fora do intervalo de datas selecionado.
  * **Ocultar 2030**: remove todas as ordens 2030 do resultado.
  * **Apenas 2030**: exibe exclusivamente ordens em 2030.
* **Baixa**: filtra os componentes considerados no cálculo pela flag de baixa (`Todas`, `Sim (S)` ou `Não (N)`). Útil para focar apenas nos itens pendentes de baixa (`N`) ou já baixados (`S`).
* **Origem**: restringe a análise aos insumos do tipo `Todas`, `Comprado (C)` ou `Produzido (P)`.
* **Status**: filtra as ordens pelo resultado final na fila (`Todos`, `Disponíveis` ou `Com Falta`).
* **Escopo**:
  * **Itens Finais** *(padrão)*: exibe apenas os itens finais faturáveis (raiz da estrutura) com expansão **MRP multinível**.
  * **Todas as OPs**: exibe **todas as OPs abertas** (com ou sem item pai, incluindo subcomponentes intermediários) avaliando os **insumos diretos (1 nível)** de cada OP. Na tabela, a coluna passa a se chamar `Código / OP` e linhas filhas mostram o selo `Subcomp.` com o código do `Pai`.
* **Abatimento**:
  * **Fila Global** *(padrão real)*: o estoque físico é abatido primeiro por toda a carteira global em ordem FIFO antes de aplicar os filtros da tela. Representa a disponibilidade real considerando tudo o que já está comprometido na fábrica (incluindo datas anteriores, prioridades `2030` e outras fábricas).
  * **Simular só no Filtro**: modo de simulação que calcula o abatimento de estoque **ignorando o consumo de pedidos/OPs fora dos filtros atuais**. Ao ativar, o sistema exibe um **banner amarelo de alerta** avisando que a disponibilidade real pode estar superestimada, com o botão **Voltar para Fila Global** para sair rapidamente do modo simulação.
* **Simulados (`N`)**: botão toggle que filtra a tabela para exibir apenas pedidos consultados/simulados via Simulador de Pedidos.
* **Limpar**: aparece quando qualquer filtro está ativo e restaura todos os filtros da barra e das colunas ao padrão inicial.

### 3.3. Filtros por Coluna e Tabela Infinita

* **Filtros no cabeçalho da tabela:** clique no ícone de funil ao lado dos títulos **Código (Item Final) / Código / OP**, **Descrição do Produto**, **Pedido**, **Local Produção**, **Abertura OP**, **Saldo**, **Entrega** ou **Status** para abrir um popover de busca textual na coluna (`Aplicar`, `Cancelar` ou `Limpar`). Colunas filtradas ficam destacadas em marrom e exibem o botão `✕` no cabeçalho e um chip em **Filtros Ativos**.
* **Paginação contínua (rolagem infinita):** a tabela carrega blocos de 50 linhas automaticamente conforme você rola para baixo; o rodapé informa quantos registros estão exibidos em relação ao total.
* **Badges na primeira coluna:**
  * `OP <número>`: número da Ordem de Produção.
  * `Subcomp.` (com `Pai <código>`): exibido no modo **Todas as OPs** quando a OP é componente de um item pai.
  * `Simulado`: pedido novo importado da Intranet via Simulador.
  * `Ordem criada`: pedido que já existia na carteira e teve sua abertura simulada no Simulador mantendo o saldo original.
* **Ações na linha:**
  * Clicar no **número do Pedido** ou no botão **Resumo** abre a tela **Resumo do Pedido** diretamente para aquele pedido.
  * Clicar em **Insumos** abre a tela **Detalhamento de Insumos** para aquela OP/item.

---

## 4. Detalhamento de Insumos

Aberta ao clicar em **Insumos** em qualquer linha da *Disponibilidade de Estoque* (ou em *Itens Faltantes*).

### Cabeçalho e Metadados
* Mostra **Código**, **OP**, indicação de **Item Final Faturável** ou **Subcomponente de `<pai>`**, status geral (`100% Disponível na Fila` ou `N insumo(s) em falta`), selo de simulação (quando aplicável) e alerta caso o modo **Simulação: só no filtro** esteja ativo.
* Grid resumo da OP: **Posição na Fila** (`#N`), **Número do Pedido**, **Fábrica Responsável**, **Abertura da OP**, **Saldo OP** e **Data de Entrega**.
* Botão **Resumo do Pedido `#<número>`** no canto superior direito do card para pular diretamente para o resumo completo do pedido.

### Abas e Filtros Internos
* **O que falta para o item (`N`)**: lista apenas os insumos com falta > 0.
* **Disponíveis (`N`)**: lista os insumos totalmente atendidos pelo saldo na fila.
* **Baixa** (`Todas`, `S`, `N`) e **Origem** (`Todas`, `Matéria-Prima (C)`, `Componente (P)`): refiltram imediatamente os insumos da OP.

### Leitura das Tabelas Gerenciais
1. **Matérias-Primas e Insumos Comprados (Tipo C):**
   * **Saldo Total Estoque**: estoque físico total em Situação `L` (ou badge `CST (Intranet)` para tecidos da família CST).
   * **Saldo na Fila**: quanto restava do estoque quando chegou a vez desta OP na fila FIFO.
   * **Consumo** e **Falta**: necessidade da OP e quantidade descoberta.
   * **Ordem de Compra (OC)**: número da OC, status (`Em Aberto (A)` ou `Ped.Compra #...`), `Qtd OC` e fornecedor/comprador (ou `Sem OC aberta`). Para itens `CST`, exibe também situação (`TECIDO CHEGOU`, etc.) e `Ped.Int #`.
   * **Previsão OC**: data prevista de entrega da OC (ou previsão CST).
   * **Saldo OC até Abertura**: soma do saldo em OCs com previsão **menor ou igual à data de abertura da ordem** (verde quando cobre a falta, âmbar quando parcial). Quando há OCs adicionais com previsão posterior, exibe `Total OC: X` abaixo.
   * **Vínculo / Observação OC**: indica se a OC está `Vinculada ao Pedido` ou se foi selecionada pela `Previsão mais antiga`, além da observação da OC.
2. **Componentes Produzidos Internamente (Tipo P) — Agrupados por Fábrica:**
   * Agrupados em blocos por fábrica produtora, mostrando quantos itens têm falta e quantos possuem OP aberta (`OPs abertas: X/Y`).
   * Colunas: **Componente**, **Descrição**, **Baixa**, **Saldo Total Estoque**, **Saldo na Fila**, **Consumo**, **Falta**, **OP Componente** (com selo `Pedido` ou `Lote` e `Saldo OP`), **Abertura OP** e **Entrega OP**.

---

## 5. Faltas Produzidos (Matriz Pivot)

Tela dedicada ao planejamento de produção de **componentes produzidos (`Tipo P`) faltantes**, agrupados por fábrica do componente e distribuídos pelos **prazos de expedição** (calculados a partir do código do Representante do pedido).

### 5.1. Menu de Opções de Filtros para Cálculo
Pode ser expandido ou recolhido pelo botão **Ocultar Menu de Filtros / Abrir Menu de Filtros** no cabeçalho. Divide-se em 3 colunas:

1. **Local Produção do Item Pai (Pai):** selecione quais fábricas de itens finais entram no cálculo (com busca, **Todos** e **Limpar**).
2. **Local do Componente Produzido (P):** selecione quais fábricas produtoras de componentes deseja analisar (com busca, **Todos** e **Limpar**).
3. **Prazos de Expedição e Parâmetros de Cálculo:**
   * Mostra os 3 prazos de expedição consolidados automaticamente:
     * **R. Multimarcas e Nordeste** (`10` dias)
     * **Fora de MG** (`8` dias)
     * **MG e franquia** (`3` dias)
   * **Escopo de Abatimento:** `Fila Global Completa` *(real)* vs. `Simular só nos Marcados` *(exibe aviso amarelo de simulação)*.
   * **Baixa Componente:** `Todas (S e N)`, `Apenas Baixadas (S)` ou `Apenas Pendentes (N)`.
   * **Período (Opcional):** escolha `Entrega do Pedido`, `Abertura da OP` ou `Entrega da OP` e informe data inicial/final.
   * **Calcular / Atualizar Matriz Pivot:** dispara o recálculo da matriz com os parâmetros escolhidos.

### 5.2. Resultados, Tabelas e Exportações
* **5 cards de totais gerais:** `Fábricas de Componente` (com total de componentes únicos), os 3 totais por prazo de expedição (`R. Multimarcas e Nordeste`, `Fora de MG`, `MG e franquia`) e `Total Faltante Geral` (com quantidade de pedidos afetados).
* **Busca rápida e controle de grupos:** filtre por código ou descrição do componente na barra de busca (a digitação filtra localmente com debounce e `Enter` também consulta no backend) e use **Expandir Todos** / **Recolher Todos** para abrir ou fechar os blocos das fábricas.
* **Estrutura de cada fábrica:**
  * Cabeçalho em accordion exibindo o nome da fábrica, quantidade de componentes, subtotais por prazo e total faltante.
  * **Linha `SUBTOTAL` fixa no topo** da tabela (logo abaixo do cabeçalho), facilitando a leitura imediata dos totais sem precisar rolar até o fim.
  * Colunas de falta por prazo + **Total Faltante** + duas colunas de cobertura por OPs abertas do componente:
    * **Saldo da ops do item com abertura menor ou igual a hoje+1**
    * **Saldo das OPs com abertura maior que hoje+1**
  * Tabelas com mais de 50 componentes mostram o botão **Ver todos os N componentes desta fábrica**.
* **Exportações:**
  * **Gerar Imagem (.png)** (dentro do cabeçalho de cada fábrica): gera uma imagem PNG em alta resolução da tabela daquela fábrica específica, pronta para envio/compartilhamento.
  * **Exportar Matriz Excel** (topo direito): exporta a matriz completa para `.xlsx`.

---

## 6. Itens Faltantes

Consolida **tudo o que está faltando** (`Tipo P` e `Tipo C`) para o mesmo recorte filtrado na *Disponibilidade de Estoque*. Os filtros são **espelhados** nos dois sentidos: alterar um filtro aqui também atualiza a tela principal.

### Indicadores e Filtros
* **Barra de filtros espelhados:** botões de modal (`Todos os locais`, `Todas as famílias`, `Todas fáb. comp.`), inputs de `Pedido` e `Item final` (ou `Item, OP ou desc.` no modo `Todas as OPs`), seletor de `Período` (`Abertura da OP`, `Entrega da OP`, `Entrega do pedido`), `Ordens 2030`, `Baixa`, toggle `Itens Finais | Todas as OPs`, toggle `Abatimento: Fila Global | Simular só no Filtro` e `Limpar filtros`.
* **4 cards KPI:** `Itens finais com falta` (ou `Ordens (OPs) com falta`) + pedidos afetados; `Produzidos faltantes (P)` (locais e quantos têm OP); `Comprados faltantes (C)` (fábricas e quantos têm OC); `Falta total (un.)` dividida entre `P` e `C`.

### Modos de Visualização e Abas
* **Modo de visualização:**
  * **Consolidado por Insumo**: agrupa os **Componentes produzidos (Tipo P)** pelo *local de produção do componente* e as **Matérias-primas e insumos comprados (Tipo C)** pela *fábrica consumidora*, somando consumo e falta de todas as ordens. Exibe `Estoque`, `Consumo`, `Falta`, `OP`/`OC`, `Abertura / Entrega OP` ou `Previsão OC` e quantidade de `Pedidos` (passe o mouse no número para ver a lista de pedidos).
  * **Por Local → Item / Pedido**: organiza por **Local de Produção** e, dentro dele, lista cada **Item Final / OP / Pedido** (com abertura, entrega, saldo OP e cliente) junto à tabela de insumos faltantes daquela ordem, com botões diretos para abrir o **Pedido `#N`** (*Resumo do Pedido*) ou **Ver Insumos** (*Detalhamento de Insumos*).
* **Abas de origem:** `Todos`, `Produzidos (P)` e `Comprados (C)`.
* **Busca local e expansão:** campo de busca instantânea (filtra código, descrição, local, pedido, OP ou cliente) e botões **Expandir | Recolher** para abrir ou fechar todos os grupos.
* **Ações no topo:** **Atualizar** (recarrega snapshot e sincroniza OCs da Intranet), **Exportar Excel** e **Voltar**.

---

## 7. Resumo Gerencial do Pedido

Responde de forma consolidada **"o que falta para resolver o pedido inteiro ou um item específico dele"**.

* **Consulta de Pedido:** digite o número do pedido no campo `Pedido:` no topo (ou clique em um pedido na *Disponibilidade de Estoque* / *Itens Faltantes*) e clique em **Consultar**.
* **3 cards executivos:**
  1. **Dados do Pedido:** número, cliente, status (`Pedido 100% Disponível` ou `X de Y com falta`), abertura, entrega e quantidade de itens finais.
  2. **Matérias-Primas Faltantes (Tipo C):** total em falta, quantas têm OC aberta e quantas têm OC vinculada ao pedido.
  3. **Componentes Faltantes (Tipo P):** total em falta, quantas fábricas têm pendência e quantos têm OP aberta.
* **Escopo da Análise:** escolha **Pedido Completo (`N` itens)** para somar tudo o que falta para o pedido inteiro (mostrando a coluna extra **`Item(ns) do Pedido`** para rastrear quais itens finais consomem cada insumo) ou clique em um dos botões individuais `#<fila> <item>` para isolar apenas aquele item.
* **Abas e filtros:** alterne entre **O que falta para resolver o Pedido/Item** e **Insumos já Disponíveis**, e filtre por **Baixa** (`Todas`, `S`, `N`) e **Tipo** (`Todos`, `Matéria-Prima (C)`, `Componente (P)`).

---

## 8. Manutenção de Ordens (MRP Top-Down)

Ferramenta de reprogramação de ordens de **componentes produzidos**, avaliando a cadeia de demanda de cima para baixo (do pedido raiz/item final até os componentes) com abatimento de estoque FIFO e suporte a **desdobramento de lote**.

### 8.1. 5 Cards de KPI Clicáveis
Clicar em um card aplica (ou remove) o filtro correspondente na tabela abaixo. Cada card exibe a **quantidade de ordens** e o **saldo total**:

1. **Ordens Avaliadas:** total de OPs no recorte atual e quantas estão em atraso.
2. **Podem Postergar:** OPs cuja necessidade mais urgente na cadeia é posterior à `máx(Entrega Atual, Data Ref)`, incluindo quantas aparentam atraso no ERP mas possuem folga real (`em atraso c/ folga`).
3. **Críticas:** OPs que precisam ser antecipadas/priorizadas (entrega atual posterior ao limite teórico, limite vencido ou cadeia `2030`).
4. **Sem Demanda Ativa:** OPs sem fatias de consumo alocadas (cobertas por estoque Situação `L`, supridas por OPs mais antigas ou sem OP pai consumidora).
5. **Desdobramento Possível:** OPs com saldo divisível — parte é crítica em uma data próxima e o restante pode ser postergado para datas futuras ou sobra.

### 8.2. Barra de Filtros e Ordenação
* **Fábricas / Locais:** por padrão inicia com os locais das 3 fábricas de componentes (`UNILIDER COMPONENTES`, `ESTOFADOS COMPONENTES`, `SALA DE JANTAR`), indicando `N padrão`. Você pode abrir o modal para escolher locais específicos ou limpar a seleção para ver **Todas**.
* **Busca Livre:** busca por número da `Ordem`, código do `Item`, `Descrição` ou `Pedido Raiz`.
* **Período:** permite filtrar por `Abertura da OP`, `Entrega da OP`, `Entrega do Pedido` ou **`Data Sugerida`** entre data inicial e final.
* **Ordens 2030:** `No período`, `Sempre incluir`, `Ocultar 2030` ou `Apenas 2030`.
* **Âncora:** filtra pela origem da âncora na raiz da cadeia (`Todas`, `Entrega Pedido` ou `Lote / Estoque`).
* **Ordenar por:** `Impacto (Prioridade)` *(padrão)*, `Entrega Atual`, `Data Sugerida`, `Variação (d.u.)` ou `Ordem (Número)`.
* **Chips de Status:** `Todos`, `Pode Postergar`, `Crítica`, `Manter`, `Sem Demanda`, `Prioridade 2030`.
* **Toggles rápidos:**
  * `Apenas Atrasadas`: filtra somente OPs com selo `ATRASO`.
  * `Com Desdobramento`: filtra somente OPs que permitem fracionamento do lote.
  * `Prazo Provisório`: filtra OPs cuja cadeia usa algum lead time ainda pendente de validação.

### 8.3. Como ler a Tabela e o Modal "Ver Cadeia"
* **Selos na coluna Ordem:** `ATRASO` (entrega atual anterior à data de referência), `2030` (própria OP ou cadeia em 2030), `2030 → Pai` (OP 2030 que adotou abertura do pai), `Lote/Estoque` e `Prazo provisório`.
* **Fábrica / Nível:** indica a fábrica, o nível na estrutura, o prazo próprio em dias úteis (`d.u.`) e o selo `Paralela` quando configurado.
* **Data Sugerida vs. `Teór.` / `Ab. sug:`:** a `Data Sugerida` aplica o piso da data de referência (`máx(Limite Teórico, Data Ref)`). Quando a data teórica ficou no passado, exibe `Teór: DD/MM/AAAA` abaixo. Fábricas paralelas ou com regra 2030 adaptada exibem também `Ab. sug:`.
* **Variação (d.u.):** diferença em **dias úteis** (considerando fins de semana e feriados industriais). Valores positivos (`+N d.u.` em verde) indicam folga para postergar; valores negativos (`-N d.u.` em vermelho) indicam necessidade de antecipação.
* **Desdobramento:** lê-se `Crítica / Saldo Total` (ex.: `5 / 50` com `+45 p/ 26/12/2026`). Quando `0 / 50`, não há demanda ativa; quando `50 / 50`, o lote inteiro é necessário na data sugerida.
* **Gargalo (Consumidora → Pedido Raiz):** mostra qual OP consumidora imediata e qual Pedido Raiz/Entrega determinam a data crítica.
* **Botão `Ver Cadeia`:** abre o modal **Cadeia de Impacto e Desdobramento** com:
  1. Resumo da OP e **barra proporcional do saldo** (vermelho = Crítica/Imediata, verde = Postergável futuro, cinza = Sem Demanda).
  2. **Fatias de Consumo Alocadas:** cada fatia `Ativa` ou `Sobra s/ demanda` com OP consumidora, lead time, limite teórico, data sugerida e pedido raiz.
  3. **Árvore de Impacto (Nível a Nível):** passo a passo da OP raiz até a OP alvo, mostrando descontos de expedição (`+1 d.u.` de margem) e lead time de cada fábrica.
  4. **Demais OPs do Item em Ordem FIFO:** lista todas as outras OPs abertas do mesmo componente, permitindo clicar no número de qualquer uma para navegar para sua cadeia.

### 8.4. Documentação & Prazos e Exportação
* **Documentação & Prazos** (topo): abre janela com 3 abas:
  * **Regras por Fábrica:** tabela pesquisável dos prazos nominais padrão e sub-regras por prefixo/descrição/período.
  * **Pendências (`PEND-01..06`):** lista de regras de lead time em revisão com prioridade e ação necessária.
  * **Guia de Status & Nomenclaturas:** referência oficial das fórmulas, status, desdobramento e selos.
* **Exportar Excel** e **Recarregar**: exporta a lista filtrada para `.xlsx` ou força recarga dos cálculos.

---

## 9. Configuração de Fábricas

Acessada pelo botão **Configurar Fábricas** no topo da tela *Manutenção de Ordens* (exibe um contador com a quantidade de fábricas personalizadas).

* **4 KPIs clicáveis** para filtrar a lista: `Total de Fábricas`, `Programação Paralela`, `2030 Adota Abertura do Pai` e `Regras Personalizadas`.
* **Filtros da lista:** busca por fábrica/grupo/observação, seletor `Grupo de Fábrica` e chips rápidos (`Todas`, `Personalizadas`, `Paralela`, `2030 Adota Pai`).
* **Editor de regra por fábrica** (painel direito ao selecionar uma linha):
  1. **Modo de Programação:**
     * **Sequencial:** desconta integralmente o lead time da fábrica antes da necessidade da consumidora.
     * **Paralela:** alinha a abertura sugerida em paralelo com a consumidora, sem empilhar o lead time completo. Pode valer para **Todas as fábricas consumidoras** ou **Apenas fábricas selecionadas** (checkboxes pesquisáveis).
  2. **Comportamento para OPs em 2030:**
     * **Prioridade Urgente** *(padrão ERP)*: puxa a necessidade para a data de referência.
     * **Adotar Abertura do Pai (se item final no prazo):** evita propagar urgência `2030` se o item final da cadeia estiver dentro do prazo.
  3. **Ajuste de Margem e Observações:**
     * **Offset em dias úteis (`-30` a `+30`):** valores positivos antecipam a data sugerida; valores negativos postergam.
     * **Observação operacional:** anotação livre de até `300` caracteres.
  4. **Pré-visualização do comportamento no motor:** resume dinamicamente em texto o efeito combinado das opções marcadas antes de salvar.
* **Ações:**
  * **Redefinir esta fábrica:** volta apenas a fábrica selecionada para o padrão sequencial no rascunho local.
  * **Salvar e Recalcular:** persiste as alterações em `COMPORTAMENTO_FABRICAS.json` e recalcula imediatamente a *Manutenção de Ordens*.
  * **Restaurar Padrão:** restaura a configuração padrão do sistema (com `PES ACABA` pré-configurada), mediante confirmação.
  * **Voltar para Manutenção:** se houver alterações não salvas, solicita confirmação antes de descartar.

---

## 10. Simulador de Pedidos (Intranet)

Permite testar o impacto de **pedidos específicos** diretamente da Intranet (`192.168.0.6`) dentro da sua sessão isolada, sem afetar o ERP nem outros usuários.

1. Clique em **Simulador de Pedidos** na barra lateral.
2. Em **Credenciais da Intranet**, informe seu **Usuário** e **Senha** da Intranet (armazenados apenas na sessão do navegador enquanto a aba estiver aberta).
3. Em **Pedidos para Consultar / Simular**:
   * Digite o **Número do Pedido** (aceita adicionar várias linhas pelo botão **Adicionar outro pedido** ou informar múltiplos números na linha).
   * Informe a **Data de Entrega Desejada** (usada para posicionar o pedido na fila FIFO por abertura). Se deixada **em branco**, o pedido é posicionado no **final da lista/fila**.
4. Clique em **Confirmar e Recalcular Fila**:
   * **Pedido novo (fora do snapshot):** importa estrutura e saldo da Intranet e destaca a linha com o selo marrom **`Simulado`**.
   * **Pedido já existente na carteira:** mantém os números e saldos originais do snapshot e atualiza a data de abertura com base na entrega desejada, destacando a linha com o selo **`Ordem criada`**.
5. **Gerenciando a simulação ativa:**
   * Na tela de *Disponibilidade de Estoque*, os pedidos simulados aparecem em chips logo abaixo da barra de filtros (**Pedidos no Simulador**), onde podem ser removidos individualmente no `×`.
   * Use o botão **Simulados** na barra para isolar somente as linhas da simulação, ou **Limpar Simulação** na barra lateral (ou **Limpar todos** dentro do modal) para encerrar a simulação.

---

## 11. Roteiros Práticos do Dia a Dia

### Roteiro A — Conferir o que falta para um pedido específico
1. Na tela **Disponibilidade de Estoque**, digite o número no popover da coluna **Pedido** (ou clique no número do pedido na tabela) **ou** abra **Resumo do Pedido** no menu lateral.
2. Consulte o pedido e verifique os cards de **Matérias-Primas Faltantes (C)** e **Componentes Faltantes (P)**.
3. Se o pedido tiver vários itens finais, clique nos botões individuais em **Escopo da Análise** para saber qual item depende de qual insumo.
4. Na tabela de Matérias-Primas, cheque **OC**, **Previsão OC**, **Saldo OC até Abertura** e **Vínculo**.

### Roteiro B — Planejar a produção semanal de uma fábrica de componentes (`Tipo P`)
1. Abra **Faltas Produzidos (Matriz)** no menu lateral.
2. No menu de filtros, marque os locais de **Item Pai** desejados (ou todos) e selecione na coluna 2 apenas a sua fábrica em **Local do Componente Produzido (P)**.
3. Clique em **Calcular / Atualizar Matriz Pivot**.
4. Avalie as quantidades separadas por **MG e franquia**, **Fora de MG** e **R. Multimarcas e Nordeste**, comparando com as colunas de **Saldo das OPs (`<= hoje+1` e `> hoje+1`)**.
5. Clique em **Gerar Imagem (.png)** no card da fábrica para compartilhar o quadro com a produção ou em **Exportar Matriz Excel** para trabalhar em planilha.

### Roteiro C — Descobrir o que pode ser postergado ou precisa de prioridade na fábrica
1. Acesse **Manutenção de Ordens** no menu lateral.
2. Clique no KPI **Críticas** (ou ative **Apenas Atrasadas**) para identificar gargalos que exigem antecipação.
3. Depois clique no KPI **Podem Postergar** ou **Desdobramento Possível** para encontrar OPs que podem liberar capacidade imediata.
4. Clique em **Ver Cadeia** na linha da OP para confirmar quais pedidos raiz estão puxando aquela ordem e em quais quantidades (fatias).

### Roteiro D — Simular a entrada de um pedido novo antes de confirmar entrega
1. Abra **Simulador de Pedidos** na barra lateral, informe suas credenciais da Intranet, o número do pedido e a data desejada.
2. Confirme para recalcular a fila e clique no botão **Simulados** na barra da *Disponibilidade de Estoque*.
3. Verifique se o pedido ficou `Disponível` ou com falta e clique em **Resumo** para checar previsões de OCs e OPs necessárias.

---

## 12. Tabela de Referência Rápida de Filtros por Tela

| Filtro / Controle | Disponibilidade | Detalhamento Insumos | Matriz Pivot | Itens Faltantes | Resumo Pedido | Manutenção Ordens | Config. Fábricas |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Local de Produção (Pai)** | Modal (`Local`) | — | Checklist Col. 1 | Espelhado | — | Modal (padrão 3 fáb.) | Lista / Grupo |
| **Fábrica do Componente (`P`)** | Modal (`Fábrica (P)`) | — | Checklist Col. 2 | Espelhado | — | — | — |
| **Família do Componente (`3`)** | Modal (`Família (3)`) | Herdado | — | Espelhado | Herdado | — | — |
| **Período + Tipo de Data** | `Abertura OP` / `Entrega OP` / `Entrega Pedido` | — | `Entrega Pedido` / `Abertura OP` / `Entrega OP` | Espelhado | — | + `Data Sugerida` | — |
| **Ordens 2030** | Select (4 opções) | — | — | Espelhado | — | Select (4 opções) | Regra `2030` por fábrica |
| **Baixa (`Todas / S / N`)** | Barra | Botões internos | Select Col. 3 | Espelhado | Botões internos | — | — |
| **Origem (`Todas / C / P`)** | Barra (`Origem`) | Botões internos | Apenas `P` | Abas (`Todos / P / C`) | Botões internos | Apenas `P` | — |
| **Status** | `Todos / Disponíveis / Com Falta` | Abas (`Faltando / Disponíveis`) | Apenas faltantes | Apenas faltantes | Abas (`Faltando / Disponíveis`) | Chips + KPIs (5 status) | Chips (4 filtros) |
| **Escopo (`Itens Finais / Todas OPs`)** | Barra | Herdado | Itens Finais | Espelhado | Pedido / Item | OPs Componentes | — |
| **Abatimento (`Fila Global / Simular só no Filtro`)** | Barra | Herdado | Select Col. 3 | Espelhado | Herdado | Fila Global FIFO | — |
| **Exportar Excel / PNG** | Excel | — | Excel + PNG por fábrica | Excel | — | Excel | — |
