---
script: "sincronizar_snapshots_remotos"
tipo: "automacao"
linguagem: "python"
gatilho: "descontinuado"
data_atualizacao: 2026-12-18
tags: [automacao, legado, historico, sync, snapshots]
---

# Automação (Legada): Sincronizacao_Remota_Snapshots

> [!NOTE] Substituído em 2026-12-18
> A dependência externa do servidor `http://366n:8001/api/snapshots` (do projeto `Analise_compras`) foi **descontinuada**. A geração de snapshots agora ocorre de forma autônoma e local dentro do próprio `Ver_estoque` via `[[Extrator_ERP_Local]]` e `[[Atualizacao_Automatica_30min]]`.

## Referência Atual
* Extração direta do ERP PCP: `[[Extrator_ERP_Local]]` (`./backend/extrator.py`)
* Recarregamento automático a cada 30 minutos: `[[Atualizacao_Automatica_30min]]` (`./backend/atualizador.py`)
* Persistência atômica Parquet: `[[Gerenciador_Snapshots]]` (`./backend/snapshots.py`)
