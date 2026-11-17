# Modelo de dados: contas, importações, lançamentos, proventos e metas

> Dicionário de dados (skill `data-doc`). Fica em `docs/architecture/` porque a regra `Read(./data/**)` do `.claude/settings.json` também bloqueia `docs/data/`.

```mermaid
erDiagram
    users ||--o{ sessions : "tem"
    users ||--o{ imports : "faz"
    users ||--o{ trades : "possui"
    imports |o--o{ trades : "originou"
    users ||--o{ income_events : "recebe"
    imports |o--o{ income_events : "originou"
    users ||--o{ user_asset_classes : "classifica"
    users ||--o{ allocation_targets : "define"
    users ||--o{ audit_events : "registra"
```

## `users`

Uma conta (você ou um familiar). Todos os demais dados pertencem a um usuário.

| Coluna | Tipo | Nulo | PII | Descrição |
|---|---|---|---|---|
| id | UUID | não | P3 | Identificador |
| email | VARCHAR(254) | não | P1 | E-mail normalizado (minúsculo); único; nunca logado |
| password_hash | VARCHAR(255) | não | P0 | Hash Argon2id; a senha nunca é gravada |
| created_at / updated_at | TIMESTAMPTZ | não | P3 | Auditoria |

- **Únicos:** `uq_users__email`

## `sessions`

Uma sessão de login aberta (cookie `carteira_session`).

| Coluna | Tipo | Nulo | PII | Descrição |
|---|---|---|---|---|
| token_hash | VARCHAR(64) | não | P0 | SHA-256 do token do cookie (PK); o token em si não é gravado |
| user_id | UUID | não | P3 | Dono (FK, cascade) |
| expires_at | TIMESTAMPTZ | não | P3 | Expira em 30 dias; expiradas são apagadas a cada login |

## `imports`

Cada arquivo enviado e salvo.

| Coluna | Tipo | Nulo | PII | Descrição |
|---|---|---|---|---|
| id | UUID | não | P3 | Identificador |
| user_id | UUID | não | P3 | Dono (FK, cascade) |
| source | VARCHAR(32) | não | P3 | `template_csv`, `b3_negociacao` ou `b3_movimentacao` (proventos) |
| file_name | VARCHAR(255) | não | P2 | Nome do arquivo enviado |
| file_sha256 | VARCHAR(64) | não | P3 | Hash do conteúdo; o mesmo arquivo não é importado duas vezes |
| trades_read / trades_inserted | INTEGER | não | P2 | Itens no arquivo / quantos eram novos; cada conta tem até 50 mil lançamentos e 50 mil proventos (lançamentos ou, em `b3_movimentacao`, proventos) |

- **Únicos:** `uq_imports__user_id_file_sha256`
- O conteúdo do arquivo **não** é guardado, só os lançamentos extraídos.

## `trades`

Ledger de compras e vendas: a fonte da verdade. Posição, preço médio e resultados são derivados daqui.

| Coluna | Tipo | Nulo | PII | Descrição |
|---|---|---|---|---|
| id | UUID | não | P3 | Identificador |
| user_id | UUID | não | P3 | Dono (FK, cascade) |
| import_id | UUID | sim | P3 | Importação de origem (desfazer a importação apaga os lançamentos dela) |
| trade_date | DATE | não | P2 | Data do negócio |
| ticker | VARCHAR(12) | não | P3 | Código do ativo |
| side | VARCHAR(4) | não | P2 | `buy` ou `sell` (check) |
| quantity | NUMERIC(28,10) | não | P2 | > 0 (check) |
| unit_price | NUMERIC(20,8) | não | P2 | ≥ 0 (check) |
| fees | NUMERIC(20,2) | não | P2 | Custos da operação, ≥ 0 (check) |
| currency | VARCHAR(3) | não | P3 | `BRL` ou `USD` |
| dedupe_key | VARCHAR(64) | não | P3 | SHA-256 de data, ticker, lado, quantidade, preço, custos, moeda e ordem de ocorrência no arquivo |

