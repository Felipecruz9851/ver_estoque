---
modulo: "service.py"
tipo: "backend"
linguagem: "python"
data_atualizacao: 2026-12-18
tags: [codigo, backend, python, service, orquestrador, regras-negocio]
---

# Módulo: service.py

**Responsabilidade:** Camada central de regras de negócio e serviços do Ver Estoque. Orquestra estados de sessão em memória, carga de snapshots, cálculo de atendimento cumulativo de estoque (modo Itens Finais MRP multinível ou modo Todas as OPs em 1 nível), enriquecimento gerencial de insumos com OPs e OCs, e consolidação de resumos por pedido e faltantes.

## Principais Funções / Métodos
* `aquecer_cache_inicial()`: Rotina segura executada no `lifespan` do servidor para pré-carregar `obter_cons_com_cache(recarregar=False)` e aquecer `_obter_fila_calculada` na fila padrão.
* `gerar_dataframe_cons(salvar_excel, forcar_oc, sincronizar_snapshot, extrair_erp)`: Carrega tabelas do snapshot local mais recente (disparando `gerar_snapshot_local()` quando `extrair_erp=True` ou quando não há snapshot em disco) e compõe a base unificada de consumo, protegida por `_cons_load_lock` (anti-stampede) e Stale-While-Revalidate (`_agendar_refresh_oc_background()` com `_bg_refresh_lock` quando o cache de OC vence em consultas normais). Valida o arquivo sidecar `_cons_calculado.meta.json` contra `_CONS_CACHE_RULES` (`{"version": 3, "locais_estoque_desconsiderados": ["TERCEIROS"]}`) antes de aceitar `_cons_calculado.parquet` (propagando também `Data Entrega` e `raiz_Data Entrega`), recalculando a base quando ausente ou divergente e persistindo o sidecar após a gravação.
* `executar_atualizacao_completa(forcar_oc, aquecer_fila, usuario, senha, origem)` / `obter_atualizador()` / `iniciar_atualizacao_automatica()` / `parar_atualizacao_automatica()` / `obter_status_atualizacao()` / `disparar_atualizacao_completa(...)` / `sincronizar_base_snapshots(...)`: Orquestram a extração local do ERP (`gerar_snapshot_local()` fora de `_cons_load_lock`), a troca atômica de caches em memória, a atualização de OCs abertas e Tecidos CST, a invalidação de sessões e o pré-aquecimento da fila padrão a cada 30 minutos via `[[Atualizacao_Automatica_30min]]`.
* `_construir_mapas_enriquecimento(df_dfs, df_consumo, forcar_oc)`: Indexa dados de estoque e ordens de produção (datas de abertura/entrega, `data_abertura_sort`, saldo da OP, fábrica) priorizando OPs no ano `2030`, identifica em `apoio_compras` itens com `OC > 0` para fallback em `/sup/vidrosoc.php` quando `forcar_oc=True`, e indexa OCs da Intranet (`/sup/oc_atrasadas-lgx.php`), preservando os caches `.pkl` locais em caso de falha. No tratamento do `estoque`, mantém `df_est_clean` completo para extrair metadados do item (`baixa_map`, `local_prod_map`, `fabrica_item_map`, `desc_item_map`) e aplica `filtrar_estoque_valido(df_est_clean)` exclusivamente sobre `df_est_saldo` ao calcular `estoque_map` (excluindo saldos de locais como `TERCEIROS`).
* `obter_info_carregamento()` / `gerar_dataframe_cons()` / `obter_cons_com_cache()`: Exponibilizam `data_carga`, `data_carregamento`, `data_oc` e `snapshot`, além de disparar auto-sync das OCs em background (SWR) ou síncrono quando `recarregar=True`/`forcar_oc=True`.
* `_calcular_saldos_ops_abertura_d1(comp_item, data_corte_iso)`: Soma o saldo das OPs abertas do componente (`Tipo == 'P'`) segmentado pelo corte `hoje + 1` (`op_saldo_ate_d1` para abertura `<= hoje+1` exceto ano `2030`, e `op_saldo_apos_d1` para abertura `> hoje+1` ou ano `2030`, pois OPs em `2030` são prioritárias no consumo porém ainda não entraram em produção por pendência de componentes).
* `_normalizar_escopo_abatimento()` / `_normalizar_filtro_2030()` / `_normalizar_tipo_data()` / `_extrair_filtros_escopo_abatimento()` / `_aplicar_filtro_escopo_filas()`: Implementam o modo `escopo_abatimento` (`"global"` vs `"filtrado"`), normalizam `filtro_2030` (`"todos"`, `"incluir_fora_periodo"`, `"excluir_2030"`, `"apenas_2030"`) e `tipo_data` (`"abertura_op"`, `"entrega_op"`, `"entrega_pedido"`), permitindo restringir a fila pré-MRP aos filtros ativos (local, pedido, código, datas, regra 2030, simulados e colunas pré-MRP) sem zerar o estoque físico inicial da linha.
* `obter_familias_componentes_3(session_id)` / `obter_locais_componentes_p(session_id)`: Extraem e cacheiam (`_cache_familias_3` e `_cache_locais_componentes_p`, invalidados em `gerar_dataframe_cons`) respectivamente as famílias de componentes iniciados em `3` e os locais de produção de componentes produzidos (`Tipo == 'P'`) resolvidos via `_resolver_local_prod_componente`.
* `_calcular_fila_todas_ops(df, b_norm, t_norm, fam_set, filtros_escopo, locais_comp_set)`: Executa o abatimento cumulativo FIFO vetorizado em 1 nível por OP (`Ordem Cons`), listando todas as OPs abertas (itens com e sem item pai, expondo `ordem_op`, `eh_raiz`, `item_final_pai`, `fabrica_pai`) sem dupla contagem de estoque, herdando `raiz_Entrega Pedido` em sub-OPs vinculadas a pedidos reais (`_ped_op_str != ""`) quando `Entrega Pedido` vier nulo e respeitando `filtros_escopo`, `fam_set` e `locais_comp_set` (união OR quando ambos ativos).
* `_obter_fila_calculada(baixa_filtro, tipo_filtro, familias_filtro, locais_componente_filtro, ..., todas_ops, session_id, escopo_abatimento, filtros_escopo)`: Opera com cache MRP em 2 camadas (`cache_mrp_base` pré-`Baixa`/`Tipo` com `fam_tuple` e `locais_comp_tuple` + `cache_filas` via `_aplicar_camada2_fila`, omitindo ordens com `total_componentes == 0` quando `fam_set` ou `locais_comp_set` está ativo), caches globais compartilhados (`_global_cache_*` sob `_global_cache_lock`) para sessões sem simulação ativa, iteração otimizada por tuplas e listas colunares no loop MRP (mantendo abatimento e propagação multinível de nós `Tipo == 'P'` fora do filtro quando há `fam_set` ou `locais_comp_set`), posicionando OPs `2030` no topo (`_prioridade_2030 = 0`).
* `_filtrar_itens_finais_base(itens_full, filtros)`: Aplica filtros de local, pedido, código (incluindo `ordem_op`), simulados e janela estrita de datas (`abertura_op`, `entrega_op` ou `entrega_pedido`), tratando OPs em `2030` conforme `filtro_2030` (`"todos"` respeita estritamente o período; `"incluir_fora_periodo"` preserva `2030` fora do intervalo; `"excluir_2030"` oculta `2030`; `"apenas_2030"` restringe a `2030` dentro do período).
* `analisar_itens_finais(filtros, page, page_size, session_id, ...)`: Usa `cache_view_itens` (chaveada também por `locais_componente`) para paginação rápida (`iloc[start:end]` em `page > 0` omitindo listas auxiliares repetidas, e retornando `locais_componentes_p` junto a `divisao_fabricas` e `familias_componentes_3` em `page == 0`), calcula métricas consolidadas incluindo `saldo_disponiveis` e `saldo_com_falta` além das contagens de ordens, construção de payload via arrays/`zip` (incluindo `data_entrega_op`), `todas_ops` e `escopo_abatimento`, retornando também `data_oc`.
* `obter_resumo_faltantes(filtros, session_id, recarregar, forcar_oc)`: Consolida os insumos faltantes nas visões `por_insumo` (Produzidos P / Comprados C) e `por_item_pedido` (retornando `grupos_produzidos: []` e `grupos_comprados: []` com `totais` calculados diretamente em `comp`), respeitando `todas_ops` e `escopo_abatimento`, além de suportar recarga forçada de snapshot/OC pelo botão `Atualizar`.
* `exportar_resumo_faltantes_excel(filtros, session_id)`: Gera `.xlsx` com abas `Produzidos (P)`/`Comprados (C)` ou `Por Local e Item-Pedido`.
* `_enriquecer_insumo_gerencial(...)` e `_organizar_insumos_gerencial(...)`: Enriquecem e agrupam insumos com datas/saldos de OPs (`Tipo == 'P'`) e OCs da Intranet para `Tipo in ('C', 'F')` (incluindo exibição conjunta com badges CST no frontend).
* `obter_detalhes_item_final(...)` / `obter_resumo_pedido(...)`: Aceitam `escopo_abatimento` e `filtros_escopo` para refletir o saldo exato da fila global ou filtrada nas telas secundárias.
* `obter_opcoes_filtros_faltantes(session_id)`: Retorna todas as fábricas de Itens Finais, fábricas de Componentes Produzidos (`Tipo == 'P'`) e prazos de expedição disponíveis para o menu de filtros.
* `obter_matriz_faltantes_producao(filtros, session_id, slim=False)`: Calcula a Matriz Pivot de componentes produzidos faltantes agrupada por Local de Produção do Item Pai × Local de Produção do Componente × Prazo de Expedição (baseado no Representante via `settings.prazo_por_representante`), suportando `tipo_data` (`"entrega_pedido"` padrão, `"abertura_op"` ou `"entrega_op"`), memoização local `saldos_d1_cache`, consolidação enxuta por `(fabrica_componente, item)` quando `slim=True` (via RPC `/call/`), e invalidação de cache por data de corte (`hoje + 1`).
* `exportar_matriz_faltantes_excel(filtros, session_id)`: Exporta a Matriz Pivot de componentes produzidos faltantes para arquivo `.xlsx`, incluindo as colunas `Saldo da ops do item com abertura menor ou igual a hoje+1` e `Saldo das OPs com abertura maior que hoje+1`.
* `simular_pedidos(...)`: Consulta estruturas e saldos via Intranet para injetar novos pedidos na fila cumulativa da sessão do usuário.
* `exportar_analise_excel(...)`: Gera arquivo `.xlsx` completo com formatação executiva na pasta de exportações.
* `obter_manutencao_ordens(...)` / `obter_detalhe_manutencao_ordem(...)` / `exportar_manutencao_ordens_excel(...)` / `obter_regras_prazos_producao(...)`: Orquestram e cacheiam (`_global_cache_manutencao_ordens` e `_cache_raw_dfs`) a avaliação multinível de manutenção de ordens de componentes (`[[Manutencao_Ordens_Componentes]]`) considerando `[[Comportamento_Fabricas]]`, o drill-down em árvore, a tabela de prazos/pendências (`[[Prazos_Producao_Por_Fabrica]]`) e a exportação Excel com 2 abas (`Manutencao_Ordens` e `Detalhamento_Fatias`).
* `obter_configuracao_fabricas(...)` / `salvar_configuracao_fabricas(...)` / `restaurar_configuracao_fabricas_padrao(...)` / `_invalidar_cache_manutencao()`: Consultam, validam e persistem as regras por fábrica via `[[Comportamento_Fabricas]]`, invalidando `_global_cache_manutencao_ordens` após mutações.

## Dependências (Grafo)
**⬅️ Quem chama este módulo (Entrada):**
* [[API_FastAPI_Main]]

**➡️ Quem este módulo chama (Saída/Uso):**
* [[Calculo_Fila_Atendimento_Estoque]]
* [[Expansao_Estrutura_Grafo_BFS]]
* [[Tratamento_Itens_Fantasma]]
* [[Calculo_Saldo_OC_Ate_Abertura]]
* [[Calculo_Dias_Uteis_Feriados]]
* [[Scraper_Intranet_PCP]]
* [[Gerenciador_Snapshots]]
* [[Atualizacao_Automatica_30min]]
* [[Gerenciamento_Sessao_Memoria]]
* [[Configuracao_Settings]]
* [[Manutencao_Ordens_Componentes]]
* [[Comportamento_Fabricas]]
* [[Prazos_Producao_Por_Fabrica]]
* **Bibliotecas Externas:** `polars`, `pandas`, `openpyxl`, `numpy`.
