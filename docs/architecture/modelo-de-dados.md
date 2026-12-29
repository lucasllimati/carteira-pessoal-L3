# Modelo de dados

Todas as tabelas até a migração 0039 (conferido em 2026-12-07): contas e autenticação, carteiras, importações, lançamentos, proventos, notas, aluguel, metas, preço teto, eventos, investimentos por valor, IR, família, Finanças, objetivos e caches públicos.

> Dicionário de dados (skill `data-doc`). Fica em `docs/architecture/` porque a regra `Read(./data/**)` do `.claude/settings.json` também bloqueia `docs/data/`.

```mermaid
erDiagram
    users ||--o{ sessions : "tem"
    users ||--o{ portfolios : "tem"
    portfolios ||--o{ imports : "recebe"
    portfolios ||--o{ trades : "agrupa"
    portfolios ||--o{ income_events : "agrupa"
    portfolios ||--o{ income_auto_dismissals : "lembra"
    portfolios ||--o{ issue_confirmations : "confirma"
    portfolios ||--o{ income_announcements : "aguarda"
    users ||--o{ jcp_approvals : "lembra"
    portfolios ||--o{ corporate_events : "agrupa"
    portfolios ||--o{ holdings : "agrupa"
    portfolios ||--o{ allocation_targets : "define"
    portfolios ||--o{ user_asset_settings : "define"
    portfolios ||--o{ asset_goals : "persegue"
    portfolios ||--o{ contribution_plans : "combina"
    portfolios ||--o{ dollar_conversions : "converte"
    portfolios ||--o{ brokerage_notes : "recebe"
    users ||--o{ brokerage_notes : "aplica"
    portfolios ||--o{ lending_settlements : "recebe"
    portfolios ||--o{ portfolio_shares : "é mostrada em"
    users ||--o{ portfolio_shares : "vê"
    users ||--o{ objectives : "persegue"
    finance_accounts |o--o{ objectives : "guarda"
    holdings |o--o{ objectives : "acompanha"
    brokerage_notes ||--o{ brokerage_note_fees : "mudou"
    trades ||--o| brokerage_note_fees : "recebe taxa de"
    users ||--o{ imports : "faz"
    users ||--o{ trades : "possui"
    imports |o--o{ trades : "originou"
    users ||--o{ income_events : "recebe"
    imports |o--o{ income_events : "originou"
    users ||--o{ user_asset_classes : "classifica"
    users ||--o{ user_custom_classes : "cria"
    user_custom_classes ||--o{ custom_class_targets : "tem meta"
    portfolios ||--o{ custom_class_targets : "define"
    users ||--o{ allocation_targets : "define"
    users ||--o{ user_asset_settings : "define"
    users ||--o{ asset_goals : "define"
    users ||--o{ watchlist_items : "acompanha"
    users ||--o{ phone_devices : "recebe avisos em"
    users ||--o{ deleted_items : "apagou"
    users ||--o{ fgts_balances : "informa"
    users ||--o{ finance_tag_limits : "define"
    users ||--o{ phone_notices : "foi avisada de"
    users ||--o{ tax_opening_losses : "informa"
    users ||--o{ darf_payments : "paga"
    users ||--o| concentration_limits : "define"
    users ||--o| rebalance_reminders : "define"
    users ||--o{ simulator_scenarios : "guarda"
    users ||--o| user_totp : "protege"
    users ||--o{ user_recovery_codes : "guarda"
    users ||--o{ login_challenges : "abre"
    users ||--o{ passkeys : "entra com"
    users |o--o{ passkey_challenges : "abre"
    users ||--o{ password_reset_tokens : "recebe"
    users ||--o{ audit_events : "registra"
    users ||--o{ corporate_events : "possui"
    imports |o--o{ corporate_events : "originou"
    users ||--o{ holdings : "acompanha"
    holdings ||--o{ holding_entries : "movimenta"
    imports |o--o{ holding_entries : "originou"
    portfolios ||--o{ subscription_rights : "guarda"
    imports ||--o{ subscription_rights : "originou"
    portfolios ||--o{ loan_exits : "guarda"
    imports ||--o{ loan_exits : "originou"
    users ||--o{ reserve_goals : "define"
    portfolios ||--o{ import_exclusions : "lembra"
    users ||--o{ ticker_aliases : "troca"
    users ||--o{ asset_groups : "agrupa"
    users ||--o{ note_titles : "lembra"
    users ||--o{ user_asset_profiles : "cadastra"
    users ||--o{ financial_goals : "persegue"
    users ||--o{ finance_accounts : "tem"
    users ||--o{ finance_categories : "classifica"
    finance_accounts ||--o{ finance_imports : "recebe"
    finance_accounts ||--o{ finance_transactions : "movimenta"
    finance_accounts ||--o| finance_bank_links : "recebe de"
    users ||--o{ finance_bank_boxes : "guarda no banco"
    finance_imports |o--o{ finance_transactions : "originou"
    finance_categories |o--o{ finance_transactions : "classifica"
    finance_categories ||--o{ finance_rules : "recebe"
    finance_categories ||--o{ finance_budgets : "limita"
    users ||--o{ finance_budget_groups : "cria"
    finance_budget_groups ||--o{ finance_budget_group_members : "reúne"
    finance_categories ||--o| finance_budget_group_members : "está em um"
    finance_categories ||--o{ finance_forecasts : "prevê"
    finance_accounts ||--o{ finance_recurring : "se repete em"
    finance_categories |o--o{ finance_recurring : "classifica"
    finance_recurring ||--o{ finance_recurring_months : "registra"
    finance_transactions |o--o| finance_recurring_months : "realiza"
    finance_transactions ||--o{ finance_attachments : "comprova"
    finance_transactions ||--o{ finance_reimbursements : "devolve ou é devolvido"
    finance_transactions ||--o{ finance_receivables : "falta receber"
    finance_transactions ||--o{ finance_payables : "paga"
    finance_transactions ||--o{ finance_income_credits : "adianta"
    finance_transactions ||--o{ finance_transaction_parts : "separa em categorias"
    finance_categories ||--o{ finance_subcategories : "detalha"
    finance_subcategories |o--o{ finance_transactions : "detalha"
    finance_transactions ||--o{ finance_box_uses : "paga ou é pago"
    finance_accounts ||--o{ finance_balance_checks : "é conferida"
    finance_accounts ||--o{ finance_invoice_checks : "tem a fatura conferida"
    users ||--o{ finance_split_rules : "divide sempre"
    finance_transactions ||--o{ finance_entry_changes : "mudou"
    users ||--o{ finance_closed_months : fecha
    invites
    key_checks
    index_rates
    price_history
    price_coverage
```

## `users`

Uma conta (você ou um familiar). Todos os demais dados pertencem a um usuário.

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                                                                   |
| ----------------------- | ------------- | ---- | --- | --------------------------------------------------------------------------------------------------------------------------- |
| id                      | UUID          | não  | P3  | Identificador                                                                                                               |
| email                   | VARCHAR(254)  | não  | P1  | E-mail normalizado (minúsculo); único; nunca logado                                                                         |
| password_hash           | VARCHAR(255)  | não  | P0  | Hash Argon2id; a senha nunca é gravada                                                                                      |
| data_key                | BYTEA         | sim  | P0  | Chave de dados (DEK) da pessoa, embrulhada (AES-GCM) pela `APP_MASTER_KEY`; criada no primeiro campo cifrado (desde a 0009) |
| notice_details          | BOOLEAN       | não  | P3  | O aviso no celular pode dizer quem deve e quanto (desde a 0090; padrão: não)                                                |
| dollar_below            | NUMERIC(10,4) | sim  | P3  | Avisar no celular quando o dólar (PTAX de venda) chegar a este valor ou menos (desde a 0098); nulo desliga                  |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                                                                   |

- **Únicos:** `uq_users__email`

## `sessions`

Uma sessão de login aberta (cookie `carteira_session`).

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                                                          |
| ----------------------- | ----------- | ---- | --- | ------------------------------------------------------------------------------------------------------------------ |
| token_hash              | VARCHAR(64) | não  | P0  | SHA-256 do token do cookie (PK); o token em si não é gravado                                                       |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade)                                                                                                 |
| expires_at              | TIMESTAMPTZ | não  | P3  | 14 dias depois do último uso anotado, até 90 dias do login (ADR 0032); expiradas são apagadas a cada login         |
| id                      | UUID        | não  | P3  | Nome da sessão na API ("Aparelhos conectados"); único (desde a 0067)                                               |
| last_seen_at            | TIMESTAMPTZ | não  | P2  | Último uso, anotado no máximo uma vez por hora (desde a 0067)                                                      |
| device                  | VARCHAR(40) | sim  | P2  | Rótulo de lista fixa ("Chrome no Windows", `core/devices.py`); nunca o `User-Agent` (desde a 0067). Exportação v48 |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | `created_at` é o login, de onde se conta o teto de 90 dias                                                         |

- **Únicos:** `uq_sessions__id`

## `passkeys`

Passkey (credencial WebAuthn) da pessoa, ADR 0022. Só a chave pública: nada aqui abre a conta sem o aparelho.

| Coluna        | Tipo        | Nulo | PII | Descrição                                                                                   |
| ------------- | ----------- | ---- | --- | ------------------------------------------------------------------------------------------- |
| id            | UUID        | não  | P3  | PK                                                                                          |
| user_id       | UUID        | não  | P3  | Dona (FK, cascade)                                                                          |
| credential_id | BYTEA       | não  | P2  | Id da credencial; único no banco inteiro, até 1023 bytes (CHECK)                            |
| public_key    | BYTEA       | não  | P3  | Chave pública COSE (CBOR)                                                                   |
| sign_count    | BIGINT      | não  | P3  | Contador de assinaturas (>= 0); tem de subir a cada uso, salvo passkeys que mandam sempre 0 |
| name          | VARCHAR(60) | não  | P2  | Nome dado pela pessoa (sem número de conta)                                                 |
| backed_up     | BOOLEAN     | não  | P3  | Sincronizada na nuvem do aparelho (flag BE)                                                 |
| last_used_at  | TIMESTAMPTZ | sim  | P3  | Último login com ela                                                                        |

Apagadas quando a senha é trocada ou redefinida.

## `passkey_challenges`

Desafio de uso único do cadastro ou do login com passkey (5 min), apagado ao ser lido.

| Coluna     | Tipo        | Nulo | PII | Descrição                                                        |
| ---------- | ----------- | ---- | --- | ---------------------------------------------------------------- |
| token_hash | VARCHAR(64) | não  | P0  | SHA-256 do token do cookie `carteira_passkey` (PK)               |
| purpose    | VARCHAR(8)  | não  | P3  | `register` ou `login` (CHECK)                                    |
| user_id    | UUID        | sim  | P3  | Quem cadastra (FK, cascade); vazio no login (CHECK)              |
| challenge  | BYTEA       | não  | P3  | 32 bytes aleatórios que o aparelho assina                        |
| expires_at | TIMESTAMPTZ | não  | P3  | Vence em 5 min (índice; limpeza a cada desafio novo e periódica) |

## `portfolios`

Carteiras de uma pessoa (desde a 0010, ADR 0009). Os dados de investimento são por carteira; o imposto e a reserva usam só a principal.

| Coluna                  | Tipo         | Nulo | PII | Descrição                                                                                                                                      |
| ----------------------- | ------------ | ---- | --- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| id                      | UUID         | não  | P3  | Identificador                                                                                                                                  |
| user_id                 | UUID         | não  | P3  | Dono (FK, cascade)                                                                                                                             |
| name                    | VARCHAR(60)  | não  | P2  | Nome dado pela pessoa (1 a 60 caracteres, check)                                                                                               |
| is_main                 | BOOLEAN      | não  | P3  | Carteira principal (a do imposto)                                                                                                              |
| exterior_target_pct     | NUMERIC(5,2) | sim  | P3  | Meta (%) da carteira no exterior, isto é, na região internacional do cadastro (desde a 0050; 0 a 100, check); vazio = sem meta. Exportação v33 |
| created_at / updated_at | TIMESTAMPTZ  | não  | P3  | Auditoria                                                                                                                                      |

- **Únicos:** `uq_portfolios__user_id_id` (alvo das FKs compostas) e o índice único parcial `uq_portfolios__user_id_main` em `(user_id) WHERE is_main` (uma principal por pessoa).
- **Importação da mesma carteira (desde a 0012):** `trades`, `income_events`, `corporate_events` e `holding_entries` apontam para a importação por `(portfolio_id, import_id) → imports (portfolio_id, id)` (`uq_imports__portfolio_id_id`); desfazer uma importação nunca apaga linha de outra carteira. Em `trades` é `ON DELETE SET NULL (import_id)`: só a importação é anulada, a carteira fica.
- **Tetos:** os limites de itens (50 mil lançamentos, 50 mil proventos, 10 mil eventos, 500 investimentos, 50 mil movimentos) valem para a pessoa, somando as carteiras.
- **Reserva:** só investimentos da principal podem ser da reserva de emergência (a API recusa noutra carteira).
- **Por carteira:** `imports`, `trades`, `income_events`, `income_auto_dismissals`, `issue_confirmations`, `income_announcements`, `corporate_events`, `holdings`, `holding_entries`, `subscription_rights`, `loan_exits`, `allocation_targets`, `custom_class_targets`, `user_asset_settings`, `asset_goals`, `contribution_plans`, `dollar_conversions`, `brokerage_notes`, `brokerage_note_fees`, `lending_settlements`, `import_exclusions` e `portfolio_shares` têm `portfolio_id` com FK composta `(user_id, portfolio_id) → portfolios(user_id, id)` em cascata: apagar a carteira apaga tudo dela, e uma linha nunca aponta para a carteira de outra pessoa.
- **Por pessoa:** `note_titles`, `jcp_approvals`, `concentration_limits`, `rebalance_reminders`, `simulator_scenarios`, `user_asset_classes`, `user_custom_classes`, `user_asset_profiles`, `ticker_aliases`, `asset_groups`, `watchlist_items`, `phone_devices`, `phone_notices`, `reserve_goals`, `tax_opening_losses`, `darf_payments`, `financial_goals`, `objectives`, as tabelas de Finanças, `audit_events`, sessões e 2FA.
- **LGPD:** exportação v8 lista as carteiras e marca cada linha com `portfolio_id`; apagar a conta apaga as carteiras (cascade).

## `imports`

Cada arquivo enviado e salvo.

| Coluna                        | Tipo         | Nulo | PII | Descrição                                                                                                                                         |
| ----------------------------- | ------------ | ---- | --- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| id                            | UUID         | não  | P3  | Identificador                                                                                                                                     |
| user_id                       | UUID         | não  | P3  | Dono (FK, cascade)                                                                                                                                |
| portfolio_id                  | UUID         | não  | P3  | Carteira (FK composta com `user_id`, cascade; desde a 0010)                                                                                       |
| source                        | VARCHAR(32)  | não  | P3  | `template_csv`, `b3_negociacao` ou `b3_movimentacao` (proventos)                                                                                  |
| file_name                     | VARCHAR(255) | não  | P2  | Nome do arquivo enviado                                                                                                                           |
| file_sha256                   | VARCHAR(64)  | não  | P3  | Hash do conteúdo; o mesmo arquivo não é importado duas vezes                                                                                      |
| trades_read / trades_inserted | INTEGER      | não  | P2  | Itens no arquivo / quantos eram novos; cada conta tem até 50 mil lançamentos e 50 mil proventos (lançamentos ou, em `b3_movimentacao`, proventos) |

- **Únicos:** `uq_imports__portfolio_id_file_sha256`
- O conteúdo do arquivo **não** é guardado, só os lançamentos extraídos.

## `trades`

Ledger de compras e vendas: a fonte da verdade. Posição, preço médio e resultados são derivados daqui.

