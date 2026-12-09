---
modulo: "Manutencao_Ordens_Componentes"
tipo: "dominio"
data_atualizacao: 2026-12-09
tags: [regras-negocio, manutencao-ordens, componentes, arvore, fifo, desdobramento]
---

# Regra: Manutencao_Ordens_Componentes

**Contexto:** Motor de domínio puro implementado em `./backend/manutencao_ordens.py` para avaliar, ordem a ordem, se as OPs das fábricas de componentes podem ter sua data de entrega postergada, mantida, se estão críticas (`CRITICA`) ou sem demanda ativa (`SEM_DEMANDA`), propagando datas limites teóricas top-down ao longo de toda a árvore multinível de estruturas (`cons` `Tipo == 'P'`), descontando estoque físico válido (Situação L sem TERCEIROS) em FIFO e respeitando o comportamento sequencial/paralelo e `2030` configurado por fábrica em `[[Comportamento_Fabricas]]`.

## Regras de Cálculo

1. **Âncora Raiz (Nível 0 — Item Final):**
   - **Com `Entrega Pedido`:** `D_pronto = subtrair_dias_uteis(Entrega Pedido, prazo_expedicao + MARGEM_EXPEDICAO_DIAS)`, utilizando `settings.prazo_por_representante` e `MARGEM_EXPEDICAO_DIAS = 1`.
   - **Sem `Entrega Pedido` (`Pedido` 0/100/1000):** utiliza a `Data Entrega` da própria OP raiz como `D_pronto` sem subtrair expedição (`origem_ancora = "lote_estoque"`).
   - **Abertura Teórica & Atraso da Raiz:** calcula `data_abertura_alvo = subtrair_du(D_pronto, LT_raiz)` e define `raiz_atrasada = True` quando a raiz está em `2030`, `Data Entrega < Hoje` ou `D_pronto < Hoje`.
   - **Data `2030`:** OP raiz em `2030` gera necessidade urgente com limite `hoje` (`origem_2030 = True`); se apenas o elo intermediário `P` estiver em `2030` enquanto a raiz possuir data comercial real e o comportamento da fábrica for `"prioridade_urgente"` (ou a raiz estiver atrasada), preserva-se `min(hoje, abertura_teorica_pai)` para não ocultar atrasos teóricos anteriores a `hoje`.
2. **Comportamento por Fábrica (Sequencial vs. Paralela e Regra 2030):**
   - **Regra `2030` (`adotar_abertura_pai`):** quando a OP intermediária está em `2030`, sua fábrica usa `comportamento_2030 = "adotar_abertura_pai"`, `not raiz_atrasada` e `not origem_2030`, ela adota `ab_teor_pai` como data efetiva, **não** propaga `origem_2030` para seus subcomponentes e é classificada normalmente (`PODE_POSTERGAR` / `MANTER` / `CRITICA`) em vez de `PRIORIDADE_2030`.
   - **Programação Paralela (`eh_paralela_para`):** alinha a abertura teórica do componente com a abertura efetiva do pai sem ultrapassar o término do pai (`dt_ab_filho = min(ab_efetiva_pai, limite_fim_pai - LT_filho)` e `dt_alvo_filho = min(limite_fim_pai, dt_ab_filho + LT_filho)`), aplicando `offset_dias_uteis`.
   - **Programação Sequencial (padrão):** o componente precisa ficar pronto antes da abertura do pai (`dt_alvo_filho = ab_efetiva_pai` ajustado por `offset_dias_uteis`).
3. **Independência por Nível (Top-Down DAG):**
   - Ordenação topológica via algoritmo de Kahn (`item_pai -> item_filho`, com proteção contra ciclos).
   - A necessidade gerada por uma OP consumidora `P` usa exclusivamente sua `data_alvo_pronto` / `data_abertura_alvo` teórica e `LT(fabrica_P, item_P)` obtido de `[[Prazos_Producao_Por_Fabrica]]` (`./backend/prazos_producao.py`), ignorando a `Data Entrega` real intermediária.