- **Únicos:** `uq_trades__user_id_dedupe_key` (idempotência)
- **Índices:** `ix_trades__user_id_trade_date`
- **Origem:** conectores `template_csv` e `b3_negociacao` via `POST /imports`, ou lançamento manual (`POST /trades`, `import_id` nulo; editável e excluível)
- **Derivados:** posição, preço médio, resultado realizado e alocação (`GET /portfolio`)

## `income_events`

Proventos recebidos (dividendos, JCP, rendimentos de FII), manuais ou do Excel de Movimentação da B3.

| Coluna | Tipo | Nulo | PII | Descrição |
|---|---|---|---|---|
| id | UUID | não | P3 | Identificador |
| user_id | UUID | não | P3 | Dono (FK, cascade) |
| import_id | UUID | sim | P3 | Importação de origem; nulo = manual. Desfazer a importação apaga (cascade) |
| ticker | VARCHAR(12) | não | P3 | Código do ativo |
| kind | VARCHAR(16) | não | P2 | `dividendo`, `jcp`, `rendimento` ou `outro` (check) |
| pay_date | DATE | não | P2 | Data do pagamento (crédito) |
| ex_date | DATE | sim | P3 | Data com, quando informada; ≤ `pay_date` (check) |
| quantity | NUMERIC(28,10) | sim | P2 | Quantidade que gerou o provento; > 0 (check) |
| amount | NUMERIC(20,2) | não | P2 | Valor **recebido** como informado; > 0 (check) |
| currency | VARCHAR(3) | não | P3 | `BRL` ou `USD` (check) |
| dedupe_key | VARCHAR(64) | não | P3 | SHA-256 de data, ativo, tipo, valor, moeda e ordem de ocorrência |

- **Únicos:** `uq_income_events__user_id_dedupe_key` · **Índices:** `ix_income_events__user_id_pay_date` e `ix_income_events__import_id` (desfazer importação em cascata)
- **Derivados:** indicadores, série mensal, ranking e yield on cost (`GET /income`)

## `user_asset_classes`

Classe escolhida pela pessoa para um ativo (preferência do usuário; o cadastro global de ativos, sem `user_id`, ainda não existe). Sem linha, vale a sugestão pelo código (`suggest_asset_class`).

| Coluna | Tipo | Nulo | PII | Descrição |
|---|---|---|---|---|
| user_id | UUID | não | P3 | Dono (PK, FK, cascade) |
| ticker | VARCHAR(12) | não | P3 | Código do ativo (PK) |
| asset_class | VARCHAR(24) | não | P3 | `acoes`, `fiis`, `etfs`, `bdrs`, `stocks`, `etfs_exterior`, `reits` ou `outros` (check) |

## `allocation_targets`

Meta de cada classe dentro do patrimônio de uma moeda (as metas de uma moeda somam 100%, validado na aplicação).

| Coluna | Tipo | Nulo | PII | Descrição |
|---|---|---|---|---|
| user_id | UUID | não | P3 | Dono (PK, FK, cascade) |
| currency | VARCHAR(3) | não | P3 | `BRL` ou `USD` (PK, check) |
| asset_class | VARCHAR(24) | não | P3 | Classe (PK, check) |
| target_pct | NUMERIC(5,2) | não | P2 | Meta em %, entre 0 e 100 (check) |

## `audit_events`

O que mudou na conta e quando, sem valores (importar, desfazer, lançamentos, proventos, classes, metas, sessões revogadas).

| Coluna | Tipo | Nulo | PII | Descrição |
|---|---|---|---|---|
| id | UUID | não | P3 | Identificador |
| user_id | UUID | não | P3 | Dono (FK, cascade: apagar a conta apaga a auditoria) |
| action | VARCHAR(48) | não | P3 | Ex.: `import.created`, `trade.deleted`, `targets.updated` |
| detail | VARCHAR(200) | não | P2 | Resumo: ativo e tipo, ou nome do arquivo e contagem; nunca valores |

- **Índices:** `ix_audit_events__user_id_created_at` · **Leitura:** `GET /account/activity` e exportação