| Coluna                | Tipo           | Nulo | PII | Descrição                                                                                                                                                                                                                                                                                  |
| --------------------- | -------------- | ---- | --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| id                    | UUID           | não  | P3  | Identificador                                                                                                                                                                                                                                                                              |
| user_id               | UUID           | não  | P3  | Dono (FK, cascade)                                                                                                                                                                                                                                                                         |
| portfolio_id          | UUID           | não  | P3  | Carteira (FK composta com `user_id`, cascade; desde a 0010)                                                                                                                                                                                                                                |
| import_id             | UUID           | sim  | P3  | Importação de origem (desfazer a importação apaga os lançamentos dela)                                                                                                                                                                                                                     |
| trade_date            | DATE           | não  | P2  | Data do negócio                                                                                                                                                                                                                                                                            |
| ticker                | VARCHAR(12)    | não  | P3  | Código do ativo                                                                                                                                                                                                                                                                            |
| side                  | VARCHAR(4)     | não  | P2  | `buy` ou `sell` (check)                                                                                                                                                                                                                                                                    |
| quantity              | NUMERIC(28,10) | não  | P2  | > 0 (check)                                                                                                                                                                                                                                                                                |
| unit_price            | NUMERIC(20,8)  | não  | P2  | ≥ 0 (check)                                                                                                                                                                                                                                                                                |
| fees                  | NUMERIC(20,2)  | não  | P2  | Custos da operação, ≥ 0 (check)                                                                                                                                                                                                                                                            |
| currency              | VARCHAR(3)     | não  | P3  | `BRL` ou `USD` (check desde a 0046)                                                                                                                                                                                                                                                        |
| dedupe_key            | VARCHAR(64)    | não  | P3  | SHA-256 de data, ticker, lado, quantidade, preço, custos, moeda e ordem de ocorrência no arquivo                                                                                                                                                                                           |
| is_settlement_date    | BOOLEAN        | não  | P3  | `true` quando a data é a da liquidação (extrato de Movimentação), não a do pregão: o mês do IR fica como estimativa. Padrão `false`; a importação do extrato marca e a correção da data por outra fonte (`retime_trade`) desmarca. Desde a 0008 (backfill: o que veio do extrato)          |
| institution           | VARCHAR(80)    | sim  | P2  | Corretora ou banco, só para a pessoa se achar: texto dela ou a coluna "Instituição" dos arquivos da B3 (nome curto quando conhecido); mais de 3 algarismos no texto todo é recusado (parece número de conta). Não entra em posição, preço médio, imposto nem na `dedupe_key`. Desde a 0064 |
| is_shortfall_accepted | BOOLEAN        | não  | P3  | `true` na venda que a pessoa gravou mesmo maior que a posição, para corrigir depois (check: só em venda); a central de inconsistências avisa até fechar. Padrão `false`. Desde a 0064                                                                                                      |

- **Únicos:** `uq_trades__portfolio_id_dedupe_key` (idempotência) e `uq_trades__portfolio_id_id` (alvo da FK das taxas de nota, desde a 0029)
- **Índices:** `ix_trades__user_id_portfolio_id_trade_date`, `ix_trades__user_id_portfolio_id_ticker` (por ticker desde a 0009; com a carteira desde a 0011), `ix_trades__import_id` (desde a 0045: desfazer a importação sem varrer a tabela)
- **Linha do arquivo corrigida:** `edited_at` (TIMESTAMPTZ, nulo; desde a 0019) marca a correção feita pela pessoa; id, `import_id` e `dedupe_key` ficam (reimportar acha a linha e não traz a versão do arquivo de volta). Data corrigida de uma liquidação passa a valer como pregão.
- **Origem:** conectores `template_csv` e `b3_negociacao` via `POST /imports`, ou lançamento manual (`POST /trades`, `import_id` nulo). Todos editáveis e excluíveis (`PUT`/`DELETE /trades/{id}`); o do arquivo excluído deixa a chave em `import_exclusions`.
- **Nota de corretagem (ADR 0017):** aplicar uma nota grava em `fees` a parte dos custos de cada negócio e passa a data de liquidação para a do pregão; a `dedupe_key` não muda, e outra fonte que traga o pregão não apaga a taxa.
- **Derivados:** posição, preço médio, resultado realizado e alocação (`GET /portfolio`); IR mensal e relatório do IRPF (`GET /tax/monthly`, `GET /tax/irpf`), recalculados a cada consulta

## `income_events`

Proventos recebidos (dividendos, JCP, rendimentos de FII), manuais ou do Excel de Movimentação da B3.

| Coluna        | Tipo           | Nulo | PII | Descrição                                                                                                                                                                                                                                                                                                                                                 |
| ------------- | -------------- | ---- | --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id            | UUID           | não  | P3  | Identificador                                                                                                                                                                                                                                                                                                                                             |
| user_id       | UUID           | não  | P3  | Dono (FK, cascade)                                                                                                                                                                                                                                                                                                                                        |
| portfolio_id  | UUID           | não  | P3  | Carteira (FK composta com `user_id`, cascade; desde a 0010)                                                                                                                                                                                                                                                                                               |
| import_id     | UUID           | sim  | P3  | Importação de origem; nulo = manual. Desfazer a importação apaga (cascade)                                                                                                                                                                                                                                                                                |
| ticker        | VARCHAR(12)    | não  | P3  | Código do ativo                                                                                                                                                                                                                                                                                                                                           |
| kind          | VARCHAR(16)    | não  | P2  | `dividendo`, `jcp`, `rendimento` ou `outro` (check)                                                                                                                                                                                                                                                                                                       |
| pay_date      | DATE           | não  | P2  | Data do pagamento (crédito)                                                                                                                                                                                                                                                                                                                               |
| ex_date       | DATE           | sim  | P3  | Data com, quando informada; ≤ `pay_date` (check)                                                                                                                                                                                                                                                                                                          |
| quantity      | NUMERIC(28,10) | sim  | P2  | Quantidade que gerou o provento; > 0 (check)                                                                                                                                                                                                                                                                                                              |
| amount        | NUMERIC(20,2)  | não  | P2  | Valor **recebido** como informado; > 0 (check)                                                                                                                                                                                                                                                                                                            |
| currency      | VARCHAR(3)     | não  | P3  | `BRL` ou `USD` (check)                                                                                                                                                                                                                                                                                                                                    |
| dedupe_key    | VARCHAR(64)    | não  | P3  | SHA-256 de data, ativo, tipo, valor, moeda e ordem de ocorrência                                                                                                                                                                                                                                                                                          |
| origin        | VARCHAR(8)     | não  | P3  | `manual`, `import` ou `auto` (estimado do anúncio público da B3, ADR 0011, ou do histórico do Yahoo, com `per_share`, ADR 0025); desde a 0015                                                                                                                                                                                                             |
| gross_amount  | NUMERIC(20,2)  | sim  | P2  | Bruto antes do imposto: nos estimados da B3, nos do Yahoo em dólar (30% retidos nos EUA, desde a 0066) e no provento em dólar lançado com o imposto retido no exterior (`amount` é o líquido; ≥ amount)                                                                                                                                                   |
| edited_at     | TIMESTAMPTZ    | sim  | P3  | Provento corrigido pela pessoa (desde a 0019): o do arquivo mantém id, importação e chave; o manual ganha a chave dos campos novos                                                                                                                                                                                                                        |
| per_share     | NUMERIC(20,10) | sim  | P2  | Valor por cota do lançado à mão (desde a 0047, ADR 0023) e do estimado pelo Yahoo (desde a 0048, ADR 0025). Com ele, `quantity` é a posição no fim de `ex_date` e `amount` = por cota vezes quantidade, refeitos em toda escrita no ledger do ativo; nunca no `import`, e sempre com data com e quantidade (check `ck_income_events__per_share_followed`) |
| reimbursement | BOOLEAN        | não  | P2  | Reembolso de ação alugada (extrato da B3 ou lançado à mão); padrão falso. Conta na renda e fica fora das linhas do IRPF; desde a 0083                                                                                                                                                                                                                     |

- **Únicos:** `uq_income_events__portfolio_id_dedupe_key` · **Índices:** `ix_income_events__user_id_portfolio_id_pay_date` e `ix_income_events__import_id` (desfazer importação em cascata)
- **Derivados:** indicadores, série mensal, ranking e yield on cost (`GET /income`)
- **Refeito do ledger (ADR 0023):** nas linhas por cota, `quantity`, `amount` e `dedupe_key` acompanham o ledger; sem cotas na data com a linha fica como está e a central de inconsistências avisa

## `income_auto_dismissals`

Provento estimado que a pessoa excluiu (desde a 0015, ADR 0011): a próxima busca na B3 não o recria. Só a chave do anúncio, sem ativo nem valor.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                          |
| ----------------------- | ----------- | ---- | --- | ------------------------------------------------------------------ |
| id                      | UUID        | não  | P3  | Identificador                                                      |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; índice)                                         |
| portfolio_id            | UUID        | não  | P3  | Carteira (FK composta com `user_id`, cascade)                      |
| dedupe_key              | VARCHAR(64) | não  | P3  | A mesma chave do estimado excluído (SHA-256 do ativo e do anúncio) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                          |

- **Únicos:** `uq_income_auto_dismissals__portfolio_id_dedupe_key` · **LGPD:** na exportação v11 (carteira, chave e data); apagar a conta ou a carteira apaga (cascade). O downgrade da 0015 apaga a tabela e os estimados.

## `issue_confirmations`

Aviso da central que a pessoa conferiu e confirmou ("está certo") (desde a 0060): some até o lançamento mudar. Por carteira.

| Coluna                  | Tipo         | Nulo | PII | Descrição                                                                                                                                                      |
| ----------------------- | ------------ | ---- | --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id                      | UUID         | não  | P3  | Identificador                                                                                                                                                  |
| user_id                 | UUID         | não  | P3  | Dono (FK, cascade; índice)                                                                                                                                     |
| portfolio_id            | UUID         | não  | P3  | Carteira (FK composta com `user_id`, cascade)                                                                                                                  |
| kind                    | VARCHAR(32)  | não  | P3  | `price_outlier`, `value_outlier`, `income_without_position` ou `income_quantity_mismatch`, `round_trip` (desde a 0099) ou `loan_return` (desde a 0100) (check) |
| ref_id                  | UUID         | não  | P3  | A negociação ou o provento do aviso (sem FK: lançamento apagado só deixa a linha sem efeito)                                                                   |
| fingerprint             | VARCHAR(200) | não  | P2  | Impressão do aviso: tipo, ativo, datas, valor e quantidades; editar o lançamento muda e o aviso volta                                                          |
| created_at / updated_at | TIMESTAMPTZ  | não  | P3  | Auditoria                                                                                                                                                      |

- **Únicos:** `uq_issue_confirmations__portfolio_id_kind_ref_id` (confirmar de novo troca a impressão) · **LGPD:** na exportação v43; apagar a conta ou a carteira apaga (cascade).

## `income_announcements`

Provento anunciado na B3 cuja data com não tinha passado na última busca (desde a 0028, ADR 0011): alimenta a agenda. Não é provento da pessoa; cada busca troca as linhas dos códigos respondidos.

| Coluna                  | Tipo           | Nulo | PII | Descrição                                            |
| ----------------------- | -------------- | ---- | --- | ---------------------------------------------------- |
| id                      | UUID           | não  | P3  | Identificador                                        |
| user_id                 | UUID           | não  | P3  | Dono (FK, cascade; índice)                           |
| portfolio_id            | UUID           | não  | P3  | Carteira (FK composta com `user_id`, cascade)        |
| ticker                  | VARCHAR(12)    | não  | P2  | Ativo (diz o que a pessoa acompanha)                 |
| kind                    | VARCHAR(16)    | não  | P3  | `dividendo`, `jcp`, `rendimento` ou `outro`          |
| rate                    | NUMERIC(24,12) | não  | P3  | Bruto por ação ou cota, em reais (dado público; > 0) |
| com_date / pay_date     | DATE           | não  | P3  | Data com e pagamento                                 |
| approved_on             | DATE           | sim  | P3  | Aprovação (alíquota do JCP)                          |
| dedupe_key              | VARCHAR(64)    | não  | P3  | A mesma chave do estimado que o anúncio vai gerar    |
| created_at / updated_at | TIMESTAMPTZ    | não  | P3  | Auditoria                                            |

- **Únicos:** `uq_income_announcements__portfolio_id_dedupe_key` · **Teto:** 500 por carteira · **LGPD:** na exportação v21; apagar a conta ou a carteira apaga (cascade). O downgrade da 0028 apaga a tabela (a próxima busca refaz).

## `jcp_approvals`

Data de aprovação de cada JCP no anúncio público da B3 (desde a 0053, dúvida 18, caso jcp-002): o IRPF agrupa o JCP pelo ano do crédito. Da pessoa, não da carteira; gravada (ou corrigida) a cada busca de proventos e mantida depois do pagamento.

| Coluna                  | Tipo        | Nulo | PII | Descrição                             |
| ----------------------- | ----------- | ---- | --- | ------------------------------------- |
| id                      | UUID        | não  | P3  | Identificador                         |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade)                    |
| ticker                  | VARCHAR(12) | não  | P2  | Ativo (diz o que a pessoa acompanha)  |
| pay_date                | DATE        | não  | P3  | Pagamento anunciado                   |
| approved_on             | DATE        | não  | P3  | Aprovação (≤ pagamento; dado público) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                             |

- **Únicos:** `uq_jcp_approvals__user_id_ticker_pay_date` (é também o índice da leitura por pessoa) · **Check:** `approved_before_payment` · **LGPD:** na exportação v36; apagar a conta apaga (cascade). O downgrade da 0053 apaga a tabela (a próxima busca refaz). Cresce um por pagamento de JCP anunciado dos ativos da carteira na busca (sem teto próprio: limitado pelos ativos e pelo que a B3 devolve; o upsert não duplica). Dois JCPs no mesmo pagamento com aprovações em anos diferentes não são gravados.

## `import_exclusions`

Linha de arquivo (negociação, provento, evento ou renda fixa da B3) que a pessoa excluiu (desde a 0019; evento desde a 0063; renda fixa desde a 0075): importar de novo, ou outro arquivo com a mesma linha, não a traz de volta. Só a chave, sem ativo nem valor.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                                                                                                                                           |
| ----------------------- | ----------- | ---- | --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id                      | UUID        | não  | P3  | Identificador                                                                                                                                                                                       |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; índice)                                                                                                                                                                          |
| portfolio_id            | UUID        | não  | P3  | Carteira (FK composta com `user_id`, cascade)                                                                                                                                                       |
| kind                    | VARCHAR(6)  | não  | P3  | `trade`, `income`, `event` ou `fixed` (check)                                                                                                                                                       |
| dedupe_key              | VARCHAR(64) | não  | P3  | A chave da linha excluída (`trades.dedupe_key`, `income_events.dedupe_key` ou `corporate_events.dedupe_key`; na renda fixa, a chave da linha pelo produto, que não depende do investimento existir) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                                                                                                                                           |

- **Únicos:** `uq_import_exclusions__portfolio_id_kind_dedupe_key`
- **Uso:** `existing_keys` de negociações, de proventos e de eventos inclui as chaves excluídas, então a importação as pula sem mudar o resto do fluxo; `count_excluded` conta quantas linhas do arquivo foram puladas assim, e o resultado ganha um aviso em `notes`. Desfazer a importação não as apaga. Na renda fixa, a importação confere a lista antes de criar o investimento.
- **LGPD:** na exportação v14 (carteira, tipo, chave e data); apagar a conta ou a carteira apaga (cascade). O downgrade da 0019 só esquece as chaves (as linhas já tinham saído).

## `brokerage_notes`

Nota de corretagem aplicada a uma carteira (desde a 0029, ADR 0017). O PDF e a senha **não** são guardados.

