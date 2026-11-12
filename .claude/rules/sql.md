---
paths:
  - "**/*.sql"
  - "apps/api/migrations/**"
  - "apps/api/src/carteira/adapters/persistence/**"
---

# SQL e modelo de dados

## Nomes
- `snake_case` em inglês; tabelas no plural (`transactions`, `income_events`), colunas no singular.
- PK `id UUID`; FK `<entidade>_id`; booleanos `is_`/`has_`; datas `*_date`; instantes `*_at`.
- Índices `ix_<tabela>__<colunas>`; únicos `uq_<tabela>__<colunas>`; checks `ck_<tabela>__<regra>`.

## Multiusuário
- Toda tabela com dado de usuário tem `user_id UUID NOT NULL` + FK + índice.
- Toda query de dado de usuário filtra por `user_id` (no repositório, não no endpoint).
- Tabelas de referência global (ativos, cotações, índices, PTAX) não têm `user_id`.

## Colunas obrigatórias
- `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `updated_at TIMESTAMPTZ NOT NULL`.
- Dado importado: `source`, `source_ref`, `dedupe_key` + `UNIQUE (user_id, dedupe_key)`.
- Tipos monetários conforme `.claude/rules/money-and-dates.md`.

## Consultas
- Proibido `SELECT *`; liste as colunas.
- CTEs nomeadas por intenção (`WITH settled_trades AS (...)`) em vez de subqueries aninhadas.
- Keywords em MAIÚSCULAS; uma coluna por linha em SELECT com mais de 3 colunas.
- `JOIN` explícito com `ON`; nunca join implícito por vírgula.
- Upsert com `INSERT ... ON CONFLICT (...) DO UPDATE` ou `MERGE`; nunca "delete + insert" sem transação.
- Parâmetros sempre bind (`:param`); SQL montado com f-string é proibido.

## Migrações (Alembic)
- Uma migração por mudança lógica; sempre com `downgrade` funcional.
- Nunca editar migração já mergeada; crie outra.
- Migração destrutiva (drop/rename de coluna com dado) em duas etapas: expandir → migrar dados → contrair.
- Criar índice em tabela grande com `CREATE INDEX CONCURRENTLY` (fora de transação).
