---
name: migration
description: Cria migração Alembic segura e reversível para o PostgreSQL (tabelas, colunas, índices, constraints, migração de dados). Use sempre que alterar o modelo de dados SQLAlchemy ou o schema do banco.
---

# Migração de banco

1. Altere o modelo SQLAlchemy seguindo `.claude/rules/sql.md` (nomes, `user_id`, `NUMERIC`, timestamps, `dedupe_key`).
2. Gere: `uv run alembic -c apps/api/alembic.ini revision --autogenerate -m "<verbo_objeto>"`.
3. Revise o arquivo gerado (autogenerate erra): tipos `NUMERIC` com precisão, `server_default`, nomes de constraint, índices.
4. Escreva `downgrade()` funcional; teste `upgrade → downgrade → upgrade` em teste de integração.
5. Mudança destrutiva: expand → backfill → contract em migrações separadas.
6. Tabela grande: índice `CONCURRENTLY` em migração própria com `autocommit_block()`.
7. Dado sensível novo: confira a skill `pii-handling`.
8. Atualize o dicionário de dados com a skill `data-doc`.
