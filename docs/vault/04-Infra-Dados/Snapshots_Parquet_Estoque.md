---
modulo: "Snapshots_Parquet_Estoque"
tipo: "infra"
linguagem: "python"
data_atualizacao: 2026-12-18
tags: [codigo, infra, dados, parquet, snapshots, polars]
---

# Módulo: Snapshots_Parquet_Estoque

**Responsabilidade:** Infraestrutura de armazenamento e leitura colunar dos snapshots do ERP gerados localmente em `./backend/data/snapshots/`. Armazena exclusivamente pastas estruturadas contendo as tabelas extraídas (`ordens.parquet`, `cons.parquet`, `estoque.parquet`, `apoio_compras.parquet`) e arquivo de metadados `_sync_meta.json`. O formato monolítico Pickle (`.pkl`) foi descontinuado.

## Principais Funções / Métodos
* `salvar_snapshot_parquet(...)`: Persiste as tabelas em Zstandard (`zstd`) com troca atômica em 2 fases e validação via Polars.
* `carregar_snapshot(path)`: Efetua leitura direta ultra-rápida e vetorizada via Polars (`pl.read_parquet`) convertendo para Pandas apenas na borda do cálculo.
* `limpar_arquivos_desnecessarios(snapshot_dir)`: Remove arquivos `.pkl` legados e tabelas Parquet não consumidas pelo motor de cálculo do `Ver_estoque`.
* `_sync_meta.json`: Mantém origem (`extracao_local`), duração da extração, contagem de linhas, tamanhos e data de coleta de cada tabela.

## Dependências (Grafo)
**⬅️ Quem chama este módulo (Entrada):**
* [[Gerenciador_Snapshots]]
* [[Servico_Orquestrador_Service]]

**➡️ Quem este módulo chama (Saída/Uso):**
* Diretório local de dados `./backend/data/snapshots/`
* **Bibliotecas Externas:** `polars`, `pyarrow`.
