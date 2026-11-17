# apps/api/migrations/versions: histórico do schema

| Arquivo | Revisão | O que faz |
|---|---|---|
| `20261116_0001_create_users_sessions_imports_trades.py` | `0001` | Cria `users`, `sessions`, `imports` e `trades` com chaves, índices por `user_id`, `UNIQUE (user_id, dedupe_key)`, `UNIQUE (user_id, file_sha256)` e checks de valores. |
| `20261116_0002_create_assets_targets_income_audit.py` | `0002` | Cria `user_asset_classes` (classe escolhida por ativo, PK usuário+ticker), `allocation_targets` (PK usuário+moeda+classe, meta entre 0 e 100), `income_events` (proventos; `UNIQUE (user_id, dedupe_key)`, índices por usuário e data de pagamento e por `import_id`, checks de valor, tipo, moeda e data com; importação apagada → proventos dela apagados) e `audit_events` (índice por usuário e data). Todas com FK para `users` em cascata. |

Ao criar uma migração, adicione a linha aqui e atualize `docs/architecture/modelo-de-dados.md`.