| Coluna                       | Tipo          | Nulo | PII | Descrição                                                                                                                                                                                              |
| ---------------------------- | ------------- | ---- | --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| id                           | UUID          | não  | P3  | Identificador                                                                                                                                                                                          |
| user_id                      | UUID          | não  | P3  | Dono (FK, cascade)                                                                                                                                                                                     |
| portfolio_id                 | UUID          | não  | P3  | Carteira (FK composta com `user_id`, cascade)                                                                                                                                                          |
| number                       | VARCHAR(15)   | não  | P2  | Número da nota                                                                                                                                                                                         |
| trade_date / settlement_date | DATE          | não  | P2  | Pregão e liquidação                                                                                                                                                                                    |
| costs                        | NUMERIC(20,2) | não  | P2  | Custos da nota, ≥ 0 (check)                                                                                                                                                                            |
| withheld                     | NUMERIC(20,2) | não  | P2  | IRRF informado na nota, ≥ 0 (check); não é custo                                                                                                                                                       |
| file_name                    | VARCHAR(255)  | não  | P2  | Nome do arquivo, com sequências de 3 dígitos ou mais trocadas por `****`                                                                                                                               |
| file_sha256                  | VARCHAR(64)   | não  | P3  | SHA-256 do arquivo                                                                                                                                                                                     |
| dedupe_key                   | VARCHAR(64)   | não  | P3  | SHA-256 do número, do pregão e dos negócios (a mesma nota em outro PDF)                                                                                                                                |
| left_out / rights_left_out   | INTEGER       | não  | P3  | Linhas que a pessoa não aplicou e, delas, as de direito ou recibo de subscrição (desde a 0056, ADR 0028); a lista marca a nota como pendente; check `left_out_counts` (0 ≤ direitos ≤ total); padrão 0 |
| created_at / updated_at      | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                                                                                                                                              |

- **Únicos:** `uq_brokerage_notes__portfolio_id_dedupe_key` (aplicar de novo substitui) e `uq_brokerage_notes__portfolio_id_id` · **Índice:** `ix_brokerage_notes__user_id_portfolio_id`
- **Teto:** 5 mil por pessoa · **LGPD:** na exportação v22; apagar a conta ou a carteira apaga (cascade). O downgrade da 0029 apaga a tabela; as taxas já escritas ficam nos lançamentos.

## `brokerage_note_fees`

O que uma nota mudou em um lançamento, com o valor anterior, para desfazer (desde a 0029).

| Coluna                               | Tipo           | Nulo | PII | Descrição                                                                                                                                           |
| ------------------------------------ | -------------- | ---- | --- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| id                                   | UUID           | não  | P3  | Identificador                                                                                                                                       |
| user_id                              | UUID           | não  | P3  | Dono (FK, cascade)                                                                                                                                  |
| portfolio_id                         | UUID           | não  | P3  | Carteira (FKs compostas)                                                                                                                            |
| note_id                              | UUID           | não  | P3  | Nota (FK composta com `portfolio_id`, cascade)                                                                                                      |
| trade_id                             | UUID           | não  | P3  | Lançamento (FK composta com `portfolio_id`, cascade); um registro por lançamento                                                                    |
| previous_fees / applied_fees         | NUMERIC(20,2)  | não  | P2  | Taxa de antes e a gravada pela nota, ≥ 0 (checks)                                                                                                   |
| previous_date / applied_date         | DATE           | não  | P2  | Data de antes e a gravada                                                                                                                           |
| previous_is_settlement               | BOOLEAN        | não  | P3  | Se a data de antes era a de liquidação                                                                                                              |
| withheld                             | NUMERIC(20,2)  | sim  | P2  | Só venda: a parte dela no IRRF confirmado da nota, ≥ 0 (check); nulo = estimar (desde a 0030)                                                       |
| is_created                           | BOOLEAN        | não  | P3  | O lançamento foi criado pela nota (desde a 0055, ADR 0028): desfazer a nota o apaga, se a taxa e a data continuam as que ela gravou; padrão `false` |
| previous_quantity / applied_quantity | NUMERIC(28,10) | sim  | P2  | Quantidade de antes e a da nota, quando a pessoa ligou a linha à mão e pediu os valores dela (desde a 0056, ADR 0028); nulos = a nota não a mudou   |
| previous_price / applied_price       | NUMERIC(20,8)  | sim  | P2  | Preço de antes e o da nota, no mesmo caso; check `adjusted_together`: os quatro nulos ou os quatro preenchidos                                      |
| created_at / updated_at              | TIMESTAMPTZ    | não  | P3  | Auditoria                                                                                                                                           |

- **Únicos:** `uq_brokerage_note_fees__trade_id` · **Índice:** `ix_brokerage_note_fees__user_id_portfolio_id_note_id`
- Desfazer só volta a taxa e a data que continuam como a nota deixou; se outra fonte confirmou o pregão depois, os valores "de antes" passam a ser os dela. Editar um lançamento manual (que é recriado) leva o registro para o novo; se a edição muda o negócio (e não só a taxa), `withheld` fica nulo.
- **LGPD:** `withheld` na exportação v23. O downgrade da 0030 apaga a coluna; a apuração volta a estimar. Nota aplicada antes da 0030 fica sem valor: ler o PDF e aplicar de novo.
- **Lançamento criado pela nota** (`is_created`, v38): na importação de outra fonte ele conta como `brokerage_note` (`NOTE_SOURCE`), então o Excel de Negociação ou o modelo CSV com o mesmo negócio no mesmo pregão não o grava de novo; quando um arquivo (Negociação, CSV ou Movimentação) o confirma, `is_created` volta a `false` e desfazer a nota não o apaga. O downgrade da 0055 apaga a coluna: os lançamentos ficam, como lançados à mão.
- **Corrigido pela nota** (v39): desfazer volta a quantidade e o preço de antes só se o lançamento continua com os da nota. O downgrade da 0056 apaga as colunas; as correções ficam no lançamento.

## `note_titles`

O código que a pessoa deu ao título de uma nota de corretagem ("TAURUS ARMAS PN N2" → TASA4), para preencher e casar as próximas notas (desde a 0055, ADR 0028). Por pessoa: vale em todas as carteiras.

| Coluna                  | Tipo         | Nulo | PII | Descrição                                                                        |
| ----------------------- | ------------ | ---- | --- | -------------------------------------------------------------------------------- |
| user_id                 | UUID         | não  | P3  | Dono (FK, cascade); parte da PK                                                  |
| title                   | VARCHAR(120) | não  | P3  | Título normalizado (`title_key`: maiúsculas, sem acento, um espaço); parte da PK |
| ticker                  | VARCHAR(12)  | não  | P3  | Código escolhido (validado como o de um lançamento)                              |
| created_at / updated_at | TIMESTAMPTZ  | não  | P3  | Auditoria                                                                        |

- **Teto:** 5 mil por pessoa · Só nome de empresa e código: nada pessoal.
- **LGPD:** na exportação v38; apagar a conta apaga (cascade). O downgrade da 0055 apaga a tabela.

## `lending_settlements`

Liquidação de um contrato de aluguel de ações lida de uma nota de empréstimo (desde a 0037). Nem o PDF, nem a senha, nem o número do contrato são guardados.

| Coluna                                                                  | Tipo          | Nulo | PII | Descrição                                                                       |
| ----------------------------------------------------------------------- | ------------- | ---- | --- | ------------------------------------------------------------------------------- |
| id / user_id / portfolio_id                                             | UUID          | não  | P3  | Identificador, dono e carteira (FK composta, cascade)                           |
| note_number                                                             | VARCHAR(15)   | não  | P2  | Número da nota                                                                  |
| contract_ref                                                            | VARCHAR(64)   | não  | P3  | SHA-256 do lado e do número do contrato (liga as liquidações do mesmo contrato) |
| dedupe_key                                                              | VARCHAR(64)   | não  | P3  | SHA-256 da liquidação e da sua ordem na nota                                    |
| lender                                                                  | BOOLEAN       | não  | P2  | Verdadeiro = doador (emprestou)                                                 |
| ticker                                                                  | VARCHAR(12)   | não  | P2  | Papel                                                                           |
| opened_on / due_on / settled_on                                         | DATE          | não  | P2  | Abertura, vencimento e liquidação                                               |
| rate                                                                    | NUMERIC(10,6) | não  | P2  | Taxa anual em %, como impressa                                                  |
| quantity_original / quantity_settled / quantity_open                    | BIGINT        | não  | P2  | Quantidades do contrato, ≥ 0 (check)                                            |
| contract_value / settlement_value                                       | NUMERIC(20,2) | não  | P2  | Valor do contrato e da liquidação, em reais                                     |
| gross / emoluments / withheld / execution / clearing / broker_tax / net | NUMERIC(20,2) | não  | P2  | Remuneração, custos, IRRF e líquido, com o sinal impresso na nota               |
| file_name                                                               | VARCHAR(255)  | não  | P2  | Nome do arquivo, com sequências de 3 dígitos ou mais trocadas por `****`        |
| file_sha256                                                             | VARCHAR(64)   | não  | P3  | SHA-256 do arquivo                                                              |
| created_at / updated_at                                                 | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                       |

- **Únicos:** `uq_lending_settlements__portfolio_id_dedupe_key` · **Índice:** `ix_lending_settlements__user_id_portfolio_id`
- Não altera posição, proventos nem imposto.
- **Teto:** 5 mil por pessoa · **LGPD:** na exportação v27; apagar a conta ou a carteira apaga (cascade). O downgrade da 0037 apaga a tabela.

## `portfolio_shares`

Carteira compartilhada só para ver (desde a 0033).

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                                                              |
| ----------------------- | ----------- | ---- | --- | ---------------------------------------------------------------------------------------------------------------------- |
| id                      | UUID        | não  | P3  | Identificador                                                                                                          |
| user_id / portfolio_id  | UUID        | não  | P3  | Dono e carteira (FK composta, cascade)                                                                                 |
| viewer_id               | UUID        | não  | P3  | Quem pode ver (FK, cascade); diferente do dono (check)                                                                 |
| allow_quotes            | BOOLEAN     | não  | P3  | Permite consultar cotação para quem vê                                                                                 |
| allow_finance           | BOOLEAN     | não  | P3  | Permite ver os totais do mês em Finanças (ADR 0026, desde a 0049); desligado por padrão                                |
| allow_report            | BOOLEAN     | não  | P3  | Permite ver o relatório do mês: patrimônio mês a mês, proventos e metas (ADR 0047, desde a 0096); desligado por padrão |
| last_viewed_at          | TIMESTAMPTZ | sim  | P2  | Última visualização                                                                                                    |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                                                              |

- **Únicos:** `uq_portfolio_shares__portfolio_id_viewer_id` · **Índices:** `user_id`, `viewer_id`

## `objectives`

Objetivo com nome e prazo (desde a 0035), em reais.

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                    |
| ----------------------- | ------------- | ---- | --- | ---------------------------------------------------------------------------- |
| id / user_id            | UUID          | não  | P3  | Identificador e dono (FK, cascade)                                           |
| name                    | VARCHAR(60)   | não  | P2  | Nome dado pela pessoa                                                        |
| target                  | NUMERIC(20,2) | não  | P2  | Valor-alvo (check: > 0)                                                      |
| saved                   | NUMERIC(20,2) | não  | P2  | Guardado informado, ≥ 0 (check)                                              |
| target_month            | DATE          | sim  | P3  | Mês-alvo (dia 1º, check)                                                     |
| account_id              | UUID          | sim  | P3  | Conta das finanças cujo saldo conta (FK composta; apagar a conta só desliga) |
| holding_id              | UUID          | sim  | P3  | Caixinha cujo saldo conta (desde a 0105; FK composta; não junto com a conta) |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                    |

## Colunas somadas depois

- `holdings.maturity_date` (DATE, nulo, P2) e `holdings.rate_label` (VARCHAR(40), nulo, P2): vencimento e taxa contratada, como texto (desde a 0034).
- `holdings.index_kind` (VARCHAR(16), nulo, P2; `prefixed`, `cdi`, `ipca` ou, desde a 0068, `selic`) e `holdings.index_rate` (NUMERIC(9,4), nulo, P2; 0 a 300, em par com o tipo): indexador para a projeção bruta na curva (desde a 0040, ADR 0020).
- `holdings.treasury_bond` (VARCHAR(24), nulo, P2; tipo do título do Tesouro Direto) e `holdings.treasury_quantity` (NUMERIC(28,10), nulo, P2; > 0, em par com o título, exige `maturity_date`): título ligado para o valor pelo PU de resgate público (desde a 0040, ADR 0020).
- `holdings.tax_regime` (VARCHAR(16), nulo, P2; `regressive`, `exempt` ou `flat`, checks `tax_regime_valid` e `tax_regime_fixed_income`: só renda fixa e Tesouro em reais): tributação para o líquido estimado da renda fixa; Tesouro só `regressive` (validado na aplicação). Desde a 0054, ADR 0027, caso rf-001.
- `holdings.pension_plan` (VARCHAR(8), nulo, P2; `pgbl` ou `vgbl`) e `holdings.pension_regime` (VARCHAR(16), nulo, P2; `progressive` ou `regressive`; nulo = ainda não escolheu), desde a 0097: previdência privada, sempre na classe Fundos e em reais (checks `pension_plan_valid`, `pension_regime_valid`, `pension_regime_needs_plan` e `pension_is_fund`; caso previdencia-001).
- `holdings.fund_cnpj` (VARCHAR(14), nulo, P2) e `holdings.fund_quotas` (NUMERIC(28,10), nulo, P2; > 0), em par, desde a 0098: fundo no informe diário da CVM, só na classe Fundos e em reais (checks `fund_cnpj_valid`, `fund_pair`, `fund_quotas_positive` e `fund_is_fund`).
- `holdings.is_box` (BOOLEAN, P3) e `holdings.description` (VARCHAR(300), nulo, P2), desde a 0103: caixinha, só em reais e em `renda_fixa` (check), e para que ela é. A descrição recusa número de conta, como o nome (ADR 0053).
- `finance_transactions.tags` (VARCHAR(24)[], P2, em claro) e `finance_transactions.reconciled` (BOOLEAN, P3): etiquetas e "conferido" (desde a 0036).

## `user_asset_classes`

Classe escolhida pela pessoa para um ativo (preferência do usuário; o cadastro global de ativos, sem `user_id`, ainda não existe). Sem linha, vale a sugestão pelo código (`suggest_asset_class`).

| Coluna          | Tipo        | Nulo | PII | Descrição                                                                                                                                                                                     |
| --------------- | ----------- | ---- | --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| user_id         | UUID        | não  | P3  | Dono (PK, FK, cascade)                                                                                                                                                                        |
| ticker          | VARCHAR(12) | não  | P3  | Código do ativo (PK)                                                                                                                                                                          |
| asset_class     | VARCHAR(24) | não  | P3  | `acoes`, `fiis`, `etfs`, `bdrs`, `stocks`, `etfs_exterior`, `reits`, `renda_fixa`, `tesouro`, `fundos`, `cripto`, `caixa` ou `outros` (check; desde a 0003). Com classe criada, é a base dela |
| custom_class_id | UUID        | sim  | P3  | Classe criada pela pessoa (FK composta com `user_id`; apagar a classe limpa só esta coluna; desde a 0081)                                                                                     |

## `user_custom_classes`

Classe criada pela pessoa ([ADR 0035](../adr/0035-classes-criadas-pela-pessoa.md); desde a 0081). Separa pesos, metas e gráficos; imposto e proventos seguem `base_class`. Até 20 por pessoa (validado na aplicação).

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                          |
| ----------------------- | ----------- | ---- | --- | ---------------------------------------------------------------------------------- |
| id                      | UUID        | não  | P3  | Identificador                                                                      |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade)                                                                 |
| name                    | VARCHAR(40) | não  | P3  | Nome livre, único por pessoa e moeda; recusa CPF ou conta                          |
| currency                | VARCHAR(3)  | não  | P3  | `BRL` ou `USD` (check); não muda                                                   |
| base_class              | VARCHAR(24) | não  | P3  | Classe que manda no imposto (check, mesma lista de `user_asset_classes`); não muda |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                          |

