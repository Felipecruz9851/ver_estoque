---
modulo: "Calculo_Fila_Atendimento_Estoque"
tipo: "dominio"
data_atualizacao: 2026-12-15
tags: [regras-negocio, calculo, parametros, estoque, fifo, atendimento, multinivel, mrp]
---

# Regra: Calculo_Fila_Atendimento_Estoque

**Contexto:** Determina o atendimento de insumos e matérias-primas na carteira de pedidos através de uma fila cronológica FIFO com avaliação hierárquica multinível top-down (MRP). O estoque físico disponível (Situação L) é consumido sequencialmente na ordem da fila; havendo saldo suficiente do semiacabado no Nível 1 para suprir a OP do item final, seus nós descendentes (Nível 2 em diante) são cortados da demanda. Componentes filhos só são ativados e demandados caso haja falta líquida do item pai produzido (Tipo 'P').

## Lógica e Parâmetros

- **Variáveis de Entrada Obrigatórias:**
  - `estoque_inicial`: Float (quantidade em unidades físicas no armazém sob Situação L).
  - `consumo`: Float (quantidade requerida do insumo pela engenharia/árvore do produto).
  - `ordem_fila`: Lista ordenada cronologicamente por data de abertura/entrega e número do pedido.
- **Condicionais Críticas:**
  - **Prioridade Máxima para OPs com Data em `2030` (Itens em Atraso):**
    - Ordens de produção com `Data de Abertura` no ano `2030` representam itens em atraso / prioridade máxima no ERP e devem ser atendidas primeiro.
    - Na ordenação global de `_obter_fila_calculada`, recebem chave prioritária (`_prioridade_2030 = 0` vs. `1`), posicionando-se no **topo da fila** antes das datas regulares (`2025/2026/2027`) para abaterem o estoque físico primeiro.
    - Nos filtros de período por `Abertura da OP`, `Entrega da OP` ou `Entrega do Pedido` (`_filtrar_itens_finais_base` e `obter_matriz_faltantes_producao`), o intervalo (`De / Até`) é **estrito por padrão** (`filtro_2030 = "todos"` / `No período`), enquanto o controle explícito **Ordens 2030** permite escolher `Sempre incluir` (`incluir_fora_periodo` — preserva OPs `2030` mesmo fora da janela de datas), `Ocultar 2030` (`excluir_2030`) ou `Apenas 2030` (`apenas_2030`, respeitando o período quando informado). Em `tipo_data = "entrega_op"`, o critério `2030` e a janela de datas avaliam `Data Entrega` da OP (`_dt_entrega_op_sort`).
    - Na agregação de saldo de OPs de componentes da Matriz de Faltas Produzidos (`_calcular_saldos_ops_abertura_d1`), OPs de `2030` são somadas na coluna `> hoje+1` (`op_saldo_apos_d1`), pois ainda não entraram em produção por estarem com componentes pendentes, mantendo-se priorizadas na fila de consumo e na escolha da OP principal do componente.
  - **Padronização Pré-Cálculo (2 Casas Decimais) e Exclusão de Estoque de Locais Desconsiderados (`TERCEIROS`):**
    - Todos os dados de entrada de estoque, ordens, saldo e consumo da estrutura são estritamente padronizados e arredondados com 2 casas decimais (`round(2)`) antes de qualquer cálculo ou merge.
    - Na consolidação de saldos físicos em `calc_data` (`./backend/calculo.py`) e no `estoque_map` de `_construir_mapas_enriquecimento` (`./backend/service.py`), a função `filtrar_estoque_valido(raw_estoque, locais_excluidos=None)` exclui registros cujo local normalizado pertença a `settings.LOCAIS_ESTOQUE_DESCONSIDERADOS` (atualmente `frozenset({"TERCEIROS"})`).
    - A normalização da coluna de local (`"Local - Sit"`, `"Local Estoque"` ou `"Local"`) remove apenas o sufixo final de situação (`r"\s*-\s*[A-Za-z]$"`), preservando integralmente locais válidos que contenham hífen no nome (ex.: `UL-ALMOX05 - L` → `UL-ALMOX05`), além de valores nulos/ausentes.
  - **Avaliação Hierárquica Top-Down (Corte de Ramo por Saldo):**
    - A avaliação inicia no **Nível 1** (filhos diretos da raiz `raiz_Item Final`).
    - Para cada componente, se `(estoque_disp_fila + 1e-6) >= consumo`:
      - Marcado como `Disponivel = True` e `Falta = 0.0`.
      - O estoque do item é abatido na fila.
      - **Corte de Ramo:** Seus componentes filhos (Níveis 2, 3...) **não são demandados** para este pedido.
    - Se `estoque_disp_fila < consumo`:
      - Marcado como `Disponivel = False` e `Falta = round(consumo - estoque_disp_fila, 2)`.
      - O estoque do item zera na fila.
      - Se o item for produzido (`Tipo == 'P'`), calcula-se o fator de necessidade proporcional `fator_filho = Falta / Consumo`, ativando os componentes filhos no nível subsequente apenas para suprir a carência líquida.
  - **Regra Exclusiva para Tecidos da Família CST:**
    - Identificados a partir da tabela `apoio_compras.parquet` (`Família == 'CST'`) sincronizada nos snapshots e complementados via `cons.parquet`.
    - **Sinalização na Descrição:** Todos os tecidos desta família recebem a sigla `[CST]` em sua denominação/descrição.
    - **Desacoplamento do Estoque Físico:** Sua disponibilidade **não é verificada no estoque físico** (`estoque.parquet`), não consumindo nem abatendo saldo da fila.
    - **Disponibilidade via Intranet PCP (`tecidos_customizados3.php`):** O tecido na linha referente a `(pedido, ordem, item, tecido)` deve retornar obrigatoriamente `TECIDO CHEGOU` na coluna `Situação`. Apenas tecidos com `TECIDO CHEGOU` são considerados disponíveis (`Disponivel = True, Falta = 0.0`). Caso contrário (ou se ausente), são considerados indisponíveis (`Disponivel = False, Falta = consumo_efetivo`).
  - **Tratamento Prévio de Fantasmas em Simulações:** Na simulação de pedidos, executa-se primeiramente `tratar_estrutura_fantasmas` (expurgando tipo 'T', promovendo os filhos e multiplicando as quantidades) antes de submeter a estrutura ao motor de atendimento.
  - **Filtros de Escopo de Componentes (`familias` e `locais_componente`):**
    - `familias` restringe a avaliação de disponibilidade aos componentes iniciados em `3` das famílias selecionadas; `locais_componente` restringe aos componentes produzidos (`Tipo == 'P'`) cuja fábrica/local resolvido pertença à lista filtrada (ex.: `CADEIRAS`).
    - Quando ambos os filtros estão ativos simultaneamente, aplica-se união (`OR`), avaliando itens `3` das famílias marcadas **ou** componentes `Tipo == 'P'` das fábricas marcadas.
    - No loop multinível padrão, peças produzidas (`Tipo == 'P'`) que não pertencem ao filtro têm seu estoque abatido normalmente e propagam `fator_filho > 0` para `proximos_pais`, garantindo alcance de subcomponentes filtrados em níveis `>= 2`.
    - Em `_aplicar_camada2_fila`, quando `familias` ou `locais_componente` estiver ativo (`filtrar_sem_componentes=True`), ordens que não consomem nenhum componente aderente ao filtro (`total_componentes == 0`) são omitidas de `itens_resumo` (tabela, KPIs e Excel), evitando que ordens `0/0` sejam contabilizadas como `100% Disponíveis`.
  - **Status do Item Final:** Um item final só tem `status = "Disponível"` se 100% dos seus componentes ativos na estrutura estiverem disponíveis na fila.
- **Saída Esperada:**
  - `saldo_disponivel`: Float (saldo remanescente na fila antes do abatimento deste consumo).
  - `falta`: Float (quantidade faltante se `consumo > saldo_disponivel`, caso contrário 0.0).
  - `disponivel`: Booleano (`True` se atendido, `False` se faltante).

## Dependências

**⬅️ Consumido por:** [[Servico_Orquestrador_Service]]
