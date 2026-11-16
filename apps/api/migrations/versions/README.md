# apps/api/migrations/versions: histórico do schema

| Arquivo | Revisão | O que faz |
|---|---|---|
| `20261116_0001_create_users_sessions_imports_trades.py` | `0001` | Cria `users`, `sessions`, `imports` e `trades` com chaves, índices por `user_id`, `UNIQUE (user_id, dedupe_key)`, `UNIQUE (user_id, file_sha256)` e checks de valores. |

Ao criar uma migração, adicione a linha aqui e atualize `docs/architecture/modelo-de-dados.md`.
