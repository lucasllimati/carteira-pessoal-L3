# carteira.adapters: integrações e persistência

Implementações concretas das portas definidas no domínio. É o único lugar com I/O (banco, rede, arquivos).

Ainda sem módulos. Planejados:

| Subpasta | Conteúdo |
|---|---|
| `persistence` | Modelos SQLAlchemy, repositórios (sempre filtrando por `user_id`), migrações Alembic |
| `connectors` | Importadores: Excel da Área do Investidor B3, notas SINACOR (XP, Rico, Nubank), template próprio (Nomad e outros), OFX, Pluggy (opt-in) |
| `market_data` | brapi, Yahoo/yfinance, Tesouro Transparente, BCB (SGS e PTAX) |

Para criar um conector, use a skill `new-connector`. Regras: `.claude/rules/pipelines.md` e `.claude/rules/security.md`.
