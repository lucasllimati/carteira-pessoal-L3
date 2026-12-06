# Modelo de dados: contas, importações, lançamentos, proventos, metas, preço teto, eventos, investimentos por valor e IR

> Dicionário de dados (skill `data-doc`). Fica em `docs/architecture/` porque a regra `Read(./data/**)` do `.claude/settings.json` também bloqueia `docs/data/`.

```mermaid
erDiagram
    users ||--o{ sessions : "tem"
    users ||--o{ portfolios : "tem"
    portfolios ||--o{ imports : "recebe"
    portfolios ||--o{ trades : "agrupa"
    portfolios ||--o{ income_events : "agrupa"
    portfolios ||--o{ income_auto_dismissals : "lembra"
    portfolios ||--o{ income_announcements : "aguarda"
    portfolios ||--o{ corporate_events : "agrupa"
    portfolios ||--o{ holdings : "agrupa"
    portfolios ||--o{ allocation_targets : "define"
    portfolios ||--o{ user_asset_settings : "define"
    portfolios ||--o{ asset_goals : "persegue"
    portfolios ||--o{ brokerage_notes : "recebe"
    users ||--o{ brokerage_notes : "aplica"
    portfolios ||--o{ lending_settlements : "recebe"
    portfolios ||--o{ portfolio_shares : "é mostrada em"
    users ||--o{ portfolio_shares : "vê"
    users ||--o{ objectives : "persegue"
    finance_accounts |o--o{ objectives : "guarda"
    brokerage_notes ||--o{ brokerage_note_fees : "mudou"
    trades ||--o| brokerage_note_fees : "recebe taxa de"
    users ||--o{ imports : "faz"
    users ||--o{ trades : "possui"
    imports |o--o{ trades : "originou"
    users ||--o{ income_events : "recebe"
    imports |o--o{ income_events : "originou"
    users ||--o{ user_asset_classes : "classifica"
    users ||--o{ allocation_targets : "define"
    users ||--o{ user_asset_settings : "define"
    users ||--o{ asset_goals : "define"
    users ||--o{ watchlist_items : "acompanha"
    users ||--o{ tax_opening_losses : "informa"
    users ||--o{ darf_payments : "paga"
    users ||--o| concentration_limits : "define"
    users ||--o| user_totp : "protege"
    users ||--o{ user_recovery_codes : "guarda"
    users ||--o{ login_challenges : "abre"
    users ||--o{ password_reset_tokens : "recebe"
    users ||--o{ audit_events : "registra"
    users ||--o{ corporate_events : "possui"
    imports |o--o{ corporate_events : "originou"
    users ||--o{ holdings : "acompanha"
    holdings ||--o{ holding_entries : "movimenta"
    imports |o--o{ holding_entries : "originou"
    users ||--o{ reserve_goals : "define"
    index_rates
    price_history
    price_coverage
```

## `users`

Uma conta (você ou um familiar). Todos os demais dados pertencem a um usuário.

| Coluna                  | Tipo         | Nulo | PII | Descrição                                                                                                                   |
| ----------------------- | ------------ | ---- | --- | --------------------------------------------------------------------------------------------------------------------------- |
| id                      | UUID         | não  | P3  | Identificador                                                                                                               |
| email                   | VARCHAR(254) | não  | P1  | E-mail normalizado (minúsculo); único; nunca logado                                                                         |
| password_hash           | VARCHAR(255) | não  | P0  | Hash Argon2id; a senha nunca é gravada                                                                                      |
| data_key                | BYTEA        | sim  | P0  | Chave de dados (DEK) da pessoa, embrulhada (AES-GCM) pela `APP_MASTER_KEY`; criada no primeiro campo cifrado (desde a 0009) |
| created_at / updated_at | TIMESTAMPTZ  | não  | P3  | Auditoria                                                                                                                   |

- **Únicos:** `uq_users__email`

## `sessions`

Uma sessão de login aberta (cookie `carteira_session`).

| Coluna     | Tipo        | Nulo | PII | Descrição                                                    |
| ---------- | ----------- | ---- | --- | ------------------------------------------------------------ |
| token_hash | VARCHAR(64) | não  | P0  | SHA-256 do token do cookie (PK); o token em si não é gravado |
| user_id    | UUID        | não  | P3  | Dono (FK, cascade)                                           |
| expires_at | TIMESTAMPTZ | não  | P3  | Expira em 30 dias; expiradas são apagadas a cada login       |