## `custom_class_targets`

Meta de uma classe criada, em cada carteira (desde a 0081). Soma 100% junto com `allocation_targets` da mesma moeda.

| Coluna                  | Tipo         | Nulo | PII | Descrição                                              |
| ----------------------- | ------------ | ---- | --- | ------------------------------------------------------ |
| user_id                 | UUID         | não  | P3  | Dono (FK, cascade)                                     |
| portfolio_id            | UUID         | não  | P3  | Carteira (PK; FK composta com `user_id`, cascade)      |
| custom_class_id         | UUID         | não  | P3  | Classe criada (PK; FK composta com `user_id`, cascade) |
| target_pct              | NUMERIC(5,2) | não  | P2  | Meta em %, entre 0 e 100 (check)                       |
| created_at / updated_at | TIMESTAMPTZ  | não  | P3  | Auditoria                                              |

## `allocation_targets`

Meta de cada classe dentro do patrimônio de uma moeda (as metas de uma moeda somam 100%, validado na aplicação).

| Coluna       | Tipo         | Nulo | PII | Descrição                                                        |
| ------------ | ------------ | ---- | --- | ---------------------------------------------------------------- |
| user_id      | UUID         | não  | P3  | Dono (FK, cascade)                                               |
| portfolio_id | UUID         | não  | P3  | Carteira (PK) (FK composta com `user_id`, cascade; desde a 0010) |
| currency     | VARCHAR(3)   | não  | P3  | `BRL` ou `USD` (PK, check)                                       |
| asset_class  | VARCHAR(24)  | não  | P3  | Classe (PK, check)                                               |
| target_pct   | NUMERIC(5,2) | não  | P2  | Meta em %, entre 0 e 100 (check)                                 |

## Finanças (desde a 0020, ADR 0014)

Por pessoa (não por carteira de investimentos). FKs compostas `(user_id, ...)`: toda linha aponta para conta, categoria e importação da mesma pessoa. Apagar a conta da pessoa apaga tudo (cascade); exportação v15 (decifrada para a própria pessoa).

### `finance_accounts`

| Coluna                           | Tipo                 | Nulo | PII             | Descrição                                                                                                                                                                                                |
| -------------------------------- | -------------------- | ---- | --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id                               | UUID                 | não  | P3              | Identificador (único com `user_id`, alvo das FKs compostas)                                                                                                                                              |
| user_id                          | UUID                 | não  | P3              | Dono (FK, cascade)                                                                                                                                                                                       |
| name                             | VARCHAR(60)          | não  | P2              | Apelido (único por pessoa)                                                                                                                                                                               |
| institution                      | VARCHAR(20)          | não  | P3              | `inter`, `nubank`, `bradesco`, `itau`, `mercado_pago`, `rico`, `xp`, `amex`, `porto_seguro`, `caixa` ou `outra`                                                                                          |
| kind                             | VARCHAR(12)          | não  | P3              | `checking`, `savings`, `cash` ou `credit_card` (desde a 0021; check)                                                                                                                                     |
| currency                         | VARCHAR(3)           | não  | P3              | `BRL` ou `USD` (check)                                                                                                                                                                                   |
| opening_balance / opening_date   | NUMERIC(20,2) / DATE | não  | P2              | Saldo inicial e a data dele (conta corrente: saldo = inicial + lançamentos a partir da data; cartão: saldo = inicial + todos os lançamentos, o inicial é só a dívida que nenhum arquivo traz)            |
| number_last4                     | BYTEA                | sim  | **P1, cifrado** | 4 últimos dígitos da conta (AES-GCM, chave da pessoa)                                                                                                                                                    |
| number_mac                       | VARCHAR(64)          | sim  | P1 (HMAC)       | HMAC do número da conta sem zeros à esquerda (chave derivada da mestra e a pessoa): reconhece o OFX; o número nunca fica em claro. Único por pessoa (`uq_finance_accounts__user_id_number_mac`, parcial) |
| bank_balance / bank_balance_date | NUMERIC(20,2) / DATE | sim  | P2              | Saldo informado pelo último OFX, só para conferência                                                                                                                                                     |
| is_archived                      | BOOLEAN              | não  | P3              | Escondida das telas, mantida no histórico                                                                                                                                                                |
| closing_day / due_day            | SMALLINT             | sim  | P3              | Cartão (desde a 0021): dias de fechamento e vencimento, 1 a 31; obrigatórios só em cartão (check)                                                                                                        |
| credit_limit                     | NUMERIC(20,2)        | sim  | P2              | Cartão: limite (> 0)                                                                                                                                                                                     |
| payment_account_id               | UUID                 | sim  | P3              | Cartão: a conta que paga a fatura (da mesma pessoa: conferida na aplicação e por FK composta `(user_id, payment_account_id)` desde a 0031; a aplicação limpa o campo antes de apagar a conta)            |
| table_mapping                    | JSONB                | sim  | P3              | Colunas da planilha (CSV/XLSX) lembradas da última importação: nomes do cabeçalho, formato da data, sinal                                                                                                |

### `finance_categories`

| Coluna       | Tipo        | Nulo | PII | Descrição                                                                                                             |
| ------------ | ----------- | ---- | --- | --------------------------------------------------------------------------------------------------------------------- |
| id / user_id | UUID        | não  | P3  | Identificador e dono (cascade)                                                                                        |
| kind         | VARCHAR(8)  | não  | P3  | `expense` ou `income` (check)                                                                                         |
| name         | VARCHAR(40) | não  | P3  | Nome (único por pessoa e tipo); as padrão entram no primeiro acesso                                                   |
| is_neutral   | BOOLEAN     | não  | P3  | Fora dos totais de gasto e receita (desde a 0026)                                                                     |
| nature       | VARCHAR(9)  | sim  | P3  | Para que serve, só nas de gasto: `essential`, `lifestyle`, `growth`, `giving`, `fees` ou `owed` (check; desde a 0091) |
| pay_order    | SMALLINT    | sim  | P3  | Só nas de renda: o lugar na ordem de pagar os gastos, 0 = a primeira (ADR 0052, desde a 0102); nulo = a ordem do app  |

### `finance_subcategories`

Segundo nível, opcional, dentro de uma categoria (ADR 0043, desde a 0091). Apagar a categoria apaga as dela.

| Coluna                 | Tipo        | Nulo | Classificação | Descrição                                                       |
| ---------------------- | ----------- | ---- | ------------- | --------------------------------------------------------------- |
| id / user_id           | UUID        | não  | P3            | Identificador e dono (FK, cascade)                              |
| category_id            | UUID        | não  | P3            | A categoria (FK composta com `user_id`, cascade)                |
| name                   | VARCHAR(40) | não  | P3            | Nome, único na categoria                                        |
| nature                 | VARCHAR(9)  | sim  | P3            | Troca a da categoria; nulo = a mesma                            |
| is_fixed               | BOOLEAN     | não  | P3            | Os lançamentos dela são gasto fixo, salvo escolha no lançamento |
| created_at, updated_at | TIMESTAMPTZ | não  | P3            | Auditoria                                                       |

### `finance_imports`

| Coluna                           | Tipo                 | Nulo | PII       | Descrição                                                                                                                                             |
| -------------------------------- | -------------------- | ---- | --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| id / user_id / account_id        | UUID                 | não  | P3        | Importação, dono e conta (FK composta, cascade)                                                                                                       |
| file_name                        | VARCHAR(255)         | não  | P3        | Nome limpo do arquivo, com sequências de 3 dígitos ou mais (com ou sem separadores) trocadas por `****`: o número da conta e o CPF não ficam em claro |
| file_sha256                      | VARCHAR(64)          | não  | P3        | Hash do arquivo (único por conta: o mesmo arquivo responde "já importado")                                                                            |
| rows_read / rows_inserted        | INTEGER              | não  | P3        | Contagens                                                                                                                                             |
| saved_number_mac                 | VARCHAR(64)          | sim  | P1 (HMAC) | O HMAC do número da conta que esta importação gravou: desfazer o esquece, só se a conta ainda tiver esse número                                       |
| bank_balance / bank_balance_date | NUMERIC(20,2) / DATE | sim  | P2        | Saldo informado pelo banco no arquivo (desde a 0027)                                                                                                  |

### `finance_transactions`

| Coluna          | Tipo          | Nulo | PII             | Descrição                                                                                                                                                                   |
| --------------- | ------------- | ---- | --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id / user_id    | UUID          | não  | P3              | Identificador e dono                                                                                                                                                        |
| account_id      | UUID          | não  | P3              | Conta (FK composta, cascade)                                                                                                                                                |
| import_id       | UUID          | sim  | P3              | Importação de origem (FK composta, cascade: desfazer apaga)                                                                                                                 |
| posted_on       | DATE          | não  | P2              | Data do lançamento                                                                                                                                                          |
| amount          | NUMERIC(20,2) | não  | P2              | Valor com sinal (saída negativa), na moeda da conta; ≠ 0 (check)                                                                                                            |
| description     | BYTEA         | não  | **P1, cifrado** | Descrição (PIX traz nome de terceiros)                                                                                                                                      |
| note            | BYTEA         | sim  | **P1, cifrado** | Observação da pessoa                                                                                                                                                        |
| category_id     | UUID          | sim  | P3              | Categoria (FK composta)                                                                                                                                                     |
| category_source | VARCHAR(6)    | sim  | P3              | `rule`, `manual` (nunca trocada por regra) ou `auto` (a de sempre, posta ao importar; desde a 0092)                                                                         |
| origin          | VARCHAR(6)    | não  | P3              | `manual`, `ofx`, `table` (planilha, desde a 0021) ou `bank` (Open Finance, desde a 0094)                                                                                    |
| dedupe_key      | VARCHAR(64)   | não  | P3              | HMAC (chave da pessoa) de `origem                                                                                                                                           | fitid | FITID`(ou o identificador da linha da planilha) ou de`origem | data | valor | descrição | ordem`; `origem`=`ofx`, `table`ou`manual`. Único por conta. OFX e planilha da mesma operação não se reconhecem |
| own_share       | NUMERIC(20,2) | sim  | P2              | Gasto dividido: a parte da pessoa, sem sinal, menor que o valor (ADR 0039)                                                                                                  |
| paid_by_id      | UUID          | sim  | P3              | Só no gasto: a renda que a pessoa disse que o pagou (FK composta; apagar a renda desfaz; ADR 0052, desde a 0102). Não muda total                                            |
| invoice_month   | DATE          | sim  | P3              | Só no cartão: dia 1º do mês em que vence a fatura que a pessoa escolheu, a anterior ou a seguinte (ADR 0052, desde a 0104). Nulo = a do fechamento. Não muda o mês do gasto |
| title           | BYTEA         | sim  | **P1, cifrado** | O nome que a pessoa deu ("Aspirador"); a descrição do banco não muda (ADR 0040)                                                                                             |
| transfer_id     | UUID          | sim  | P3              | O mesmo nos dois lados de uma transferência                                                                                                                                 |
| subcategory_id  | UUID          | sim  | P3              | Subcategoria, sempre da mesma categoria (FK composta; desde a 0091)                                                                                                         |
| is_fixed        | BOOLEAN       | sim  | P3              | Gasto fixo; nulo = vale o da subcategoria (desde a 0091)                                                                                                                    |

- **Índices:** `(user_id, posted_on)`, `(account_id, posted_on)`, `import_id`, `(user_id, transfer_id)` parcial (só transferências); único `(account_id, dedupe_key)`.

### `finance_rules`

| Coluna                  | Tipo          | Nulo | PII             | Descrição                                                    |
| ----------------------- | ------------- | ---- | --------------- | ------------------------------------------------------------ |
| id / user_id            | UUID          | não  | P3              | Identificador e dono                                         |
| pattern                 | BYTEA         | não  | **P1, cifrado** | Texto normalizado ("descrição contém"); costuma trazer nomes |
| category_id             | UUID          | não  | P3              | Categoria (FK composta)                                      |
| account_id              | UUID          | sim  | P3              | Só nesta conta (FK composta, cascade)                        |
| min_amount / max_amount | NUMERIC(20,2) | sim  | P3              | Faixa de valor absoluto (check: mín ≤ máx)                   |
| title                   | BYTEA         | sim  | **P1, cifrado** | Nome que a regra põe (desde a 0092)                          |
| subcategory_id          | UUID          | sim  | P3              | Subcategoria que a regra põe (FK composta; desde a 0092)     |
| tags                    | VARCHAR[]     | não  | P3              | Etiquetas que a regra põe (desde a 0092)                     |
| reconciled              | BOOLEAN       | não  | P3              | A regra marca como conferido (desde a 0092)                  |

### `finance_bank_access`

As chaves da pessoa na Pluggy (Open Finance, ADR 0046, desde a 0094). Só existe para quem ligou.

| Coluna                    | Tipo        | Nulo | PII             | Descrição                                             |
| ------------------------- | ----------- | ---- | --------------- | ----------------------------------------------------- |
| user_id                   | UUID        | não  | P3              | Dono (PK e FK, cascade)                               |
| client_id / client_secret | BYTEA       | não  | **P1, cifrado** | Chaves da Pluggy; nunca saem na API nem na exportação |
| created_at / updated_at   | TIMESTAMPTZ | não  | P3              | Auditoria                                             |

### `finance_bank_boxes`

O total das caixinhas na última leitura do Open Finance, uma linha por banco e taxa (ADR 0053, desde a 0103). Trocado inteiro a cada leitura boa; desligar o Open Finance apaga.

| Coluna                 | Tipo          | Nulo | Classificação | Descrição                                     |
| ---------------------- | ------------- | ---- | ------------- | --------------------------------------------- |
| id / user_id           | UUID          | não  | P3            | Identificador e dono (FK, cascade)            |
| bank                   | VARCHAR(60)   | não  | P3            | De que banco (desde a 0105; antes, só Nubank) |
| cdi_pct                | NUMERIC(9,4)  | sim  | P3            | % do CDI; nulo = o banco não disse            |
| gross / net            | NUMERIC(20,2) | não  | P2            | Antes e depois do imposto, em reais           |
| deposits               | INTEGER       | não  | P3            | Quantos depósitos somam                       |
| seen_at                | TIMESTAMPTZ   | não  | P3            | Quando foi lido                               |
| created_at, updated_at | TIMESTAMPTZ   | não  | P3            | Auditoria                                     |

### `finance_bank_links`

Uma conta do banco ligada a uma conta de Finanças (desde a 0094).

| Coluna                  | Tipo        | Nulo | PII             | Descrição                                                           |
| ----------------------- | ----------- | ---- | --------------- | ------------------------------------------------------------------- |
| id / user_id            | UUID        | não  | P3              | Identificador e dono (FK, cascade)                                  |
| account_id              | UUID        | não  | P3              | Conta que recebe (FK composta, cascade); uma ligação por conta      |
| item_id / external_id   | BYTEA       | não  | **P1, cifrado** | Códigos da conexão e da conta na Pluggy                             |
| external_mac            | VARCHAR(64) | não  | P2              | HMAC do código da conta: a mesma não liga duas vezes                |
| bank                    | VARCHAR(60) | não  | P2              | Nome do banco                                                       |
| since                   | DATE        | não  | P2              | Nada antes deste dia é buscado                                      |
| status                  | VARCHAR(6)  | não  | P3              | `ok`, `renew` (autorização vencida ou chaves recusadas) ou `failed` |
| synced_at / tried_at    | TIMESTAMPTZ | não  | P3              | Última leitura boa e última tentativa                               |
| created_at / updated_at | TIMESTAMPTZ | não  | P3              | Auditoria                                                           |

