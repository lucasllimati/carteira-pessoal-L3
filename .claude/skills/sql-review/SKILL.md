---
name: sql-review
description: Revisão de query SQL/SQLAlchemy focada em performance e correção no PostgreSQL (EXPLAIN ANALYZE, índices, joins, N+1, filtros por user_id e intervalo de datas, agregações de séries de cotação). Use quando uma query/tela estiver lenta, ao criar consulta de agregação (patrimônio, rentabilidade, proventos) ou antes de mergear SQL novo.
---

# Revisão de SQL

1. Obtenha a SQL real (para SQLAlchemy: `str(stmt.compile(dialect=postgresql.dialect()))`).
2. Rode `EXPLAIN (ANALYZE, BUFFERS)` num banco com volume sintético realista; interprete com `references/checklist.md`.
3. Verifique correção antes de performance: filtro `user_id`, limites de data, `NUMERIC` sem cast para float, NULLs em agregação.
4. Proponha a menor mudança: índice composto, reescrita com CTE/janela, materialização (snapshot diário) só se necessário.
5. Entregue: diagnóstico (1-3 linhas), mudança proposta, plano antes/depois.
