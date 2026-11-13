# carteira.adapters: integrações e persistência

Implementações concretas das portas definidas no domínio. É o único lugar com I/O (banco, rede, arquivos).

| Item | Para que serve |
|---|---|
| `connectors` | Leitores de arquivos que viram lançamentos: modelo CSV e Excel de Negociação da B3 ([README](connectors/README.md)). Próximos: notas SINACOR (XP, Rico, Nubank), extrato Nomad, OFX, Pluggy (opt-in). |
| `market_data` | Provedores de mercado: cotações pelo Yahoo Finance, opt-in ([README](market_data/README.md)). Próximos: proventos, Tesouro Transparente, BCB (SGS e PTAX). |

Planejado: `persistence` (modelos SQLAlchemy, repositórios sempre filtrando por `user_id`, migrações Alembic), que depende do PostgreSQL (Docker).

Para criar um conector, use a skill `new-connector`. Regras: `.claude/rules/pipelines.md` e `.claude/rules/security.md`.
