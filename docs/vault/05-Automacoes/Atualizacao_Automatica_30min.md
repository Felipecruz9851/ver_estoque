---
script: "atualizador.py"
tipo: "automacao"
linguagem: "python"
gatilho: "timer_30min"
data_atualizacao: 2026-12-18
tags: [automacao, script, python, scheduler, auto-refresh, 30min, extracao]
---

# Automação: Atualizacao_Automatica_30min

**Objetivo:** Executar periodicamente (a cada **30 minutos**, configurável via `VER_ESTOQUE_AUTO_REFRESH_INTERVAL`) a extração local completa do ERP PCP (`[[Extrator_ERP_Local]]`) e o recarregamento integral em memória de snapshots, `calc_data`, OCs abertas, Tecidos Customizados e caches da fila MRP (`[[Servico_Orquestrador_Service]]`).

## Como é Executado (Gatilho)
* Iniciado automaticamente no `lifespan` do FastAPI (`[[API_FastAPI_Main]]`) quando `settings.AUTO_REFRESH_ENABLED=True`, e encerrado graciosamente no shutdown via `parar_atualizacao_automatica()`.
* Também pode ser disparado sob demanda via REST (`POST /ver_estoque/api/atualizacao/executar`) ou RPC (`executar_atualizacao_completa`), com telemetria em `GET /ver_estoque/api/atualizacao/status`.

## Fluxo e Garantias Operacionais
1. **Espera inicial inteligente (`_calcular_espera_inicial`):** Avalia a idade do snapshot local mais recente em `./backend/data/snapshots/`; se já tiver 30+ minutos (ou não existir snapshot), agenda após `AUTO_REFRESH_STARTUP_DELAY_SECONDS` (`5s`), caso contrário aguarda o tempo restante até completar 30 minutos.
2. **Controle Single-Flight (`_execucao_lock`):** Impede execuções concorrentes entre ciclos agendados e disparos manuais.
3. **Zero Downtime:** A extração pesada no ERP e gravação atômica em 2 fases dos arquivos Parquet ocorrem fora de `_cons_load_lock`; apenas a troca do snapshot em memória e invalidação dos caches globais/sessões adquirem o lock.
4. **Resiliência a falhas:** Exceções no ciclo não encerram a thread daemon `auto-refresh-30m`; os contadores `total_falhas` e `ultimo_erro` são registrados e o snapshot anterior permanece intacto.

## Arquivos Afetados
**➡️ Modifica/Lê:** [[Extrator_ERP_Local]], [[Gerenciador_Snapshots]], [[Servico_Orquestrador_Service]], [[API_FastAPI_Main]], [[Configuracao_Settings]]