### `finance_budgets`

Orçamento por categoria de gasto (Finanças F3, desde a 0022), em reais.

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                                                                                   |
| ----------------------- | ------------- | ---- | --- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| id / user_id            | UUID          | não  | P3  | Identificador e dono (FK, cascade)                                                                                                          |
| category_id             | UUID          | não  | P3  | Categoria de gasto (FK composta, cascade: apagar a categoria apaga o orçamento)                                                             |
| month                   | DATE          | sim  | P2  | Nulo = padrão de todo mês; preenchido = exceção daquele mês (dia 1º, check). Únicos parciais: um padrão e uma exceção por mês por categoria |
| amount                  | NUMERIC(20,2) | não  | P2  | Valor do mês (check: > 0)                                                                                                                   |
| carry_from              | DATE          | sim  | P2  | Só no padrão: mês (dia 1º) desde quando a sobra passa para o seguinte; nulo = não passa (desde a 0093)                                      |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                                                                                   |

### `finance_budget_groups`

Grupo do orçamento por % da receita do mês (estilo AUVP, desde a 0061), criado pela pessoa. A meta em reais não é gravada: sai da % e da receita do mês.

| Coluna                  | Tipo         | Nulo | PII | Descrição                                                                 |
| ----------------------- | ------------ | ---- | --- | ------------------------------------------------------------------------- |
| id / user_id            | UUID         | não  | P3  | Identificador e dono (FK, cascade)                                        |
| name                    | VARCHAR(40)  | não  | P3  | Nome escolhido pela pessoa (único por pessoa; check de 1 a 40 caracteres) |
| percent                 | NUMERIC(5,2) | não  | P2  | Parte da receita do mês (check: acima de 0 e até 100)                     |
| created_at / updated_at | TIMESTAMPTZ  | não  | P3  | Auditoria                                                                 |

### `finance_budget_group_members`

Categoria de gasto dentro de um grupo (desde a 0061): no máximo um grupo por categoria.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                           |
| ----------------------- | ----------- | ---- | --- | ----------------------------------------------------------------------------------- |
| id / user_id            | UUID        | não  | P3  | Identificador e dono (FK, cascade)                                                  |
| group_id                | UUID        | não  | P3  | Grupo (FK composta com `user_id`, cascade: apagar o grupo solta as categorias)      |
| category_id             | UUID        | não  | P3  | Categoria (FK composta, cascade; único por pessoa: a categoria fica em um só grupo) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                           |

### `finance_forecasts`

Gasto previsto (Finanças F3b, desde a 0023), em reais: a cada N meses a partir de um mês, ou só uma vez.

| Coluna                  | Tipo          | Nulo | PII             | Descrição                                                                                         |
| ----------------------- | ------------- | ---- | --------------- | ------------------------------------------------------------------------------------------------- |
| id / user_id            | UUID          | não  | P3              | Identificador e dono (FK, cascade)                                                                |
| category_id             | UUID          | não  | P3              | Categoria de gasto (FK composta, sem cascade: apagar a categoria leva a previsão para a de sobra) |
| name                    | BYTEA         | não  | **P1, cifrado** | Nome da previsão ("escola da Ana"); costuma trazer nomes                                          |
| amount                  | NUMERIC(20,2) | não  | P2              | Valor previsto por ocorrência (check: > 0)                                                        |
| start_month             | DATE          | não  | P2              | Mês âncora (dia 1º, check)                                                                        |
| every_months            | SMALLINT      | sim  | P3              | A cada quantos meses (check: 1 a 60); nulo = só uma vez no mês âncora                             |
| end_month               | DATE          | sim  | P2              | Último mês em que acontece (dia 1º, não antes do início, check)                                   |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3              | Auditoria                                                                                         |

### `finance_recurring`

Lançamento recorrente (aluguel, internet, assinatura; desde a 0062): o modelo que a pessoa cria. Nada é lançado sozinho; cada mês é uma decisão dela, registrada em `finance_recurring_months`.

| Coluna                  | Tipo          | Nulo | PII             | Descrição                                                                                                                  |
| ----------------------- | ------------- | ---- | --------------- | -------------------------------------------------------------------------------------------------------------------------- |
| id / user_id            | UUID          | não  | P3              | Identificador e dono (FK, cascade; único `(user_id, id)` para as FKs compostas)                                            |
| account_id              | UUID          | não  | P3              | Conta (FK composta com `user_id`, cascade: apagar a conta apaga o modelo)                                                  |
| category_id             | UUID          | sim  | P3              | Categoria (FK composta, sem cascade: apagar a categoria leva o modelo para a de sobra); nulo = as regras decidem ao lançar |
| description             | BYTEA         | não  | **P1, cifrado** | Descrição ("Aluguel apto 12"); costuma trazer nomes                                                                        |
| amount                  | NUMERIC(20,2) | não  | P2              | Valor com sinal (saída negativa; check: diferente de zero)                                                                 |
| day_of_month            | SMALLINT      | não  | P3              | Dia previsto (check: 1 a 31; em mês mais curto vale o último dia)                                                          |
| every_months            | SMALLINT      | não  | P3              | A cada quantos meses (check: 1 a 60)                                                                                       |
| start_month             | DATE          | não  | P2              | Primeiro mês (dia 1º, check)                                                                                               |
| end_month               | DATE          | sim  | P2              | Último mês em que acontece (dia 1º, não antes do início, check)                                                            |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3              | Auditoria                                                                                                                  |

### `finance_recurring_months`

O que a pessoa fez com um mês de um modelo (desde a 0062). Sem linha, o mês está em aberto; "já está nos lançamentos" não é gravado, sai da comparação com os lançamentos do mês.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                                                                                |
| ----------------------- | ----------- | ---- | --- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| id / user_id            | UUID        | não  | P3  | Identificador e dono (FK, cascade)                                                                                                       |
| recurring_id            | UUID        | não  | P3  | Modelo (FK composta com `user_id`, cascade); único `(user_id, recurring_id, month)`: um registro por mês, o que impede lançar duas vezes |
| month                   | DATE        | não  | P2  | O mês (dia 1º, check)                                                                                                                    |
| status                  | VARCHAR(7)  | não  | P3  | `posted` (virou lançamento) ou `skipped` (pulado) (check)                                                                                |
| transaction_id          | UUID        | sim  | P3  | O lançamento criado (FK composta, cascade: apagar o lançamento reabre o mês); preenchido só em `posted` (check)                          |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                                                                                |

### `finance_transaction_parts`

O que, numa compra, é de outra categoria (ADR 0043, desde a 0091). O resto fica na categoria do lançamento; a soma das partes é menor que o valor (conferida no app).

| Coluna                       | Tipo          | Nulo      | Classificação | Descrição                                         |
| ---------------------------- | ------------- | --------- | ------------- | ------------------------------------------------- |
| id / user_id                 | UUID          | não       | P3            | Identificador e dono (FK, cascade)                |
| transaction_id               | UUID          | não       | P3            | O lançamento (FK composta com `user_id`, cascade) |
| category_id / subcategory_id | UUID          | não / sim | P3            | Para onde vai a parte (FKs compostas)             |
| amount                       | NUMERIC(20,2) | não       | P2            | Quanto, sem sinal, maior que zero                 |
| created_at, updated_at       | TIMESTAMPTZ   | não       | P3            | Auditoria                                         |

### `finance_reimbursements`

Quanto de uma entrada devolve um gasto (ADR 0039). Apagar um dos lançamentos apaga a ligação.

| Coluna                 | Tipo          | Nulo | Classificação | Descrição                                                          |
| ---------------------- | ------------- | ---- | ------------- | ------------------------------------------------------------------ |
| id                     | UUID          | não  | P3            | Identificador                                                      |
| user_id                | UUID          | não  | P3            | A pessoa; faz parte das FKs dos dois lançamentos                   |
| expense_id             | UUID          | não  | P3            | O gasto (`finance_transactions`)                                   |
| income_id              | UUID          | não  | P3            | A entrada; a dupla gasto e entrada é única                         |
| amount                 | NUMERIC(20,2) | não  | P2            | Quanto foi devolvido, maior que zero, na moeda dos dois            |
| who                    | BYTEA         | sim  | P1            | Quem pagou, cifrado (desde a 0106); nulo quando a pessoa não disse |
| created_at, updated_at | TIMESTAMPTZ   | não  | P3            | Quando ligou                                                       |

### `finance_receivables`

Dinheiro a receber de alguém e o dia de cobrar (ADR 0040, desde a 0088). Com `expense_id`, o valor é o que falta do gasto dividido; sem ele, o digitado, em reais (check: um ou outro).

| Coluna                 | Tipo          | Nulo | Classificação   | Descrição                                                                                                              |
| ---------------------- | ------------- | ---- | --------------- | ---------------------------------------------------------------------------------------------------------------------- |
| id / user_id           | UUID          | não  | P3              | Identificador e dono (FK, cascade)                                                                                     |
| expense_id             | UUID          | sim  | P3              | O gasto dividido (FK composta com `user_id`, cascade); vários por gasto desde a 0091                                   |
| share                  | NUMERIC(20,2) | sim  | P2              | Quanto esta pessoa deve do gasto (desde a 0091); nulo = tudo o que falta                                               |
| who                    | BYTEA         | não  | **P1, cifrado** | Quem deve (nome de terceiro)                                                                                           |
| note                   | BYTEA         | sim  | **P1, cifrado** | Motivo                                                                                                                 |
| amount                 | NUMERIC(20,2) | sim  | P2              | Só no avulso, maior que zero                                                                                           |
| remind_on              | DATE          | não  | P3              | O dia de cobrar                                                                                                        |
| monthly                | BOOLEAN       | não  | P3              | Avulso que repete: ao receber, vai para o mês seguinte                                                                 |
| settled_on             | DATE          | sim  | P3              | Quando recebeu o avulso                                                                                                |
| given_up_on            | DATE          | sim  | P3              | Quando desistiu de receber (desde a 0090). No gasto dividido, `amount` guarda a parte que voltou a ser gasto da pessoa |
| details                | BYTEA         | sim  | **P1, cifrado** | Observações (desde a 0095)                                                                                             |
| lent_on                | DATE          | sim  | P3              | Avulso: quando o dinheiro saiu (desde a 0095)                                                                          |
| due_on                 | DATE          | sim  | P3              | Até quando combinaram de pagar (desde a 0095)                                                                          |
| income_id              | UUID          | sim  | P3              | A entrada que quitou o avulso (FK composta; apagar a entrada só desfaz a ligação; desde a 0095)                        |
| created_at, updated_at | TIMESTAMPTZ   | não  | P3              | Auditoria                                                                                                              |

### `finance_payables`

O que a pessoa deve a alguém que comprou por ela, em reais, e o lançamento que pagou (desde a 0111). Anotar não muda os totais: o gasto é o pagamento.

| Coluna                 | Tipo          | Nulo | Classificação   | Descrição                                                                     |
| ---------------------- | ------------- | ---- | --------------- | ----------------------------------------------------------------------------- |
| id / user_id           | UUID          | não  | P3              | Identificador e dono (FK, cascade)                                            |
| who                    | BYTEA         | não  | **P1, cifrado** | A quem deve (nome de terceiro)                                                |
| note                   | BYTEA         | sim  | **P1, cifrado** | O que foi comprado                                                            |
| amount                 | NUMERIC(20,2) | não  | P2              | Quanto deve, maior que zero; pago em partes, cada parte é uma linha           |
| bought_on              | DATE          | sim  | P3              | O dia da compra                                                               |
| remind_on              | DATE          | sim  | P3              | Quando lembrar de pagar; nulo = sem lembrete                                  |
| paid_on                | DATE          | sim  | P3              | Quando pagou                                                                  |
| payment_id             | UUID          | sim  | P3              | O lançamento que pagou (FK composta; apagar o lançamento só desfaz a ligação) |
| created_at, updated_at | TIMESTAMPTZ   | não  | P3              | Auditoria                                                                     |

### `finance_income_credits`

A parte de uma entrada que alguém adiantou, ou que pagou um avulso (ADR 0051, desde a 0101). Os totais descontam este valor da entrada.

| Coluna                 | Tipo          | Nulo | Classificação   | Descrição                                                                                     |
| ---------------------- | ------------- | ---- | --------------- | --------------------------------------------------------------------------------------------- |
| id / user_id           | UUID          | não  | P3              | Identificador e dono (FK, cascade)                                                            |
| income_id              | UUID          | não  | P3              | A entrada (FK composta com `user_id`, cascade)                                                |
| purchase_id            | UUID          | sim  | P3              | A última parcela paga da compra que o crédito espera (FK composta; apagar só solta o crédito) |
| receivable_id          | UUID          | sim  | P3              | O avulso que esta parte pagou (FK; apagar só desfaz a ligação)                                |
| who                    | BYTEA         | não  | **P1, cifrado** | Quem adiantou (nome de terceiro)                                                              |
| amount                 | NUMERIC(20,2) | não  | P2              | Quanto ainda não foi usado, maior que zero, em reais                                          |
| is_spent               | BOOLEAN       | não  | P3              | Já pagou um avulso: não é crédito a usar                                                      |
| created_at, updated_at | TIMESTAMPTZ   | não  | P3              | Auditoria                                                                                     |

### `finance_box_uses`

Uma compra paga com um resgate da caixinha (ADR 0040, desde a 0088). Não muda nenhum total.

| Coluna                 | Tipo        | Nulo | Classificação | Descrição                                            |
| ---------------------- | ----------- | ---- | ------------- | ---------------------------------------------------- |
| id / user_id           | UUID        | não  | P3            | Identificador e dono (FK, cascade)                   |
| withdrawal_id          | UUID        | não  | P3            | O resgate (FK composta com `user_id`, cascade)       |
| expense_id             | UUID        | não  | P3            | A compra (FK composta com `user_id`, cascade); única |
| created_at, updated_at | TIMESTAMPTZ | não  | P3            | Auditoria                                            |

### `finance_balance_checks`

O saldo que a pessoa viu no banco, para conferir com o do app (ADR 0041, desde a 0089). Um por conta e mês; se bate é derivado na leitura.

| Coluna                 | Tipo          | Nulo | Classificação | Descrição                                                       |
| ---------------------- | ------------- | ---- | ------------- | --------------------------------------------------------------- |
| id / user_id           | UUID          | não  | P3            | Identificador e dono (FK, cascade)                              |
| account_id             | UUID          | não  | P3            | A conta (FK composta com `user_id`, cascade); única com `month` |
| month                  | DATE          | não  | P3            | Dia 1º do mês conferido (check)                                 |
| checked_on             | DATE          | não  | P3            | O dia do saldo, dentro do mês (check)                           |
| balance                | NUMERIC(20,2) | não  | P2            | Quanto o banco mostrava; pode ser negativo                      |
| created_at, updated_at | TIMESTAMPTZ   | não  | P3            | Auditoria                                                       |

### `finance_invoice_checks`

O total da fatura que a pessoa viu no banco (ADR 0054, desde a 0106). Um por cartão e mês do vencimento; se bate é derivado na leitura.

| Coluna                 | Tipo          | Nulo | Classificação | Descrição                                                        |
| ---------------------- | ------------- | ---- | ------------- | ---------------------------------------------------------------- |
| id / user_id           | UUID          | não  | P3            | Identificador e dono (FK, cascade)                               |
| account_id             | UUID          | não  | P3            | O cartão (FK composta com `user_id`, cascade); único com `month` |
| month                  | DATE          | não  | P3            | Dia 1º do mês do vencimento (check)                              |
| total                  | NUMERIC(20,2) | não  | P2            | Quanto o banco mostrava                                          |
| created_at, updated_at | TIMESTAMPTZ   | não  | P3            | Auditoria                                                        |

