# carteira.adapters.persistence: PostgreSQL

| Arquivo | Para que serve |
|---|---|
| `db.py` | `Base` com convenção de nomes (`ix_`, `uq_`, `ck_`, `fk_`, `pk_`), `database_url(settings)` (postgresql+psycopg), `make_engine` (com `hide_parameters`: valores nunca aparecem em erro/log; `connect_timeout` de 5 s para banco parado falhar rápido; `localhost` vira `127.0.0.1` para não pendurar tentando IPv6), `make_session_factory` e `transaction()` (commit no fim, rollback em erro). |
| `models.py` | Tabelas `users`, `sessions`, `imports` e `trades` (dicionário em [docs/architecture/modelo-de-dados.md](../../../../../../docs/architecture/modelo-de-dados.md)). |
| `repositories.py` | `UserRepository`, `SessionRepository` e `LedgerRepository`. **Toda consulta a dado de usuário recebe e filtra por `user_id`**. `add_trades` usa `INSERT ... ON CONFLICT DO NOTHING` em `(user_id, dedupe_key)` em lotes de 1.000 (limite de parâmetros do Postgres), então reinserir é inofensivo. `lock_user` (advisory lock por usuário) serializa importações e exclusões concorrentes. `UserRepository.add` usa savepoint: e-mail duplicado em corrida vira "e-mail em uso", não erro 500. Para a LGPD: `UserRepository.delete` (cascade apaga o resto), `SessionRepository.list_active` / `remove_all_except` e `LedgerRepository.list_trade_rows` (linhas com id e importação, base da exportação). |

## Regras

- Valores em `NUMERIC` (quantidade 28,10; preço 20,8; custos 20,2), nunca float.
- Instantes em `TIMESTAMPTZ`; datas de negócio em `DATE`.
- Mudou um modelo? Gere a migração com a skill `migration` e atualize o dicionário com `data-doc`.
- Apagar o usuário apaga sessões, importações e lançamentos (`ON DELETE CASCADE`), base para o "apagar meus dados" da LGPD.