## `portfolios`

Carteiras de uma pessoa (desde a 0010, ADR 0009). Os dados de investimento são por carteira; o imposto e a reserva usam só a principal.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                        |
| ----------------------- | ----------- | ---- | --- | ------------------------------------------------ |
| id                      | UUID        | não  | P3  | Identificador                                    |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade)                               |
| name                    | VARCHAR(60) | não  | P2  | Nome dado pela pessoa (1 a 60 caracteres, check) |
| is_main                 | BOOLEAN     | não  | P3  | Carteira principal (a do imposto)                |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                        |

- **Únicos:** `uq_portfolios__user_id_id` (alvo das FKs compostas) e o índice único parcial `uq_portfolios__user_id_main` em `(user_id) WHERE is_main` (uma principal por pessoa).
- **Importação da mesma carteira (desde a 0012):** `trades`, `income_events`, `corporate_events` e `holding_entries` apontam para a importação por `(portfolio_id, import_id) → imports (portfolio_id, id)` (`uq_imports__portfolio_id_id`); desfazer uma importação nunca apaga linha de outra carteira. Em `trades` é `ON DELETE SET NULL (import_id)`: só a importação é anulada, a carteira fica.
- **Tetos:** os limites de itens (50 mil lançamentos, 50 mil proventos, 10 mil eventos, 500 investimentos, 50 mil movimentos) valem para a pessoa, somando as carteiras.
- **Reserva:** só investimentos da principal podem ser da reserva de emergência (a API recusa noutra carteira).
- **Por carteira:** `imports`, `trades`, `income_events`, `income_auto_dismissals`, `income_announcements`, `corporate_events`, `holdings`, `holding_entries`, `allocation_targets`, `user_asset_settings`, `asset_goals`, `brokerage_notes`, `brokerage_note_fees` e `lending_settlements` têm `portfolio_id` com FK composta `(user_id, portfolio_id) → portfolios(user_id, id)` em cascata: apagar a carteira apaga tudo dela, e uma linha nunca aponta para a carteira de outra pessoa.
- **Por pessoa:** `concentration_limits`, `user_asset_classes`, `watchlist_items`, `reserve_goals`, `tax_opening_losses`, `audit_events`, sessões e 2FA.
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

| Coluna             | Tipo           | Nulo | PII | Descrição                                                                                                                                                                                                                                                                         |
| ------------------ | -------------- | ---- | --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id                 | UUID           | não  | P3  | Identificador                                                                                                                                                                                                                                                                     |
| user_id            | UUID           | não  | P3  | Dono (FK, cascade)                                                                                                                                                                                                                                                                |
| portfolio_id       | UUID           | não  | P3  | Carteira (FK composta com `user_id`, cascade; desde a 0010)                                                                                                                                                                                                                       |
| import_id          | UUID           | sim  | P3  | Importação de origem (desfazer a importação apaga os lançamentos dela)                                                                                                                                                                                                            |
| trade_date         | DATE           | não  | P2  | Data do negócio                                                                                                                                                                                                                                                                   |
| ticker             | VARCHAR(12)    | não  | P3  | Código do ativo                                                                                                                                                                                                                                                                   |
| side               | VARCHAR(4)     | não  | P2  | `buy` ou `sell` (check)                                                                                                                                                                                                                                                           |
| quantity           | NUMERIC(28,10) | não  | P2  | > 0 (check)                                                                                                                                                                                                                                                                       |
| unit_price         | NUMERIC(20,8)  | não  | P2  | ≥ 0 (check)                                                                                                                                                                                                                                                                       |
| fees               | NUMERIC(20,2)  | não  | P2  | Custos da operação, ≥ 0 (check)                                                                                                                                                                                                                                                   |
| currency           | VARCHAR(3)     | não  | P3  | `BRL` ou `USD`                                                                                                                                                                                                                                                                    |
| dedupe_key         | VARCHAR(64)    | não  | P3  | SHA-256 de data, ticker, lado, quantidade, preço, custos, moeda e ordem de ocorrência no arquivo                                                                                                                                                                                  |
| is_settlement_date | BOOLEAN        | não  | P3  | `true` quando a data é a da liquidação (extrato de Movimentação), não a do pregão: o mês do IR fica como estimativa. Padrão `false`; a importação do extrato marca e a correção da data por outra fonte (`retime_trade`) desmarca. Desde a 0008 (backfill: o que veio do extrato) |

