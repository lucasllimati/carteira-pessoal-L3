# repositories: um arquivo por área

Quem usa importa de `carteira.adapters.persistence.repositories`. **Toda consulta a dado de usuário recebe `user_id` e filtra por ele** (regra `sql.md`); a de carteira também filtra por ela.

| Arquivo | O que tem |
| --- | --- |
| `__init__.py` | Junta e exporta todos. |
| `assets.py` | Ativos: cadastro, códigos antigos, grupos, ajustes e lista de acompanhamento.  `watched`: os códigos que a pessoa acompanha, com a moeda. |
| `base.py` | O que os repositórios dividem: filtro por pessoa e carteira, tamanhos de lote e conversões. |
| `events.py` | Eventos da B3 e direitos de subscrição. |
| `holdings.py` | Renda fixa e outros investimentos. |
| `income.py` | Proventos, estimados e anunciados. |
| `ledger.py` | Ledger da carteira: compras, vendas, importações e conferências. |
| `market.py` | Índices e histórico de preços (sem dado de pessoa). |
| `notes.py` | Notas de corretagem e aluguel. |
| `planning.py` | Metas, plano de aporte, limites, lembretes e reserva. |
| `tax.py` | DARF e prejuízo de partida. |
| `users.py` | Pessoas, sessões, redefinição de senha, convites, duas etapas e auditoria. |
