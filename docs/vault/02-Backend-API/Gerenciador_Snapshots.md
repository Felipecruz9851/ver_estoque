---
modulo: "snapshots.py"
tipo: "backend"
linguagem: "python"
data_atualizacao: 2026-12-18
tags: [codigo, backend, python, snapshots, parquet, extracao-local]
---

# Módulo: snapshots.py

**Responsabilidade:** Gerenciador de ciclo de vida, localização, geração local autônoma (via `[[Extrator_ERP_Local]]`) e leitura colunar de snapshots Parquet particionados (`ordens.parquet`, `cons.parquet`, `estoque.parquet`, `apoio_compras.parquet` e `_sync_meta.json`). A dependência externa do servidor `366n:8001` e o formato legado `.pkl` foram descontinuados.

## Principais Funções / Métodos
* `salvar_snapshot_parquet(dfs, nome_snapshot, snapshot_dir, duracao_extracao_seg, origem, limpar_desnecessarios)`: Persiste as tabelas em formato Parquet (compressão Zstandard) com **escrita atômica em 2 fases** (`_<tabela>.parquet.tmp` validado via `pl.read_parquet(..., n_rows=1)` antes de `os.replace`), preservando o snapshot anterior em caso de erro e gravando `_sync_meta.json`.
* `gerar_snapshot_local(usuario, senha, nome_snapshot, max_workers, limpar_desnecessarios)`: Executa `extrator.extrair_dados_erp()` e grava o snapshot localmente em `./backend/data/snapshots/`.
* `limpar_arquivos_desnecessarios(snapshot_dir)`: Purga arquivos `.pkl` legados e tabelas Parquet não consumidas no cálculo, mantendo apenas `ordens`, `cons`, `estoque`, `apoio_compras`, `_sync_meta.json` e caches internos `_cons_*`.
* `listar_snapshots()`: Varre a pasta local de dados retornando apenas pastas Parquet íntegras contendo todas as tabelas essenciais, ordenadas por data de modificação.
* `localizar_snapshot(nome, tentar_gerar, tentar_sync)`: Resolve o diretório do snapshot ativo com geração local automática de fallback caso não exista snapshot em disco.
* `carregar_snapshot(path)`: Efetua a carga das tabelas necessárias diretamente via Polars colunar para Pandas.

## Dependências (Grafo)
**⬅️ Quem chama este módulo (Entrada):**
* [[API_FastAPI_Main]]
* [[Servico_Orquestrador_Service]]
* [[Atualizacao_Automatica_30min]]

**➡️ Quem este módulo chama (Saída/Uso):**
* [[Extrator_ERP_Local]]
* [[Snapshots_Parquet_Estoque]]
* [[Configuracao_Settings]]
* **Bibliotecas Externas:** `polars`, `pandas`, `json`, `os`, `time`.
