---
modulo: "Manutencao_Ordens_Componentes"
tipo: "dominio"
data_atualizacao: 2026-12-07
tags: [regras-negocio, manutencao-ordens, componentes, arvore, fifo, desdobramento]
---

# Regra: Manutencao_Ordens_Componentes

**Contexto:** Motor de domínio puro implementado em `./backend/manutencao_ordens.py` para avaliar, ordem a ordem, se as OPs das fábricas de componentes podem ter sua data de entrega postergada, mantida, se estão críticas (`CRITICA`) ou sem demanda ativa (`SEM_DEMANDA`), propagando datas limites teóricas top-down ao longo de toda a árvore multinível de estruturas (`cons` `Tipo == 'P'`).

## Regras de Cálculo

1. **Âncora Raiz (Nível 0 — Item Final):**
   - **Com `Entrega Pedido`:** `D_pronto = subtrair_dias_uteis(Entrega Pedido, prazo_expedicao + MARGEM_EXPEDICAO_DIAS)`, utilizando `settings.prazo_por_representante` e `MARGEM_EXPEDICAO_DIAS = 1`.
   - **Sem `Entrega Pedido` (`Pedido` 0/100/1000):** utiliza a `Data Entrega` da própria OP raiz como `D_pronto` sem subtrair expedição (`origem_ancora = "lote_estoque"`).
   - **Data `2030`:** OP raiz em `2030` gera necessidade urgente com limite `hoje` (`origem_2030 = True`); se apenas o elo intermediário `P` estiver em `2030` enquanto a raiz possuir data comercial real, preserva-se `min(hoje, subtrair_du(data_alvo_pai, LT_P))` para não ocultar atrasos teóricos anteriores a `hoje`.
2. **Independência por Nível (Top-Down DAG):**
   - Ordenação topológica via algoritmo de Kahn (`item_pai -> item_filho`, com proteção contra ciclos).
   - A necessidade gerada por uma OP consumidora `P` usa exclusivamente sua `data_alvo_pronto` teórica menos `LT(fabrica_P, item_P)` obtido de `[[Prazos_Producao_Por_Fabrica]]` (`./backend/prazos_producao.py`), ignorando a `Data Entrega` real intermediária.
3. **Estoque Físico, Alocação FIFO e Desdobramento:**
   - O estoque físico válido (Situação L sem `TERCEIROS` via `filtrar_estoque_valido`) abate primeiro as necessidades em ordem FIFO.
   - O saldo descoberto é alocado às OPs produtoras com prioridade para match exato de `Pedido > 0` (Pass 1), seguido de fila FIFO (Pass 2).
   - Fatias distintas de uma OP intermediária propagam necessidades proporcionais para seus subcomponentes, expondo `qtd_critica`, `qtd_postergavel`, `qtd_sem_demanda`, `proxima_data_fatia` e `pode_desdobrar`.
4. **Classificação e Piso em Hoje:**
   - `data_sugerida = max(data_limite_teorica, hoje)`.
   - `SEM_DEMANDA`: sem fatias ativas (coberta por estoque ou sem consumidor).
   - `PRIORIDADE_2030`: OP do próprio componente em `2030` com demanda ativa (ignora data `2030` atual, exibindo `data_sugerida`).
   - Base efetiva de comparação e variação: `dt_base_atual = max(entrega_atual, hoje)` contra `data_limite_teorica` (`variacao_du = contar_du(dt_base_atual, data_limite_teorica)`).
   - `CRITICA`: consumidor `2030` na cadeia (`origem_2030_cadeia = True`, nunca `PODE_POSTERGAR` e `variacao_du <= 0`), OU `data_limite_teorica < dt_base_atual`, OU OP em atraso com `data_limite_teorica == hoje`.
   - `PODE_POSTERGAR`: apenas quando `data_limite_teorica > dt_base_atual` (logo `variacao_du > 0`) e sem `2030` na cadeia.
   - `MANTER`: `entrega_atual == data_limite_teorica >= hoje` sem `2030` na cadeia (`variacao_du == 0`).
   - Propaga `cadeia_tem_prazo_pendente = True` quando qualquer elo utiliza subgrupo pendente de `[[Pendencias_Prazos_Producao]]`.

## Dependências

- **➡️ Consome:** `[[Prazos_Producao_Por_Fabrica]]`, `[[Calculo_Dias_Uteis_Feriados]]`, `[[Configuracao_Settings]]`, `[[Calculo_Fila_Atendimento_Estoque]]`.
- **⬅️ Consumido por:** `[[Servico_Orquestrador_Service]]`, `[[Tela_Manutencao_Ordens]]`.
