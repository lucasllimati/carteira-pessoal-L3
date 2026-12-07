# carteira.adapters: integrações e persistência

Implementações concretas das portas definidas no domínio. É o único lugar com I/O (banco, rede, arquivos).

| Item | Para que serve |
| --- | --- |
| `connectors` | Leitores de arquivos: modelo CSV, Excel de Negociação e de Movimentação da B3, nota de corretagem SINACOR em PDF, OFX e planilha de cartão ([README](connectors/README.md)). Próximos: notas de empréstimo (aluguel), extrato Nomad, Pluggy (opt-in). |
| `market_data` | Provedores de mercado: cotações pelo Yahoo Finance, opt-in ([README](market_data/README.md)). Próximos: proventos, Tesouro Transparente, BCB (SGS e PTAX). |
| `postgres_backup.py` | I/O do backup, sempre por `docker` (sem shell, com prazo; usuário, banco e container validados): `latest` (data do backup mais recente na pasta), `compose_container` (serviço `db`), `dump` (`pg_dump` custom dentro do container), `write` (grava o arquivo já cifrado por temporário + rename e apaga temporários antigos), `prune` (retenção; nunca apaga o recém-gravado, datas no futuro, links ou outros arquivos; falha ao apagar vira aviso), `restore_check` (container **descartável sem rede**, `pg_restore` por stdin, contagem fixa das tabelas principais e da migração, container sempre apagado) e `restore` (por stdin no banco do app, só se ele não tiver tabelas). Erros sem repetir a saída do banco. |

Planejado: `persistence` (modelos SQLAlchemy, repositórios sempre filtrando por `user_id`, migrações Alembic), que depende do PostgreSQL (Docker).

Para criar um conector, use a skill `new-connector`. Regras: `.claude/rules/pipelines.md` e `.claude/rules/security.md`.