### `finance_split_rules`

Divisão de sempre: gastos novos de uma loja ou de um cartão chegam divididos (ADR 0054, desde a 0106).

| Coluna                 | Tipo         | Nulo | Classificação | Descrição                                                                                   |
| ---------------------- | ------------ | ---- | ------------- | ------------------------------------------------------------------------------------------- |
| id / user_id           | UUID         | não  | P3            | Identificador e dono (FK, cascade)                                                          |
| who                    | BYTEA        | não  | P1            | Com quem divide, cifrado                                                                    |
| pattern                | BYTEA        | sim  | P1            | O texto da loja, cifrado; nulo vale para o cartão inteiro                                   |
| account_id             | UUID         | sim  | P3            | A conta ou cartão (FK composta com `user_id`, cascade); loja ou conta é obrigatória (check) |
| own_pct                | NUMERIC(5,2) | não  | P2            | Quanto é da pessoa, de 0 a menos de 100 (check)                                             |
| created_at, updated_at | TIMESTAMPTZ  | não  | P3            | Auditoria                                                                                   |

### `finance_entry_changes`

O que mudou em cada lançamento, um campo por linha (ADR 0055, desde a 0107). Quem escreve é um gatilho em `finance_transactions`.

| Coluna         | Tipo        | Nulo | Classificação | Descrição                                                                   |
| -------------- | ----------- | ---- | ------------- | --------------------------------------------------------------------------- |
| id             | BIGINT      | não  | P3            | Sequência do banco: a ordem em que mudou                                    |
| user_id        | UUID        | não  | P3            | Dono (FK, cascade)                                                          |
| transaction_id | UUID        | não  | P3            | O lançamento (FK composta com `user_id`, cascade)                           |
| changed_at     | TIMESTAMPTZ | não  | P3            | Quando mudou                                                                |
| field          | VARCHAR(16) | não  | P3            | A coluna que mudou                                                          |
| before / after | TEXT        | sim  | P2            | Antes e depois; nulos nos textos cifrados, dos quais só se sabe que mudaram |

### `finance_closed_months`

Mês fechado pela pessoa (ADR 0041, desde a 0089). Reabrir apaga a linha.

| Coluna                 | Tipo        | Nulo | Classificação | Descrição                               |
| ---------------------- | ----------- | ---- | ------------- | --------------------------------------- |
| id / user_id           | UUID        | não  | P3            | Identificador e dono (FK, cascade)      |
| month                  | DATE        | não  | P3            | Dia 1º do mês (check); único por pessoa |
| created_at, updated_at | TIMESTAMPTZ | não  | P3            | Auditoria                               |

### `finance_attachments`

Comprovante (PDF ou imagem) de um lançamento de Finanças (desde a 0043). O nome do arquivo enviado não é guardado; o download usa `comprovante-<id>.<extensão>`.

| Coluna                  | Tipo        | Nulo | PII             | Descrição                                                                                                                                        |
| ----------------------- | ----------- | ---- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| id / user_id            | UUID        | não  | P3              | Identificador e dono (FK, cascade)                                                                                                               |
| transaction_id          | UUID        | não  | P3              | Lançamento (FK composta com `user_id` sobre o único `(user_id, id)` de `finance_transactions`, cascade: apagar o lançamento apaga o comprovante) |
| kind                    | VARCHAR(4)  | não  | P3              | `pdf`, `png`, `jpeg` ou `webp`, lido dos primeiros bytes (check)                                                                                 |
| size_bytes              | INTEGER     | não  | P3              | Tamanho original (check: 1 a 2 MB)                                                                                                               |
| content                 | BYTEA       | não  | **P1, cifrado** | O arquivo, cifrado com a chave da pessoa (AES-256-GCM, contexto `finance_attachments.content:<pessoa>`); só carregado no download                |
| created_at / updated_at | TIMESTAMPTZ | não  | P3              | Auditoria                                                                                                                                        |

## `financial_goals`

Metas salvas da pessoa, em reais (desde a 0025): patrimônio líquido ou renda passiva por mês.

| Coluna                  | Tipo          | Nulo | PII | Descrição                               |
| ----------------------- | ------------- | ---- | --- | --------------------------------------- |
| user_id                 | UUID          | não  | P3  | Dono (FK, cascade; PK com `kind`)       |
| kind                    | VARCHAR(16)   | não  | P3  | `net_worth` ou `passive_income` (check) |
| target                  | NUMERIC(20,2) | não  | P2  | Valor da meta (check: > 0)              |
| target_month            | DATE          | sim  | P3  | Mês-alvo (dia 1º, check)                |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                               |

## `asset_groups`

Proventos agrupados à mão (desde a 0057, ADR 0029): nos totais de proventos, `ticker` conta com `parent_ticker`. Sem linha aqui, vale o agrupamento automático pela raiz do código (direito ou recibo de subscrição com o principal). Por pessoa; vale em todas as carteiras dela. Só a visão muda: nenhuma linha do ledger é alterada.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                 |
| ----------------------- | ----------- | ---- | --- | --------------------------------------------------------- |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; PK com `ticker`)                       |
| ticker                  | VARCHAR(12) | não  | P3  | Código agrupado (ex.: HGLG13)                             |
| parent_ticker           | VARCHAR(12) | não  | P3  | Principal (ex.: HGLG11); igual a `ticker` = fica separado |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                 |

- **LGPD:** exportação v40 (`asset_groups`); apagar a conta apaga (cascade).

## `subscription_rights`

Movimentos de direitos e recibos de subscrição lidos do extrato de Movimentação da B3 (desde a 0058, ADR 0030). Ficam **fora do ledger**: só alimentam a posição de direitos em Posições; não entram em preço médio nem alocação; a venda de direitos entra no IR mensal (caso direitos-001).

| Coluna                  | Tipo           | Nulo | PII | Descrição                                                                             |
| ----------------------- | -------------- | ---- | --- | ------------------------------------------------------------------------------------- |
| id                      | UUID           | não  | P3  | Identificador                                                                         |
| user_id                 | UUID           | não  | P3  | Dono (FK, cascade)                                                                    |
| portfolio_id            | UUID           | não  | P3  | Carteira (FK composta com `user_id`, cascade)                                         |
| import_id               | UUID           | não  | P3  | Importação de origem (FK composta com a carteira, cascade: desfazer apaga)            |
| move_date               | DATE           | não  | P3  | Data da linha do extrato                                                              |
| ticker                  | VARCHAR(12)    | não  | P3  | Código do direito ou recibo (ex.: HGLG12, HGLG13)                                     |
| kind                    | VARCHAR(16)    | não  | P3  | `received`, `bought`, `sold`, `exercised`, `lapsed`, `receipt` ou `converted` (check) |
| quantity                | NUMERIC(28,10) | não  | P3  | Quantidade (> 0)                                                                      |
| unit_price              | NUMERIC(20,8)  | sim  | P3  | Preço da compra ou venda, quando o extrato traz (> 0)                                 |
| dedupe_key              | VARCHAR(64)    | não  | P3  | Chave de deduplicação, única por carteira                                             |
| created_at / updated_at | TIMESTAMPTZ    | não  | P3  | Auditoria                                                                             |

- **Índices:** (`user_id`, `portfolio_id`, `move_date`) e `import_id`.
- **LGPD:** exportação v41 (`subscription_rights`); apagar a conta, a carteira ou a importação apaga (cascade).

## `loan_exits`

Ações que saíram sem preço no extrato da B3 (empréstimo) e não voltaram no mesmo arquivo (desde a 0100, ADR 0049). Ficam **fora do ledger**: só servem para perguntar se uma compra igual depois é a volta.

| Coluna                  | Tipo           | Nulo | PII | Descrição                                                                  |
| ----------------------- | -------------- | ---- | --- | -------------------------------------------------------------------------- |
| id                      | UUID           | não  | P3  | Identificador                                                              |
| user_id                 | UUID           | não  | P3  | Dono (FK, cascade)                                                         |
| portfolio_id            | UUID           | não  | P3  | Carteira (FK composta com `user_id`, cascade)                              |
| import_id               | UUID           | não  | P3  | Importação de origem (FK composta com a carteira, cascade: desfazer apaga) |
| exit_date               | DATE           | não  | P3  | Dia da saída no extrato                                                    |
| ticker                  | VARCHAR(12)    | não  | P3  | Código no arquivo                                                          |
| quantity                | NUMERIC(28,10) | não  | P3  | Quantidade (> 0)                                                           |
| dedupe_key              | VARCHAR(64)    | não  | P3  | Chave de deduplicação, única por carteira                                  |
| created_at / updated_at | TIMESTAMPTZ    | não  | P3  | Auditoria                                                                  |

- **Índices:** (`user_id`, `portfolio_id`) e `import_id`.
- **LGPD:** exportação v77 (`loan_exits`); apagar a conta, a carteira ou a importação apaga (cascade).

## `ticker_aliases`

Troca de código do ativo, de-para (desde a 0018, ADR 0013): "o código antigo agora é o novo", 1 para 1. Por pessoa; vale em todas as carteiras dela e nas importações futuras.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                |
| ----------------------- | ----------- | ---- | --- | ---------------------------------------- |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; PK com `old_ticker`)  |
| old_ticker              | VARCHAR(12) | não  | P3  | Código antigo                            |
| new_ticker              | VARCHAR(12) | não  | P3  | Código novo (diferente do antigo, check) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                |

- **Linhas trocadas:** `trades`, `corporate_events` e `income_events` ganham `ticker_before` (VARCHAR(12), nulo): o código com que a linha entrou, quando o código de hoje é outro. O código de hoje é sempre recalculado dele pelas trocas (`resolve`). A `dedupe_key` não muda.
- **LGPD:** exportação v13 (`ticker_aliases` e `ticker_before` nas linhas); apagar a conta apaga (cascade). O downgrade da 0018 volta cada linha ao código original antes de apagar a coluna (classe, cadastro e teto juntados não voltam).

## `user_asset_profiles`

Cadastro do ativo para a distribuição da carteira (desde a 0016, ADR 0012). Por pessoa, como a classe escolhida.

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                                                                                       |
| ----------------------- | ------------- | ---- | --- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| user_id                 | UUID          | não  | P3  | Dono (FK, cascade; PK com `ticker`)                                                                                                             |
| ticker                  | VARCHAR(12)   | não  | P3  | Código do ativo                                                                                                                                 |
| sector                  | VARCHAR(60)   | sim  | P3  | Setor (ramo): digitado ou sugerido pela B3                                                                                                      |
| segment                 | VARCHAR(60)   | sim  | P3  | Segmento: digitado ou sugerido pela B3 (ações)                                                                                                  |
| category                | VARCHAR(40)   | sim  | P3  | Categoria da pessoa (nome livre; recusa CPF ou conta): só agrupa a distribuição, sem efeito em imposto nem em metas; desde a 0080               |
| manager                 | VARCHAR(80)   | sim  | P3  | Gestora: digitada ou dos dados abertos da CVM (FIIs)                                                                                            |
| administrator           | VARCHAR(80)   | sim  | P3  | Administrador: digitado ou dos dados abertos da CVM (FIIs); desde a 0017                                                                        |
| region                  | VARCHAR(13)   | sim  | P3  | `nacional` ou `internacional` escolhida; nulo = automática pela classe e moeda (check)                                                          |
| cnpj                    | VARCHAR(14)   | sim  | P3  | CNPJ da empresa ou do fundo, 14 posições sem pontuação, dígitos conferidos (também alfanumérico); lista fixa, CVM, B3 ou digitado; desde a 0052 |
| legal_name              | VARCHAR(120)  | sim  | P3  | Razão social (fonte pagadora na declaração): CVM, B3 ou digitada; desde a 0052                                                                  |
| notes                   | VARCHAR(1000) | sim  | P2  | Anotações livres da pessoa sobre o ativo (texto dela; recusa CPF ou conta); desde a 0059                                                        |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                                                                                       |

- **LGPD:** exportação v12 (`asset_profiles`; `cnpj` e `legal_name` desde a v35; `notes` desde a v42; `category` desde a v58); apagar a conta apaga (cascade). CNPJ de empresa ou fundo é dado público, não pessoal.

## `user_asset_settings`

Preço teto e meta dentro da classe que a pessoa definiu para um ativo (desde a 0005). Só para ativos que ela já negociou. Linha sem teto e sem meta não existe (é apagada).

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                                                                    |
| ----------------------- | ------------- | ---- | --- | ---------------------------------------------------------------------------------------------------------------------------- |
| user_id                 | UUID          | não  | P3  | Dono (FK, cascade)                                                                                                           |
| portfolio_id            | UUID          | não  | P3  | Carteira (PK) (FK composta com `user_id`, cascade; desde a 0010)                                                             |
| ticker                  | VARCHAR(12)   | não  | P3  | Código do ativo (PK)                                                                                                         |
| currency                | VARCHAR(3)    | não  | P3  | Moeda do ativo quando a linha foi gravada; o teto vale nela (check `BRL`/`USD`)                                              |
| ceiling_price           | NUMERIC(20,8) | sim  | P2  | Preço teto por cota/ação; > 0 (check). Sugestão Bazin nunca é gravada sozinha                                                |
| target_class            | VARCHAR(24)   | sim  | P3  | Classe a que a meta pertence (check, mesma lista de `user_asset_classes`). Se a classe do ativo mudar, a meta deixa de valer |
| target_custom_class_id  | UUID          | sim  | P3  | Classe criada a que a meta pertence (FK composta com `user_id`; exige `target_class`, a base dela; desde a 0081)             |
| target_pct              | NUMERIC(5,2)  | sim  | P2  | Meta do ativo em % da classe, entre 0 e 100 (check); as metas de uma classe e moeda somam 100% (validado na aplicação)       |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                                                                    |

- **Checks:** `target_complete` (classe e % juntos ou nenhum) e `not_empty` (teto ou meta)
- **Escrita:** `PUT/DELETE /assets/{ticker}/ceiling` e `PUT /allocation/tickers` (troca as metas de uma classe de uma vez, na transação da requisição, com trava por usuário)
- **Derivados:** distância até o teto, % na classe, diferença até a meta e o 2º nível do plano de aporte (`GET /portfolio`, `POST /allocation/plan`)
- **Órfãos:** desfazer importação e excluir ou editar lançamento ou evento apagam, no fim da operação, as linhas de ativos sem negócio nem evento, com registro `asset.settings_dropped` na auditoria
- **LGPD:** exportação v4 (`asset_settings`); apagar a conta apaga (cascade)

## `asset_goals`

Meta por ativo, por quantidade ou por valor de mercado, em etapas (desde a 0032). Uma linha por etapa; só para ativos que a pessoa já negociou na carteira.

| Coluna                  | Tipo           | Nulo | PII | Descrição                                                                                         |
| ----------------------- | -------------- | ---- | --- | ------------------------------------------------------------------------------------------------- |
| user_id                 | UUID           | não  | P3  | Dono (FK, cascade)                                                                                |
| portfolio_id            | UUID           | não  | P3  | Carteira (PK; FK composta com `user_id`, cascade)                                                 |
| ticker                  | VARCHAR(12)    | não  | P3  | Código do ativo (PK)                                                                              |
| target                  | NUMERIC(28,10) | não  | P2  | A etapa: quantidade ou valor na moeda do ativo; > 0 (check) (PK)                                  |
| currency                | VARCHAR(3)     | não  | P3  | Moeda do ativo quando a meta foi gravada (check `BRL`/`USD`)                                      |
| kind                    | VARCHAR(8)     | não  | P3  | `quantity` ou `value` (check); todas as etapas de um ativo têm o mesmo (a aplicação troca juntas) |
| created_at / updated_at | TIMESTAMPTZ    | não  | P3  | Auditoria                                                                                         |

