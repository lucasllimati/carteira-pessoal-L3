# apps/api/migrations/versions: histórico do schema

| Arquivo | Revisão | O que faz |
|---|---|---|
| `20261116_0001_create_users_sessions_imports_trades.py` | `0001` | Cria `users`, `sessions`, `imports` e `trades` com chaves, índices por `user_id`, `UNIQUE (user_id, dedupe_key)`, `UNIQUE (user_id, file_sha256)` e checks de valores. |
| `20261116_0002_create_assets_targets_income_audit.py` | `0002` | Cria `user_asset_classes` (classe escolhida por ativo, PK usuário+ticker), `allocation_targets` (PK usuário+moeda+classe, meta entre 0 e 100), `income_events` (proventos; `UNIQUE (user_id, dedupe_key)`, índices por usuário e data de pagamento e por `import_id`, checks de valor, tipo, moeda e data com; importação apagada → proventos dela apagados) e `audit_events` (índice por usuário e data). Todas com FK para `users` em cascata. |

| `20261118_0003_create_holdings_events_reserve.py` | `0003` | Classes novas (`renda_fixa`, `tesouro`, `fundos`, `cripto`, `caixa`) nos checks de `user_asset_classes` e `allocation_targets`; cria `corporate_events` (eventos com custo por ação opcional, só em bonificação e subscrição), `holdings` (investimentos por valor; `UNIQUE (user_id, source_ref)` para os importados), `holding_entries` (aporte, resgate, saldo e encerramento sem valor; índices por investimento e data, por usuário e por importação) e `reserve_goals` (PK usuário+moeda, meses de 1 a 120). Importação apagada → eventos e movimentos dela apagados. O downgrade apaga as escolhas e metas das classes novas antes de restaurar os checks. |
| `20261119_0004_create_index_rates.py` | `0004` | Cria `index_rates` (série + data como PK, taxa `NUMERIC(12,8)` entre 0 e 1% ao dia; referência global, sem `user_id`). |
| `20261119_0007_create_watchlist_items.py` | `0007` | Cria `watchlist_items` (PK usuário+ticker, FK para `users` em cascata): moeda, preço teto opcional > 0 e nota curta (até 120). |
| `20261119_0006_create_price_history.py` | `0006` | Cria `price_history` (ticker + moeda + dia como PK, fechamento `NUMERIC(20,8)` > 0) e `price_coverage` (ticker + moeda como PK, intervalo já pedido ao provedor, início ≤ fim). Referências globais e públicas, **sem `user_id`** (ADR 0006). |
| `20261119_0005_create_user_asset_settings.py` | `0005` | Cria `user_asset_settings` (PK usuário+ticker, FK para `users` em cascata): moeda do ativo, preço teto `NUMERIC(20,8)` > 0 e meta na classe (`target_class` + `target_pct` entre 0 e 100, juntos ou nenhum); linha sem teto e sem meta é proibida (check `not_empty`). |

Ao criar uma migração, adicione a linha aqui e atualize `docs/architecture/modelo-de-dados.md`.