- **Únicos:** `uq_trades__portfolio_id_dedupe_key` (idempotência) e `uq_trades__portfolio_id_id` (alvo da FK das taxas de nota, desde a 0029)
- **Índices:** `ix_trades__user_id_portfolio_id_trade_date`, `ix_trades__user_id_portfolio_id_ticker` (por ticker desde a 0009; com a carteira desde a 0011)
- **Linha do arquivo corrigida:** `edited_at` (TIMESTAMPTZ, nulo; desde a 0019) marca a correção feita pela pessoa; id, `import_id` e `dedupe_key` ficam (reimportar acha a linha e não traz a versão do arquivo de volta). Data corrigida de uma liquidação passa a valer como pregão.
- **Origem:** conectores `template_csv` e `b3_negociacao` via `POST /imports`, ou lançamento manual (`POST /trades`, `import_id` nulo). Todos editáveis e excluíveis (`PUT`/`DELETE /trades/{id}`); o do arquivo excluído deixa a chave em `import_exclusions`.
- **Nota de corretagem (ADR 0017):** aplicar uma nota grava em `fees` a parte dos custos de cada negócio e passa a data de liquidação para a do pregão; a `dedupe_key` não muda, e outra fonte que traga o pregão não apaga a taxa.
- **Derivados:** posição, preço médio, resultado realizado e alocação (`GET /portfolio`); IR mensal e relatório do IRPF (`GET /tax/monthly`, `GET /tax/irpf`), recalculados a cada consulta

## `income_events`

Proventos recebidos (dividendos, JCP, rendimentos de FII), manuais ou do Excel de Movimentação da B3.

| Coluna       | Tipo           | Nulo | PII | Descrição                                                                                                                          |
| ------------ | -------------- | ---- | --- | ---------------------------------------------------------------------------------------------------------------------------------- |
| id           | UUID           | não  | P3  | Identificador                                                                                                                      |
| user_id      | UUID           | não  | P3  | Dono (FK, cascade)                                                                                                                 |
| portfolio_id | UUID           | não  | P3  | Carteira (FK composta com `user_id`, cascade; desde a 0010)                                                                        |
| import_id    | UUID           | sim  | P3  | Importação de origem; nulo = manual. Desfazer a importação apaga (cascade)                                                         |
| ticker       | VARCHAR(12)    | não  | P3  | Código do ativo                                                                                                                    |
| kind         | VARCHAR(16)    | não  | P2  | `dividendo`, `jcp`, `rendimento` ou `outro` (check)                                                                                |
| pay_date     | DATE           | não  | P2  | Data do pagamento (crédito)                                                                                                        |
| ex_date      | DATE           | sim  | P3  | Data com, quando informada; ≤ `pay_date` (check)                                                                                   |
| quantity     | NUMERIC(28,10) | sim  | P2  | Quantidade que gerou o provento; > 0 (check)                                                                                       |
| amount       | NUMERIC(20,2)  | não  | P2  | Valor **recebido** como informado; > 0 (check)                                                                                     |
| currency     | VARCHAR(3)     | não  | P3  | `BRL` ou `USD` (check)                                                                                                             |
| dedupe_key   | VARCHAR(64)    | não  | P3  | SHA-256 de data, ativo, tipo, valor, moeda e ordem de ocorrência                                                                   |
| origin       | VARCHAR(8)     | não  | P3  | `manual`, `import` ou `auto` (estimado do anúncio público da B3, ADR 0011); desde a 0015                                           |
| gross_amount | NUMERIC(20,2)  | sim  | P2  | Bruto antes do IRRF, só nos estimados (`amount` é o líquido; ≥ amount)                                                             |
| edited_at    | TIMESTAMPTZ    | sim  | P3  | Provento corrigido pela pessoa (desde a 0019): o do arquivo mantém id, importação e chave; o manual ganha a chave dos campos novos |