- **Limites:** até 10 etapas por ativo, crescentes (aplicação)
- **Escrita:** `PUT /portfolio/asset-goals` (um ou vários ativos de uma vez, na transação da requisição, com trava por usuário; auditoria só com os códigos)
- **Derivados:** etapa que vale, %, quanto falta e o número mágico (`GET /portfolio/magic-number`); nada disso é gravado
- **Órfãos:** como o preço teto, saem quando o ativo sai do histórico (`asset.goals_dropped`); a troca de código leva as metas para o código novo, a não ser que ele já tenha as dele
- **LGPD:** exportação v24 (`asset_goals`); apagar a conta ou a carteira apaga (cascade)

## `dollar_conversions`

Reais que viraram dólares na corretora, ou a volta, do comprovante (desde a 0108, [ADR 0056](../adr/0056-conta-em-dolar.md)).

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                         |
| ----------------------- | ------------- | ---- | --- | --------------------------------------------------------------------------------- |
| id                      | UUID          | não  | P3  | PK                                                                                |
| user_id                 | UUID          | não  | P3  | Dono (FK, cascade)                                                                |
| portfolio_id            | UUID          | não  | P3  | Carteira (FK composta com `user_id`, cascade)                                     |
| converted_on            | DATE          | não  | P3  | Dia da conversão                                                                  |
| side                    | VARCHAR(4)    | não  | P3  | `buy` (reais viram dólares) ou `sell` (a volta) (check)                           |
| brl                     | NUMERIC(20,2) | não  | P2  | Tudo o que saiu do banco, com IOF e taxa, ou o que chegou nele (check > 0)        |
| usd                     | NUMERIC(20,2) | não  | P2  | Dólares que chegaram ou saíram da corretora (check > 0)                           |
| iof / fee               | NUMERIC(20,2) | não  | P2  | IOF e taxa do comprovante (check >= 0)                                            |
| institution             | VARCHAR(80)   | sim  | P3  | Corretora                                                                         |
| entry_id                | UUID          | sim  | P3  | Lançamento do banco (FK composta com `user_id`; único; apagar o lançamento solta) |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                         |

- **Derivados:** o saldo, o custo sobre a PTAX e o resultado são calculados na leitura
- **LGPD:** exportação v85 (`dollar_conversions`); apagar a conta ou a carteira apaga (cascade)

## `contribution_plans`

Quanto a pessoa quer aportar por mês na carteira, por moeda (desde a 0051). Uma linha por mudança de plano: vale de `start_month` até a próxima, então os meses passados ficam com o que estava combinado.

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                   |
| ----------------------- | ------------- | ---- | --- | ----------------------------------------------------------- |
| user_id                 | UUID          | não  | P3  | Dono (FK, cascade)                                          |
| portfolio_id            | UUID          | não  | P3  | Carteira (PK; FK composta com `user_id`, cascade)           |
| currency                | VARCHAR(3)    | não  | P3  | `BRL` ou `USD` (check) (PK)                                 |
| start_month             | DATE          | não  | P3  | Primeiro dia do mês em que o plano começa (check) (PK)      |
| monthly_amount          | NUMERIC(20,2) | não  | P2  | Valor por mês; zero = sem plano dali em diante (check >= 0) |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                   |

- **Escrita:** `PUT /contribution-plan`, sempre no mês atual (no máximo uma linha por mês e moeda; mudar de novo no mês troca o valor; auditoria `contribution_plan.updated` sem o valor)
- **Derivados:** o que foi aportado (`GET /contribution-plan`) vem de `trades`, `corporate_events` e `holding_entries`; nada disso é gravado
- **LGPD:** exportação v34 (`contribution_plans`); apagar a conta ou a carteira apaga (cascade)

## `phone_devices`

Aparelhos que recebem avisos (desde a 0084, ADR 0038).

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                         |
| ----------------------- | ------------- | ---- | --- | --------------------------------------------------------------------------------- |
| id                      | UUID          | não  | P3  | PK                                                                                |
| user_id                 | UUID          | não  | P3  | Dono (FK, cascade)                                                                |
| endpoint                | VARCHAR(1000) | não  | P1  | Endereço que o navegador deu; único. Nunca volta na API, no log nem na exportação |
| label                   | VARCHAR(60)   | sim  | P3  | "Chrome no Android", de lista fixa                                                |
| prices                  | BOOLEAN       | não  | P3  | Avisar também preço teto e P/VP (os códigos vão ao Yahoo); padrão falso           |
| checked_on              | DATE          | sim  | P3  | Dia da última conferência: uma por dia                                            |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                         |

- **Limite:** 10 por pessoa · **LGPD:** exportação v62 (`phone_devices`, sem o endereço); apagar a conta apaga (cascade)

## `phone_notices`

Avisos já mandados: não repetem, e o aparelho lê o texto daqui (desde a 0084).

| Coluna  | Tipo         | Nulo | PII | Descrição                                                                  |
| ------- | ------------ | ---- | --- | -------------------------------------------------------------------------- |
| user_id | UUID         | não  | P3  | Dono (PK, FK, cascade)                                                     |
| key     | VARCHAR(80)  | não  | P3  | O que e em que momento (`darf:2026-11:soon`); PK                           |
| title   | VARCHAR(160) | não  | P2  | Texto do aviso, sem valores                                                |
| url     | VARCHAR(60)  | não  | P3  | Tela que o toque abre                                                      |
| detail  | BYTEA        | sim  | P1  | O texto com nomes e valores, cifrado; só com a opção ligada (desde a 0090) |
| sent_at | TIMESTAMPTZ  | não  | P3  | Quando; apagado depois de 180 dias                                         |

## `deleted_items`

Lixeira de 30 dias (`/trash`, desde a 0098).

| Coluna                  | Tipo        | Nulo | Classe | Descrição                                                             |
| ----------------------- | ----------- | ---- | ------ | --------------------------------------------------------------------- |
| id                      | UUID        | não  | P3     | Chave primária                                                        |
| user_id                 | UUID        | não  | P2     | Dono (`users`, cascade)                                               |
| portfolio_id            | UUID        | sim  | P2     | Carteira do item (nulo em Finanças); apagar a carteira apaga          |
| kind                    | VARCHAR(12) | não  | P2     | `trade`, `income`, `holding` ou `transaction`                         |
| rows                    | JSONB       | não  | P1     | As linhas apagadas, como estavam; o cifrado continua cifrado (base64) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3     | Auditoria; `created_at` conta os 30 dias                              |

- **Índice:** `ix_deleted_items__user_id_created_at` · **Limite:** 500 por pessoa
- **LGPD:** exportação v76 (`trash`); a limpeza apaga depois de 30 dias e excluir a conta apaga

## `fgts_balances`

Saldo do FGTS informado à mão (`/fgts`, desde a 0098), fora do patrimônio líquido.

| Coluna                  | Tipo          | Nulo | Classe | Descrição                    |
| ----------------------- | ------------- | ---- | ------ | ---------------------------- |
| id                      | UUID          | não  | P3     | Chave primária               |
| user_id                 | UUID          | não  | P2     | Dono (`users`, cascade)      |
| employer                | VARCHAR(60)   | não  | P2     | Empregador                   |
| on_date                 | DATE          | não  | P2     | Dia do saldo                 |
| balance                 | NUMERIC(20,2) | não  | P2     | Saldo em reais, zero ou mais |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3     | Auditoria                    |

- **Único:** pessoa, empregador e dia · **LGPD:** exportação v76; apagar a conta apaga

## `finance_tag_limits`

Teto por etiqueta (`/finance/tag-limits`, desde a 0098).

| Coluna                  | Tipo          | Nulo | Classe | Descrição                              |
| ----------------------- | ------------- | ---- | ------ | -------------------------------------- |
| id                      | UUID          | não  | P3     | Chave primária                         |
| user_id                 | UUID          | não  | P2     | Dono (`users`, cascade)                |
| tag                     | VARCHAR(24)   | não  | P2     | Etiqueta                               |
| amount                  | NUMERIC(20,2) | não  | P2     | Teto em reais, maior que zero          |
| starts_on / ends_on     | DATE          | sim  | P2     | Período; vazio = sem começo ou sem fim |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3     | Auditoria                              |

- **Único:** pessoa e etiqueta · **LGPD:** exportação v76 (`tag_limits`); apagar a conta apaga

## `watchlist_items`

Ativos que a pessoa quer acompanhar (comprar no futuro, ver se compensam), negociados ou não (desde a 0007).

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                        |
| ----------------------- | ------------- | ---- | --- | -------------------------------------------------------------------------------- |
| user_id                 | UUID          | não  | P3  | Dono (PK, FK, cascade)                                                           |
| ticker                  | VARCHAR(12)   | não  | P3  | Código do ativo, validado como no ledger (PK)                                    |
| currency                | VARCHAR(3)    | não  | P3  | `BRL` ou `USD` (check)                                                           |
| ceiling_price           | NUMERIC(20,8) | sim  | P2  | Preço teto opcional; > 0 (check) e < 10^12 (aplicação)                           |
| max_price_to_book       | NUMERIC(6,2)  | sim  | P2  | P/VP máximo para o aviso; > 0 (check) e < 1000 (aplicação); desde a 0082         |
| note                    | VARCHAR(120)  | sim  | P2  | Nota livre; o servidor recusa agência, conta, CPF e números no formato `12345-6` |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                        |

- **Limite:** 100 por pessoa · **Escrita:** `PUT/DELETE /watchlist/{ticker}` (trava por usuário, auditoria só com o código)
- **LGPD:** exportação v5 (`watchlist`); apagar a conta apaga (cascade)

## `tax_opening_losses`

Prejuízo a compensar de **antes** do primeiro lançamento, por grupo de compensação (desde a 0008). É o único dado fiscal guardado: o prejuízo dos meses seguintes, o imposto e o DARF são recalculados do ledger.

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                      |
| ----------------------- | ------------- | ---- | --- | -------------------------------------------------------------- |
| user_id                 | UUID          | não  | P3  | Dono (PK, FK, cascade)                                         |
| pool                    | VARCHAR(8)    | não  | P3  | `comum` (ações, ETF e BDR) ou `fii` (FII e Fiagro) (PK, check) |
| amount                  | NUMERIC(20,2) | não  | P2  | Valor ≥ 0 (check) e < 10^12 (aplicação); zero apaga a linha    |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                      |

- **Escrita:** `PUT /tax/opening-losses` (header anti-CSRF; auditoria `tax.opening_losses` sem valores)
- **LGPD:** exportação v6 (`tax_opening_losses`, e `is_settlement_date` em cada negociação); apagar a conta apaga (cascade)

## `concentration_limits`

Limite de concentração da pessoa (% da carteira acima do qual um ativo ou uma classe é apontado), desde a 0039. Antes ficava só no navegador; no servidor o plano de aporte também o usa. Uma linha por pessoa.

| Coluna                  | Tipo         | Nulo | PII | Descrição                                                 |
| ----------------------- | ------------ | ---- | --- | --------------------------------------------------------- |
| user_id                 | UUID         | não  | P3  | Dono (PK, FK, cascade)                                    |
| asset_pct               | NUMERIC(5,2) | sim  | P3  | Limite por ativo, de 1 a 100 (check); vazio = sem limite  |
| class_pct               | NUMERIC(5,2) | sim  | P3  | Limite por classe, de 1 a 100 (check); vazio = sem limite |
| created_at / updated_at | TIMESTAMPTZ  | não  | P3  | Auditoria                                                 |

- **Escrita:** `PUT /allocation/limits` (header anti-CSRF; auditoria `allocation.limits_set` sem valores); `GET /allocation/limits` lê só a linha de quem está logado
- **LGPD:** exportação v28 (`concentration_limits`); apagar a conta apaga (cascade)

## `rebalance_reminders`

Lembrete de rebalancear, desde a 0071: a distância da meta da classe e o intervalo que disparam o aviso na Visão geral, no Resumo da semana e na Agenda. Uma linha por pessoa; vale para a carteira em uso.

| Coluna                  | Tipo         | Nulo | PII | Descrição                                                                                |
| ----------------------- | ------------ | ---- | --- | ---------------------------------------------------------------------------------------- |
| user_id                 | UUID         | não  | P3  | Dono (PK, FK, cascade)                                                                   |
| distance_points         | NUMERIC(5,2) | sim  | P3  | Pontos percentuais entre o peso e a meta da classe, de 1 a 50 (check); vazio = sem aviso |
| every_months            | SMALLINT     | sim  | P3  | De quantos em quantos meses revisar, de 1 a 24 (check); vazio = sem aviso                |
| reviewed_on             | DATE         | sim  | P3  | Última revisão; obrigatória com intervalo (check). Começa no dia em que o aviso é ligado |
| created_at / updated_at | TIMESTAMPTZ  | não  | P3  | Auditoria                                                                                |

- **Escrita:** `PUT /allocation/rebalance` e `POST /allocation/rebalance/reviewed` (header anti-CSRF; auditoria sem valores); `GET /allocation/rebalance` lê só a linha de quem está logado
- **LGPD:** exportação v50 (`rebalance_reminder`); apagar a conta apaga (cascade)

## `simulator_scenarios`

Cenários guardados do simulador, desde a 0072: um nome e as premissas digitadas. O resultado nunca é gravado; a tela calcula de novo. Por pessoa, até 20 (limite da aplicação).

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                             |
| ----------------------- | ----------- | ---- | --- | ------------------------------------------------------------------------------------- |
| id                      | UUID        | não  | P3  | Identificador                                                                         |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; indexado)                                                          |
| name                    | VARCHAR(60) | não  | P2  | Nome dado pela pessoa; a API recusa número de conta, agência ou CPF                   |
| inputs                  | JSONB       | não  | P2  | Premissas validadas por esquema fechado (valores e taxas como texto exato, sem float) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                             |

- **Escrita:** `POST /simulator-scenarios`, `PUT` e `DELETE /simulator-scenarios/{id}` (header anti-CSRF; auditoria `scenario.saved` e `scenario.deleted` sem nome nem valores); cenário de outra pessoa = 404
- **LGPD:** exportação v51 (`simulator_scenarios`); apagar a conta apaga (cascade)

## `darf_payments`

DARF pago, informado pela pessoa (desde a 0013; plano `docs/plans/2026-11-22-darf-payments.md`). O imposto do mês continua recalculado do ledger (ADR 0007): só o fato de ter pago é guardado. Por pessoa (o DARF é do CPF), não por carteira.

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                              |
| ----------------------- | ------------- | ---- | --- | -------------------------------------------------------------------------------------- |
| id                      | UUID          | não  | P3  | Identificador                                                                          |
| user_id                 | UUID          | não  | P3  | Dono (FK, cascade)                                                                     |
| period                  | DATE          | não  | P2  | Mês de apuração, no primeiro dia (check)                                               |
| paid_on                 | DATE          | não  | P2  | Data do pagamento; não antes do mês de apuração (check) nem depois de hoje (aplicação) |
| principal               | NUMERIC(20,2) | não  | P2  | Valor principal pago (> 0)                                                             |
| fine / interest         | NUMERIC(20,2) | não  | P2  | Multa e juros como estão na guia paga (≥ 0; nunca calculados pelo app)                 |
| currency                | VARCHAR(3)    | não  | P3  | `BRL` (check)                                                                          |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                              |

- **Únicos:** `uq_darf_payments__user_id_period` (um pagamento por pessoa e mês; gravar de novo troca)
- **Escrita:** `PUT /tax/darf/{AAAA-MM}` (2 casas e < 10^13 na aplicação; data entre o início do mês e hoje, no fuso da API) e `DELETE /tax/darf/{AAAA-MM}`, com o header anti-CSRF e auditoria `tax.darf_paid`/`tax.darf_unpaid` sem valores.
- **Derivado:** a situação de cada mês (`nothing_due`, `due`, `overdue`, `paid`, `paid_partial`) é calculada na consulta; pagamentos de meses fora do relatório voltam em `payments_outside`.
- **LGPD:** exportação v9; apagar a conta apaga em cascata.

