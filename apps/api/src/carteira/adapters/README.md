# carteira.adapters: integrações e persistência

Implementações concretas das portas definidas no domínio. É o único lugar com I/O (banco, rede, arquivos).

| Item | Para que serve |
|---|---|
| `connectors` | Leitores de arquivos que viram lançamentos: modelo CSV e Excel de Negociação da B3 ([README](connectors/README.md)). Próximos: notas SINACOR (XP, Rico, Nubank), extrato Nomad, OFX, Pluggy (opt-in). |
| `market_data` | Provedores de mercado: cotações pelo Yahoo Finance, opt-in ([README](market_data/README.md)). Próximos: proventos, Tesouro Transparente, BCB (SGS e PTAX). |
| `postgres_backup.py` | I/O do backup: `pg_dump`, `pg_restore` e `psql` rodam **dentro** do container do PostgreSQL (`docker exec`, sem shell, com prazo), então o Windows não precisa do PostgreSQL. `compose_container` acha o serviço `db`; `dump` (formato custom), `write` (cifra e grava por temporário + rename), `prune` (retenção; nunca toca outros arquivos) e `restore_check` (banco temporário `carteira_restore_check`, contagem fixa das tabelas principais e da migração, sempre apagado no fim). Erros sem repetir a saída do banco. |

Planejado: `persistence` (modelos SQLAlchemy, repositórios sempre filtrando por `user_id`, migrações Alembic), que depende do PostgreSQL (Docker).

Para criar um conector, use a skill `new-connector`. Regras: `.claude/rules/pipelines.md` e `.claude/rules/security.md`.