- **Únicos:** `uq_income_events__portfolio_id_dedupe_key` · **Índices:** `ix_income_events__user_id_portfolio_id_pay_date` e `ix_income_events__import_id` (desfazer importação em cascata)
- **Derivados:** indicadores, série mensal, ranking e yield on cost (`GET /income`)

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

## `import_exclusions`

Linha de arquivo (negociação ou provento) que a pessoa excluiu (desde a 0019): importar de novo, ou outro arquivo com a mesma linha, não a traz de volta. Só a chave, sem ativo nem valor.

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                     |
| ----------------------- | ----------- | ---- | --- | ----------------------------------------------------------------------------- |
| id                      | UUID        | não  | P3  | Identificador                                                                 |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; índice)                                                    |
| portfolio_id            | UUID        | não  | P3  | Carteira (FK composta com `user_id`, cascade)                                 |
| kind                    | VARCHAR(6)  | não  | P3  | `trade` ou `income` (check)                                                   |
| dedupe_key              | VARCHAR(64) | não  | P3  | A chave da linha excluída (`trades.dedupe_key` ou `income_events.dedupe_key`) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                     |

- **Únicos:** `uq_import_exclusions__portfolio_id_kind_dedupe_key`
- **Uso:** `existing_keys` de negociações e de proventos inclui as chaves excluídas, então a importação as pula sem mudar o resto do fluxo. Desfazer a importação não as apaga.
- **LGPD:** na exportação v14 (carteira, tipo, chave e data); apagar a conta ou a carteira apaga (cascade). O downgrade da 0019 só esquece as chaves (as linhas já tinham saído).

## `brokerage_notes`

Nota de corretagem aplicada a uma carteira (desde a 0029, ADR 0017). O PDF e a senha **não** são guardados.

| Coluna                       | Tipo          | Nulo | PII | Descrição                                                                |
| ---------------------------- | ------------- | ---- | --- | ------------------------------------------------------------------------ |
| id                           | UUID          | não  | P3  | Identificador                                                            |
| user_id                      | UUID          | não  | P3  | Dono (FK, cascade)                                                       |
| portfolio_id                 | UUID          | não  | P3  | Carteira (FK composta com `user_id`, cascade)                            |
| number                       | VARCHAR(15)   | não  | P2  | Número da nota                                                           |
| trade_date / settlement_date | DATE          | não  | P2  | Pregão e liquidação                                                      |
| costs                        | NUMERIC(20,2) | não  | P2  | Custos da nota, ≥ 0 (check)                                              |
| withheld                     | NUMERIC(20,2) | não  | P2  | IRRF informado na nota, ≥ 0 (check); não é custo                         |
| file_name                    | VARCHAR(255)  | não  | P2  | Nome do arquivo, com sequências de 3 dígitos ou mais trocadas por `****` |
| file_sha256                  | VARCHAR(64)   | não  | P3  | SHA-256 do arquivo                                                       |
| dedupe_key                   | VARCHAR(64)   | não  | P3  | SHA-256 do número, do pregão e dos negócios (a mesma nota em outro PDF)  |
| created_at / updated_at      | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                |

- **Únicos:** `uq_brokerage_notes__portfolio_id_dedupe_key` (aplicar de novo substitui) e `uq_brokerage_notes__portfolio_id_id` · **Índice:** `ix_brokerage_notes__user_id_portfolio_id`
- **Teto:** 5 mil por pessoa · **LGPD:** na exportação v22; apagar a conta ou a carteira apaga (cascade). O downgrade da 0029 apaga a tabela; as taxas já escritas ficam nos lançamentos.

## `brokerage_note_fees`

O que uma nota mudou em um lançamento, com o valor anterior, para desfazer (desde a 0029).

