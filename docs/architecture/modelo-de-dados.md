# Modelo de dados: contas, importações e lançamentos

> Dicionário de dados (skill `data-doc`). Fica em `docs/architecture/` porque a regra `Read(./data/**)` do `.claude/settings.json` também bloqueia `docs/data/`.

```mermaid
erDiagram
    users ||--o{ sessions : "tem"
    users ||--o{ imports : "faz"
    users ||--o{ trades : "possui"
    imports |o--o{ trades : "originou"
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
| source | VARCHAR(32) | não | P3 | `template_csv` ou `b3_negociacao` |
| file_name | VARCHAR(255) | não | P2 | Nome do arquivo enviado |
| file_sha256 | VARCHAR(64) | não | P3 | Hash do conteúdo; o mesmo arquivo não é importado duas vezes |
| trades_read / trades_inserted | INTEGER | não | P2 | Lançamentos no arquivo / quantos eram novos |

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
- **Origem:** conectores `template_csv` e `b3_negociacao` via `POST /imports`
- **Derivados:** posição, preço médio, resultado realizado e alocação (`GET /portfolio`)
