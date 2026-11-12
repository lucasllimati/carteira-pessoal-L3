# Checklist de performance (PostgreSQL)

- **Seq Scan** em tabela grande com filtro seletivo → índice faltando; ordem das colunas = igualdade primeiro (`user_id`), depois intervalo (`trade_date`).
- **Rows estimadas × reais** com diferença de 10×+ → `ANALYZE`, estatísticas estendidas para colunas correlacionadas.
- **Nested Loop** com muitas linhas externas → falta índice no lado interno ou join deveria ser Hash.
- **Sort/Hash em disco** (`external merge`) → reduzir colunas, filtrar antes, `work_mem` só se justificado.
- **N+1** no ORM → `selectinload`/`joinedload` ou uma query agregada.
- **Séries temporais** (cotações por ativo/dia): índice `(asset_id, date)`, sempre intervalo de datas; considerar BRIN em `date` se a tabela for append-only.
- **Patrimônio diário**: preferir snapshot materializado por (user, date) recalculado por evento a recalcular a série inteira por request.
- **Janela** (`SUM() OVER (PARTITION BY asset_id ORDER BY trade_date)`) para posição acumulada em vez de subquery correlacionada.
- **Skew**: um usuário com muito mais dados que os outros → conferir plano com o `user_id` dele, não com o médio.
- **Locks**: migrações e recomputes em lote em transações curtas; `SKIP LOCKED` em filas de jobs.