| Coluna                       | Tipo          | Nulo | PII | Descrição                                                                                     |
| ---------------------------- | ------------- | ---- | --- | --------------------------------------------------------------------------------------------- |
| id                           | UUID          | não  | P3  | Identificador                                                                                 |
| user_id                      | UUID          | não  | P3  | Dono (FK, cascade)                                                                            |
| portfolio_id                 | UUID          | não  | P3  | Carteira (FKs compostas)                                                                      |
| note_id                      | UUID          | não  | P3  | Nota (FK composta com `portfolio_id`, cascade)                                                |
| trade_id                     | UUID          | não  | P3  | Lançamento (FK composta com `portfolio_id`, cascade); um registro por lançamento              |
| previous_fees / applied_fees | NUMERIC(20,2) | não  | P2  | Taxa de antes e a gravada pela nota, ≥ 0 (checks)                                             |
| previous_date / applied_date | DATE          | não  | P2  | Data de antes e a gravada                                                                     |
| previous_is_settlement       | BOOLEAN       | não  | P3  | Se a data de antes era a de liquidação                                                        |
| withheld                     | NUMERIC(20,2) | sim  | P2  | Só venda: a parte dela no IRRF confirmado da nota, ≥ 0 (check); nulo = estimar (desde a 0030) |
| created_at / updated_at      | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                                     |

- **Únicos:** `uq_brokerage_note_fees__trade_id` · **Índice:** `ix_brokerage_note_fees__user_id_portfolio_id_note_id`
- Desfazer só volta a taxa e a data que continuam como a nota deixou; se outra fonte confirmou o pregão depois, os valores "de antes" passam a ser os dela. Editar um lançamento manual (que é recriado) leva o registro para o novo; se a edição muda o negócio (e não só a taxa), `withheld` fica nulo.
- **LGPD:** `withheld` na exportação v23. O downgrade da 0030 apaga a coluna; a apuração volta a estimar. Nota aplicada antes da 0030 fica sem valor: ler o PDF e aplicar de novo.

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

| Coluna                  | Tipo        | Nulo | PII | Descrição                                              |
| ----------------------- | ----------- | ---- | --- | ------------------------------------------------------ |
| id                      | UUID        | não  | P3  | Identificador                                          |
| user_id / portfolio_id  | UUID        | não  | P3  | Dono e carteira (FK composta, cascade)                 |
| viewer_id               | UUID        | não  | P3  | Quem pode ver (FK, cascade); diferente do dono (check) |
| allow_quotes            | BOOLEAN     | não  | P3  | Permite consultar cotação para quem vê                 |
| last_viewed_at          | TIMESTAMPTZ | sim  | P2  | Última visualização                                    |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                              |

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
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                    |

## Colunas somadas depois

- `holdings.maturity_date` (DATE, nulo, P2) e `holdings.rate_label` (VARCHAR(40), nulo, P2): vencimento e taxa contratada, como texto (desde a 0034).
- `finance_transactions.tags` (VARCHAR(24)[], P2, em claro) e `finance_transactions.reconciled` (BOOLEAN, P3): etiquetas e "conferido" (desde a 0036).

## `user_asset_classes`

Classe escolhida pela pessoa para um ativo (preferência do usuário; o cadastro global de ativos, sem `user_id`, ainda não existe). Sem linha, vale a sugestão pelo código (`suggest_asset_class`).

| Coluna      | Tipo        | Nulo | PII | Descrição                                                                                                                                                   |
| ----------- | ----------- | ---- | --- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| user_id     | UUID        | não  | P3  | Dono (PK, FK, cascade)                                                                                                                                      |
| ticker      | VARCHAR(12) | não  | P3  | Código do ativo (PK)                                                                                                                                        |
| asset_class | VARCHAR(24) | não  | P3  | `acoes`, `fiis`, `etfs`, `bdrs`, `stocks`, `etfs_exterior`, `reits`, `renda_fixa`, `tesouro`, `fundos`, `cripto`, `caixa` ou `outros` (check; desde a 0003) |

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

| Coluna       | Tipo        | Nulo | PII | Descrição                                                           |
| ------------ | ----------- | ---- | --- | ------------------------------------------------------------------- |
| id / user_id | UUID        | não  | P3  | Identificador e dono (cascade)                                      |
| kind         | VARCHAR(8)  | não  | P3  | `expense` ou `income` (check)                                       |
| name         | VARCHAR(40) | não  | P3  | Nome (único por pessoa e tipo); as padrão entram no primeiro acesso |
| is_neutral   | BOOLEAN     | não  | P3  | Fora dos totais de gasto e receita (desde a 0026)                   |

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

