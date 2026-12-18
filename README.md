# Ver Estoque

Projeto autônomo que analisa a disponibilidade de itens finais contra o estoque (situação L), com extração direta de snapshots Parquet a partir do ERP PCP (`http://192.168.0.6`) e atualização automática completa a cada 30 minutos.

## Uso
1. Instale as dependências: `pip install -r backend/requirements.txt`.
2. Copie `.env.example` para `.env` na raiz do projeto (ou configure variáveis de ambiente do sistema) com `VER_ESTOQUE_INTRANET_USER` e `VER_ESTOQUE_INTRANET_PASS`. O arquivo `.env` é ignorado pelo Git e nunca deve ser versionado.
3. Compile o frontend (uma vez): `cd frontend && npm install && npm run build`.
4. Execute `iniciar.bat` (ou `python backend/main.py` / `cd backend && python main.py`) e abra http://localhost:8687/ver_estoque.
   - Os snapshots Parquet (`ordens`, `cons`, `estoque` situações `L`+`I` e `apoio_compras`) são gerados e salvos localmente em `./backend/data/snapshots/` pelo módulo `backend/extrator.py` e atualizados automaticamente em background a cada 30 minutos (`backend/atualizador.py`).
   - Também é possível gerar um snapshot manualmente via CLI: `python backend/extrator.py`.

## API
- `POST /ver_estoque/api/call/{método}` com `{"payload": {...}}`.
  - Métodos principais: `obter_estoque_itens_finais`, `obter_detalhes_item_final`, `recarregar_dados_estoque`, `sincronizar_snapshots`, `obter_status_atualizacao`, `executar_atualizacao_completa`, `exportar_analise_estoque`.
- `GET /ver_estoque/api/snapshots` lista os snapshots disponíveis.
- `POST /ver_estoque/api/snapshots/sync` dispara extração local e recarga de snapshots.
- `GET /ver_estoque/api/atualizacao/status` retorna o status e telemetria do agendador automático (30 min).
- `POST /ver_estoque/api/atualizacao/executar` dispara extração completa do ERP + recarga em memória (aceita `?background=true|false`).

## Variáveis de ambiente
`VER_ESTOQUE_PORT` (8687), `VER_ESTOQUE_HOST`, `VER_ESTOQUE_SNAPSHOTS_DIR`, `VER_ESTOQUE_DATA_DIR`, `VER_ESTOQUE_SNAPSHOT_NOME`, `VER_ESTOQUE_INTRANET_URL`, `VER_ESTOQUE_INTRANET_USER`, `VER_ESTOQUE_INTRANET_PASS`, `VER_ESTOQUE_EXTRACAO_WORKERS` (12), `VER_ESTOQUE_AUTO_REFRESH` (true), `VER_ESTOQUE_AUTO_REFRESH_INTERVAL` (1800), `VER_ESTOQUE_AUTO_REFRESH_STARTUP_DELAY` (5), `VER_ESTOQUE_AUTO_REFRESH_ON_STARTUP` (false), `FRONTEND_DIST`.
