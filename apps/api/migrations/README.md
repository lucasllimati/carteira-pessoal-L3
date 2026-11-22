# apps/api/migrations: migrações do banco (Alembic)

| Item | Para que serve |
|---|---|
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