| Coluna          | Tipo          | Nulo | PII             | Descrição                                                        |
| --------------- | ------------- | ---- | --------------- | ---------------------------------------------------------------- |
| id / user_id    | UUID          | não  | P3              | Identificador e dono                                             |
| account_id      | UUID          | não  | P3              | Conta (FK composta, cascade)                                     |
| import_id       | UUID          | sim  | P3              | Importação de origem (FK composta, cascade: desfazer apaga)      |
| posted_on       | DATE          | não  | P2              | Data do lançamento                                               |
| amount          | NUMERIC(20,2) | não  | P2              | Valor com sinal (saída negativa), na moeda da conta; ≠ 0 (check) |
| description     | BYTEA         | não  | **P1, cifrado** | Descrição (PIX traz nome de terceiros)                           |
| note            | BYTEA         | sim  | **P1, cifrado** | Observação da pessoa                                             |
| category_id     | UUID          | sim  | P3              | Categoria (FK composta)                                          |
| category_source | VARCHAR(6)    | sim  | P3              | `rule` ou `manual` (escolha manual nunca é trocada por regra)    |
| origin          | VARCHAR(6)    | não  | P3              | `manual`, `ofx` ou `table` (planilha, desde a 0021)              |
| dedupe_key      | VARCHAR(64)   | não  | P3              | HMAC (chave da pessoa) de `origem                                | fitid | FITID`(ou o identificador da linha da planilha) ou de`origem | data | valor | descrição | ordem`; `origem`=`ofx`, `table`ou`manual`. Único por conta. OFX e planilha da mesma operação não se reconhecem |
| transfer_id     | UUID          | sim  | P3              | O mesmo nos dois lados de uma transferência                      |

- **Índices:** `(user_id, posted_on)`, `(account_id, posted_on)`, `import_id`, `(user_id, transfer_id)` parcial (só transferências); único `(account_id, dedupe_key)`.

### `finance_rules`

| Coluna                  | Tipo          | Nulo | PII             | Descrição                                                    |
| ----------------------- | ------------- | ---- | --------------- | ------------------------------------------------------------ |
| id / user_id            | UUID          | não  | P3              | Identificador e dono                                         |
| pattern                 | BYTEA         | não  | **P1, cifrado** | Texto normalizado ("descrição contém"); costuma trazer nomes |
| category_id             | UUID          | não  | P3              | Categoria (FK composta)                                      |
| account_id              | UUID          | sim  | P3              | Só nesta conta (FK composta, cascade)                        |
| min_amount / max_amount | NUMERIC(20,2) | sim  | P3              | Faixa de valor absoluto (check: mín ≤ máx)                   |

### `finance_budgets`

Orçamento por categoria de gasto (Finanças F3, desde a 0022), em reais.

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                                                                                   |
| ----------------------- | ------------- | ---- | --- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| id / user_id            | UUID          | não  | P3  | Identificador e dono (FK, cascade)                                                                                                          |
| category_id             | UUID          | não  | P3  | Categoria de gasto (FK composta, cascade: apagar a categoria apaga o orçamento)                                                             |
| month                   | DATE          | sim  | P2  | Nulo = padrão de todo mês; preenchido = exceção daquele mês (dia 1º, check). Únicos parciais: um padrão e uma exceção por mês por categoria |
| amount                  | NUMERIC(20,2) | não  | P2  | Valor do mês (check: > 0)                                                                                                                   |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                                                                                                                                   |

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

## `financial_goals`

Metas salvas da pessoa, em reais (desde a 0025): patrimônio líquido ou renda passiva por mês.

| Coluna                  | Tipo          | Nulo | PII | Descrição                               |
| ----------------------- | ------------- | ---- | --- | --------------------------------------- |
| user_id                 | UUID          | não  | P3  | Dono (FK, cascade; PK com `kind`)       |
| kind                    | VARCHAR(16)   | não  | P3  | `net_worth` ou `passive_income` (check) |
| target                  | NUMERIC(20,2) | não  | P2  | Valor da meta (check: > 0)              |
| target_month            | DATE          | sim  | P3  | Mês-alvo (dia 1º, check)                |
| created_at / updated_at | TIMESTAMPTZ   | não  | P3  | Auditoria                               |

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