4. **Estoque Físico, Alocação FIFO e Desdobramento:**
   - O estoque físico válido (Situação L sem `TERCEIROS` via `filtrar_estoque_valido`) abate primeiro as necessidades em ordem FIFO.
   - O saldo descoberto é alocado às OPs produtoras com prioridade para match exato de `Pedido > 0` (Pass 1), seguido de fila FIFO (Pass 2). Fábricas com `comportamento_2030 == "adotar_abertura_pai"` priorizam OPs com data real antes das OPs em `2030` na alocação.
   - Fatias distintas de uma OP intermediária propagam necessidades proporcionais para seus subcomponentes, expondo `qtd_critica`, `qtd_postergavel`, `qtd_sem_demanda`, `proxima_data_fatia` e `pode_desdobrar`.
5. **Classificação e Piso em Hoje:**
   - `data_sugerida = max(data_limite_teorica, hoje)` e `data_abertura_sugerida = max(data_abertura_alvo, hoje)`.
   - `SEM_DEMANDA`: sem fatias ativas (coberta por estoque ou sem consumidor).
   - `PRIORIDADE_2030`: OP do próprio componente em `2030` com demanda ativa quando não aplicável `adotar_abertura_pai` (ex.: fábrica configurada como urgente ou item final atrasado/`2030`).
   - Quando `adota_2030_como_normal` é verdadeiro, compara-se `dt_base_atual = max(somar_du(data_abertura_sugerida, LT_proprio), hoje)` contra `data_limite_teorica` (classificando `CRITICA` caso `abertura_teorica < hoje` e `PODE_POSTERGAR`/`MANTER` nos demais casos).
   - Caso contrário, base efetiva de comparação e variação: `dt_base_atual = max(entrega_atual, hoje)` contra `data_limite_teorica` (`variacao_du = contar_du(dt_base_atual, data_limite_teorica)`).
   - `CRITICA`: consumidor `2030` urgente na cadeia (`origem_2030_cadeia = True`, nunca `PODE_POSTERGAR` e `variacao_du <= 0`), OU `data_limite_teorica < dt_base_atual`, OU OP em atraso com `data_limite_teorica == hoje`.
   - `PODE_POSTERGAR`: apenas quando `data_limite_teorica > dt_base_atual` (logo `variacao_du > 0`) e sem `2030` urgente na cadeia.
   - `MANTER`: `entrega_atual == data_limite_teorica >= hoje` sem `2030` urgente na cadeia (`variacao_du == 0`).
   - Propaga `cadeia_tem_prazo_pendente = True` quando qualquer elo utiliza subgrupo pendente de `[[Pendencias_Prazos_Producao]]`.
6. **Métricas de Quantidade, Saldo por Cenário e Filtros de Período:**
   - `filtrar_e_paginar_manutencao` acumula em passagem única sobre o recorte filtrado tanto as contagens (`total_*`) quanto os somatórios de saldo (`saldo_avaliadas`, `saldo_em_atraso`, `saldo_pode_postergar`, `saldo_atrasadas_postergaveis`, `saldo_criticas`, `saldo_manter`, `saldo_sem_demanda`, `saldo_prioridade_2030`, `saldo_desdobramento`, `saldo_prazo_pendente`), arredondados em 2 casas decimais.
   - Os filtros de período e `2030` seguem os mesmos critérios das demais telas: `abertura_op` (`data_abertura_iso`), `entrega_op` / `entrega_atual` (`data_entrega_atual_iso`), `entrega_pedido` / `entrega_pedido_raiz` (`gargalo.raiz_entrega_pedido` com fallback para `entrega_pedido_iso` da própria OP) e `data_sugerida` (`data_sugerida_iso`), com janela estrita por padrão e opção explícita `incluir_fora_periodo` em `filtro_2030`.

## Dependências

- **➡️ Consome:** `[[Comportamento_Fabricas]]`, `[[Prazos_Producao_Por_Fabrica]]`, `[[Calculo_Dias_Uteis_Feriados]]`, `[[Configuracao_Settings]]`, `[[Calculo_Fila_Atendimento_Estoque]]`.
- **⬅️ Consumido por:** `[[Servico_Orquestrador_Service]]`, `[[Tela_Manutencao_Ordens]]`.