## `user_totp`

Verificação em duas etapas de uma pessoa (desde a 0009).

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                                |
| ----------------------- | ----------- | ---- | --- | ---------------------------------------------------------------------------------------- |
| user_id                 | UUID        | não  | P3  | Dono (PK, FK, cascade)                                                                   |
| secret                  | BYTEA       | não  | P0  | Segredo TOTP cifrado com a chave da pessoa (AES-256-GCM, contexto da coluna e da pessoa) |
| enabled_at              | TIMESTAMPTZ | sim  | P3  | Quando foi ligada; nulo = cadastro pendente                                              |
| last_step               | BIGINT      | sim  | P3  | Último passo de tempo aceito (o mesmo código não entra duas vezes)                       |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                                |

## `user_recovery_codes`

Códigos de recuperação do 2FA (desde a 0009). O código aparece uma vez na tela; só o HMAC fica.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                                                                           |
| ----------------------- | ----------- | ---- | --- | ----------------------------------------------------------------------------------------------------------------------------------- |
| id                      | UUID        | não  | P3  | Identificador                                                                                                                       |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; índice)                                                                                                          |
| code_hash               | VARCHAR(64) | não  | P0  | HMAC-SHA256 do código normalizado, com chave derivada da `APP_MASTER_KEY` (HKDF): um dump sem a chave não permite testar os códigos |
| used_at                 | TIMESTAMPTZ | sim  | P3  | Quando foi usado (cada um vale uma vez)                                                                                             |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                                                                           |

## `login_challenges`

Segunda etapa do login com 2FA (desde a 0009): o token vai num cookie HttpOnly; só o hash fica.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                                  |
| ----------------------- | ----------- | ---- | --- | ------------------------------------------------------------------------------------------ |
| token_hash              | VARCHAR(64) | não  | P0  | SHA-256 do token do desafio (PK)                                                           |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; índice)                                                                 |
| expires_at              | TIMESTAMPTZ | não  | P3  | 5 minutos depois da senha certa                                                            |
| attempts                | INTEGER     | não  | P3  | Tentativas gastas, reservadas antes de conferir o código (≥ 0; com 5, o desafio é apagado) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                                  |

## `password_reset_tokens`

Link de redefinição de senha gerado pelo administrador (desde a 0014, ADR 0010). O token vai no link, depois do `#`; só o hash fica.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                              |
| ----------------------- | ----------- | ---- | --- | ------------------------------------------------------ |
| token_hash              | VARCHAR(64) | não  | P0  | SHA-256 do token do link (PK)                          |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; índice)                             |
| expires_at              | TIMESTAMPTZ | não  | P3  | 30 minutos depois de gerado                            |
| used_at                 | TIMESTAMPTZ | sim  | P3  | Quando foi usado (uso único, marcado de forma atômica) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                              |

- Gerar um link novo apaga os anteriores da pessoa.

- **LGPD:** exportação v7 diz só se o 2FA está ligado (links de redefinição não entram: são credenciais de uso único); apagar a conta apaga as quatro tabelas (cascade).

## `audit_events`

O que mudou na conta e quando, sem valores (importar, desfazer, lançamentos, proventos, classes, metas, preço teto, metas por ativo, sessões revogadas).

| Coluna  | Tipo         | Nulo | PII | Descrição                                                                                                                    |
| ------- | ------------ | ---- | --- | ---------------------------------------------------------------------------------------------------------------------------- |
| id      | UUID         | não  | P3  | Identificador                                                                                                                |
| user_id | UUID         | não  | P3  | Dono (FK, cascade: apagar a conta apaga a auditoria)                                                                         |
| action  | VARCHAR(48)  | não  | P3  | Ex.: `import.created`, `trade.deleted`, `targets.updated`, `asset.ceiling_set`, `targets.tickers_updated`, `watchlist.saved` |
| detail  | VARCHAR(200) | não  | P2  | Resumo: ativo e tipo, ou nome do arquivo e contagem; nunca valores                                                           |

- **Índices:** `ix_audit_events__user_id_created_at` · **Leitura:** `GET /account/activity` e exportação (lida em páginas de 1.000, keyset por `created_at` e `id`)
- **Retenção (D3):** 2 anos (`AUDIT_RETENTION_DAYS`, padrão 730, mínimo 30). A limpeza periódica da API e o `admin cleanup` apagam o que passou disso, de todas as pessoas

## `corporate_events`

Desdobro, grupamento, bonificação e subscrição, do extrato de Movimentação da B3 ou lançados à mão. Entram no motor de posição junto com as negociações.

| Coluna         | Tipo           | Nulo | PII | Descrição                                                                                                                                                            |
| -------------- | -------------- | ---- | --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id             | UUID           | não  | P3  | Identificador                                                                                                                                                        |
| user_id        | UUID           | não  | P3  | Dono (FK, cascade)                                                                                                                                                   |
| portfolio_id   | UUID           | não  | P3  | Carteira (FK composta com `user_id`, cascade; desde a 0010)                                                                                                          |
| import_id      | UUID           | sim  | P3  | Importação de origem, ou a que confirmou o evento lançado à mão; nulo = manual. Desfazer a importação apaga (cascade), menos o confirmado, que volta a ser manual    |
| event_date     | DATE           | não  | P2  | Data do evento no extrato                                                                                                                                            |
| ticker         | VARCHAR(12)    | não  | P3  | Código do ativo                                                                                                                                                      |
| kind           | VARCHAR(16)    | não  | P3  | `split` (desdobro), `reverse_split` (grupamento), `bonus` ou `subscription` (check)                                                                                  |
| quantity       | NUMERIC(28,10) | não  | P2  | Ações recebidas; no grupamento, a nova quantidade total; > 0 (check)                                                                                                 |
| unit_cost      | NUMERIC(20,8)  | sim  | P2  | Custo por ação de bonificação/subscrição; nulo = **pendente**; só nesses dois tipos e ≥ 0 (checks)                                                                   |
| currency       | VARCHAR(3)     | não  | P3  | `BRL` ou `USD` (check)                                                                                                                                               |
| dedupe_key     | VARCHAR(64)    | não  | P3  | SHA-256 de data, ativo, tipo, quantidade, moeda e ocorrência (sem o custo: informá-lo não duplica ao reimportar)                                                     |
| typed_quantity | NUMERIC(28,10) | sim  | P2  | A quantidade que a pessoa tinha lançado, quando o extrato confirmou o evento dela (ADR 0031, desde a 0065); nulo nas outras linhas; > 0 e só com `import_id` (check) |

- **Únicos:** `uq_corporate_events__portfolio_id_dedupe_key` · **Índices:** `ix_corporate_events__user_id_portfolio_id_event_date`, `ix_corporate_events__import_id`
- **Derivados:** quantidade, custo e `cost_pending` das posições (`GET /portfolio`)

## `holdings`

Investimento acompanhado pelo valor (renda fixa, Tesouro, fundos, cripto, saldo em conta), cadastrado à mão ou criado pela importação do extrato (um por produto).

| Coluna               | Tipo        | Nulo | PII | Descrição                                                                                |
| -------------------- | ----------- | ---- | --- | ---------------------------------------------------------------------------------------- |
| id                   | UUID        | não  | P3  | Identificador                                                                            |
| user_id              | UUID        | não  | P3  | Dono (FK, cascade)                                                                       |
| portfolio_id         | UUID        | não  | P3  | Carteira (FK composta com `user_id`, cascade; desde a 0010)                              |
| name                 | VARCHAR(80) | não  | P2  | Nome dado pela pessoa (ou o produto da B3). A tela pede para não colocar número de conta |
| asset_class          | VARCHAR(24) | não  | P3  | Mesma lista de `user_asset_classes` (check)                                              |
| custom_class_id      | UUID        | sim  | P3  | Classe criada pela pessoa (FK composta com `user_id`; desde a 0081)                      |
| currency             | VARCHAR(3)  | não  | P3  | `BRL` ou `USD` (check); não muda depois de criado                                        |
| institution          | VARCHAR(80) | sim  | P2  | Banco ou corretora, texto livre                                                          |
| is_emergency_reserve | BOOLEAN     | não  | P2  | Faz parte da reserva de emergência (fica fora do patrimônio, das classes e do plano)     |
| source_ref           | VARCHAR(64) | sim  | P3  | SHA-256 do produto da B3 quando criado por importação; nulo = manual                     |

- **Únicos:** `uq_holdings__portfolio_id_source_ref`, `uq_holdings__user_id_id` e `uq_holdings__portfolio_id_id` (alvo da FK composta dos movimentos, desde a 0012) · **Índices:** `ix_holdings__user_id_portfolio_id`
- **Derivados:** valor atual, rendimento, encerrado (`domain/holdings.py`)

## `holding_entries`

Movimentos de um investimento por valor.

| Coluna       | Tipo          | Nulo | PII | Descrição                                                                                                                                                               |
| ------------ | ------------- | ---- | --- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id           | UUID          | não  | P3  | Identificador                                                                                                                                                           |
| user_id      | UUID          | não  | P3  | Dono (FK, cascade)                                                                                                                                                      |
| portfolio_id | UUID          | não  | P3  | Carteira (FK composta com `user_id`, cascade; desde a 0010)                                                                                                             |
| holding_id   | UUID          | não  | P3  | Investimento: FK composta `(portfolio_id, holding_id)` → `holdings (portfolio_id, id)`, cascade (movimento só aponta para investimento da mesma carteira; desde a 0012) |
| import_id    | UUID          | sim  | P3  | Importação de origem; nulo = manual. FK composta `(portfolio_id, import_id)` → `imports (portfolio_id, id)`, cascade (desde a 0012)                                     |
| entry_date   | DATE          | não  | P2  | Data do movimento                                                                                                                                                       |
| kind         | VARCHAR(16)   | não  | P3  | `deposit` (aporte), `withdrawal` (resgate), `balance` (saldo informado; o primeiro, sem nada antes, é o valor de partida) ou `close` (encerramento sem valor) (check)   |
| amount       | NUMERIC(20,2) | não  | P2  | Valor na moeda do investimento; aporte e resgate > 0, saldo ≥ 0, encerramento = 0 (checks)                                                                              |
| dedupe_key   | VARCHAR(64)   | não  | P3  | SHA-256 do investimento, data, tipo, valor e ocorrência                                                                                                                 |

- **Únicos:** `uq_holding_entries__portfolio_id_dedupe_key` · **Índices:** `ix_holding_entries__holding_id_entry_date`, `ix_holding_entries__user_id_portfolio_id`, `ix_holding_entries__import_id`

## `reserve_goals`

Meta da reserva de emergência por moeda: custo mensal × meses.

| Coluna       | Tipo          | Nulo | PII | Descrição                            |
| ------------ | ------------- | ---- | --- | ------------------------------------ |
| user_id      | UUID          | não  | P3  | Dono (PK, FK, cascade)               |
| currency     | VARCHAR(3)    | não  | P3  | `BRL` ou `USD` (PK, check)           |
| monthly_cost | NUMERIC(20,2) | não  | P2  | Custo de vida mensal; > 0 (check)    |
| months       | INTEGER       | não  | P2  | Meses de reserva, de 1 a 120 (check) |

## `index_rates`

Taxas diárias de índices públicos para comparar o rendimento e projetar a renda fixa (`cdi`, série 12, e `selic`, série 11 do SGS do Banco Central, desde a 0068). Referência global: **sem `user_id`** (regra sql.md). Só dias já publicados; dado fechado não é buscado de novo (ADR 0005).

| Coluna    | Tipo          | Nulo | PII | Descrição                     |
| --------- | ------------- | ---- | --- | ----------------------------- |
| series    | VARCHAR(16)   | não  | P3  | `cdi` (PK, check)             |
| rate_date | DATE          | não  | P3  | Dia útil da taxa (PK)         |
| rate      | NUMERIC(12,8) | não  | P3  | % ao dia, entre 0 e 1 (check) |

## `price_history`

Fechamentos diários **públicos** de cada ativo, no preço da época (o adaptador desfaz o ajuste de desdobramento do provedor), para a série de valor da carteira no tempo. Referência global: **sem `user_id`** e sem nada de quem tem o ativo (ADR 0006). O valor de cada pessoa é recalculado na hora a partir do ledger; nada dele é guardado.

| Coluna                  | Tipo          | Nulo | PII | Descrição                            |
| ----------------------- | ------------- | ---- | --- | ------------------------------------ |
| ticker                  | VARCHAR(12)   | não  | P3  | Código do ativo (PK)                 |
| currency                | VARCHAR(3)    | não  | P3  | `BRL` ou `USD` (PK, check)           |
| price_date              | DATE          | não  | P3  | Dia de pregão, no fuso da bolsa (PK) |
| close                   | NUMERIC(20,8) | não  | P3  | Fechamento > 0 (check)               |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                            |

- Só dias passados; dia já guardado não muda (`ON CONFLICT DO NOTHING`).
- Residual: a lista de códigos mostra que _alguém_ da instalação consultou aquele ativo (sem quantidade, valor ou pessoa).

## `price_coverage`

Intervalo de dias já pedido ao provedor por ativo, com ou sem pregão no meio, para um buraco (feriado, ativo sem negociação, código trocado) não ser pedido de novo. Referência global, sem `user_id`.

| Coluna                       | Tipo        | Nulo | PII | Descrição                                           |
| ---------------------------- | ----------- | ---- | --- | --------------------------------------------------- |
| ticker                       | VARCHAR(12) | não  | P3  | Código do ativo (PK)                                |
| currency                     | VARCHAR(3)  | não  | P3  | `BRL` ou `USD` (PK, check)                          |
| covered_from / covered_until | DATE        | não  | P3  | Primeiro e último dia pedidos; início ≤ fim (check) |
| created_at / updated_at      | TIMESTAMPTZ | não  | P3  | Auditoria                                           |

- Cresce só por pedidos contíguos (frente ou fim), com `least`/`greatest` no upsert; pedido que falhou não muda a cobertura.

## `invites`

Convite de uso único para abrir uma conta, emitido por quem administra o servidor (desde a 0038). O token vai no link, depois do `#`; só o hash fica. Não pertence a ninguém: a conta ainda não existe.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                              |
| ----------------------- | ----------- | ---- | --- | ------------------------------------------------------ |
| token_hash              | VARCHAR(64) | não  | P0  | SHA-256 do token do convite (PK)                       |
| expires_at              | TIMESTAMPTZ | não  | P3  | 7 dias depois de gerado                                |
| used_at                 | TIMESTAMPTZ | sim  | P3  | Quando foi usado (uso único, marcado de forma atômica) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                              |

## `key_checks`

Impressão de uma chave do servidor, desde a 0041: o HMAC de um texto fixo com a chave daquela finalidade. Hoje só `hash-key` (a `APP_HASH_KEY`), gravada no fim de cada `admin rotate-master-key`. Não pertence a ninguém e nunca guarda a chave.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                                 |
| ----------------------- | ----------- | ---- | --- | ----------------------------------------------------------------------------------------- |
| purpose                 | VARCHAR(40) | não  | P3  | Finalidade (PK), ex.: `hash-key`                                                          |
| fingerprint             | VARCHAR(64) | não  | P1  | HMAC-SHA256 (hex) de um texto fixo com a chave; permite conferir a chave, não recuperá-la |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                                 |

- **Leitura:** `admin rotate-master-key` e `admin backup` conferem a `APP_HASH_KEY` contra ela (sem linha, a chave precisa ser igual à `APP_MASTER_KEY`)
- **LGPD:** não é dado de pessoa: fica fora da exportação e da exclusão