| Coluna                  | Tipo        | Nulo | PII | Descrição                                                                              |
| ----------------------- | ----------- | ---- | --- | -------------------------------------------------------------------------------------- |
| user_id                 | UUID        | não  | P3  | Dono (FK, cascade; PK com `ticker`)                                                    |
| ticker                  | VARCHAR(12) | não  | P3  | Código do ativo                                                                        |
| sector                  | VARCHAR(60) | sim  | P3  | Setor (ramo): digitado ou sugerido pela B3                                             |
| segment                 | VARCHAR(60) | sim  | P3  | Segmento: digitado ou sugerido pela B3 (ações)                                         |
| manager                 | VARCHAR(80) | sim  | P3  | Gestora: digitada ou dos dados abertos da CVM (FIIs)                                   |
| administrator           | VARCHAR(80) | sim  | P3  | Administrador: digitado ou dos dados abertos da CVM (FIIs); desde a 0017               |
| region                  | VARCHAR(13) | sim  | P3  | `nacional` ou `internacional` escolhida; nulo = automática pela classe e moeda (check) |
| created_at / updated_at | TIMESTAMPTZ | não  | P3  | Auditoria                                                                              |

- **LGPD:** exportação v12 (`asset_profiles`); apagar a conta apaga (cascade).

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

## `watchlist_items`

Ativos que a pessoa quer acompanhar (comprar no futuro, ver se compensam), negociados ou não (desde a 0007).

| Coluna                  | Tipo          | Nulo | PII | Descrição                                                                        |
| ----------------------- | ------------- | ---- | --- | -------------------------------------------------------------------------------- |
| user_id                 | UUID          | não  | P3  | Dono (PK, FK, cascade)                                                           |
| ticker                  | VARCHAR(12)   | não  | P3  | Código do ativo, validado como no ledger (PK)                                    |
| currency                | VARCHAR(3)    | não  | P3  | `BRL` ou `USD` (check)                                                           |
| ceiling_price           | NUMERIC(20,8) | sim  | P2  | Preço teto opcional; > 0 (check) e < 10^12 (aplicação)                           |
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

- **Índices:** `ix_audit_events__user_id_created_at` · **Leitura:** `GET /account/activity` e exportação

## `corporate_events`

Desdobro, grupamento, bonificação e subscrição, do extrato de Movimentação da B3 ou lançados à mão. Entram no motor de posição junto com as negociações.

| Coluna       | Tipo           | Nulo | PII | Descrição                                                                                                        |
| ------------ | -------------- | ---- | --- | ---------------------------------------------------------------------------------------------------------------- |
| id           | UUID           | não  | P3  | Identificador                                                                                                    |
| user_id      | UUID           | não  | P3  | Dono (FK, cascade)                                                                                               |
| portfolio_id | UUID           | não  | P3  | Carteira (FK composta com `user_id`, cascade; desde a 0010)                                                      |
| import_id    | UUID           | sim  | P3  | Importação de origem; nulo = manual. Desfazer a importação apaga (cascade)                                       |
| event_date   | DATE           | não  | P2  | Data do evento no extrato                                                                                        |
| ticker       | VARCHAR(12)    | não  | P3  | Código do ativo                                                                                                  |
| kind         | VARCHAR(16)    | não  | P3  | `split` (desdobro), `reverse_split` (grupamento), `bonus` ou `subscription` (check)                              |
| quantity     | NUMERIC(28,10) | não  | P2  | Ações recebidas; no grupamento, a nova quantidade total; > 0 (check)                                             |
| unit_cost    | NUMERIC(20,8)  | sim  | P2  | Custo por ação de bonificação/subscrição; nulo = **pendente**; só nesses dois tipos e ≥ 0 (checks)               |
| currency     | VARCHAR(3)     | não  | P3  | `BRL` ou `USD` (check)                                                                                           |
| dedupe_key   | VARCHAR(64)    | não  | P3  | SHA-256 de data, ativo, tipo, quantidade, moeda e ocorrência (sem o custo: informá-lo não duplica ao reimportar) |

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

Taxas diárias de índices públicos para comparar o rendimento (hoje só o CDI, série 12 do SGS do Banco Central). Referência global: **sem `user_id`** (regra sql.md). Só dias já publicados; dado fechado não é buscado de novo (ADR 0005).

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
