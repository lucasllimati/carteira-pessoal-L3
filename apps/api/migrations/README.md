# apps/api/migrations: migrações do banco (Alembic)

| Item | Para que serve |
| --- | --- |
| `env.py` | Liga o Alembic aos modelos (`Base.metadata`). URL do banco, em ordem: passada por código (testes) → `CARTEIRA_DATABASE_URL` → `.env` do projeto. Não desliga os loggers da aplicação (mantém a redação de PII). Desliga o `statement_timeout` de 15 s da app na conexão da migração (`SET statement_timeout = 0`): índice ou backfill pode demorar mais. Fecha a engine também quando a migração recusa (ex.: downgrade que juntaria carteiras). |
| `script.py.mako` | Modelo dos arquivos de migração (tipado). |
| `versions` | Uma migração por mudança lógica ([README](versions/README.md)). |

A configuração fica em `apps/api/alembic.ini` (sem URL nem senha).

## Comandos (na raiz do repositório)

```bash
uv run alembic -c apps/api/alembic.ini upgrade head          # aplica tudo
uv run alembic -c apps/api/alembic.ini downgrade -1          # desfaz a última
uv run alembic -c apps/api/alembic.ini revision --autogenerate -m "add_x"  # nova (revise!)
```

Regras: skill `migration` (downgrade funcional, nunca editar migração já mergeada, mudança destrutiva em etapas). O teste `tests/adapters/persistence/test_migrations.py` faz downgrade e upgrade completos num PostgreSQL de teste.

## Índices em tabela grande (`CONCURRENTLY`)

Conferido em 2026-12-07: **nenhuma** migração usa `CREATE INDEX CONCURRENTLY`. Quase todos os índices nascem junto com a tabela, que está vazia. Os que entram em tabela que já existia são:

| Migração | Tabelas | O que cria |
| --- | --- | --- |
| `0009` | `trades` | índice `(user_id, ticker)` |
| `0011` | `trades`, `income_events`, `imports`, `holdings`, `holding_entries`, `corporate_events`, `allocation_targets`, `user_asset_settings` | índices por `(user_id, portfolio_id, …)`, chaves únicas por carteira e chaves primárias novas |
| `0012` | `holdings`, `imports` | chaves únicas `(portfolio_id, id)` para as FKs compostas |
| `0029` | `trades` | chave única `(portfolio_id, id)` |

Não precisa refazer. Essas migrações já rodaram, e migração mergeada não se edita. Num banco de uso familiar (milhares de linhas), o `CREATE INDEX` comum trava as gravações na tabela por milissegundos. Além disso, o `pnpm start:all` migra com a API parada.

Daqui para a frente, use `CONCURRENTLY` quando o índice for para uma tabela que já pode estar grande (`trades`, `income_events`, `finance_transactions`, `audit_events`):

- faça uma migração só para o índice, com `op.create_index(..., postgresql_concurrently=True)` dentro de `with op.get_context().autocommit_block():`, e o `drop_index` do downgrade também com `postgresql_concurrently=True`;
- para chave única, crie antes o índice único `CONCURRENTLY` e depois rode `ALTER TABLE ... ADD CONSTRAINT ... UNIQUE USING INDEX`;
- se o `CONCURRENTLY` falhar, ele deixa um índice `INVALID`. Apague esse índice antes de rodar de novo.

Regra completa: skill `migration` e `.claude/rules/sql.md`.
