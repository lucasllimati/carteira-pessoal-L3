---
paths:
  - "apps/api/src/**/*.py"
  - "apps/api/migrations/**"
  - "apps/web/src/**"
---

# Dinheiro, quantidades, câmbio e datas

## Valores
- Python: sempre `decimal.Decimal`, criado a partir de `str` (`Decimal("10.5")`), nunca de `float`.
- Banco: `NUMERIC`, nunca `FLOAT`/`REAL`/`MONEY`.
  - Valor monetário: `NUMERIC(20, 2)`; preço unitário: `NUMERIC(20, 8)`; quantidade: `NUMERIC(28, 10)` (cotas de fundo e frações).
- Todo valor monetário anda com `currency` (ISO 4217: `BRL`, `USD`...). Tipo de domínio: `Money(amount, currency)`.
- Somar moedas diferentes é erro; converter explicitamente com taxa datada.
- API: valores trafegam como **string decimal** no JSON (`"1234.56"`); web nunca faz conta com `number` para persistir.
- Arredondamento só na borda (exibição, DARF, declaração), com modo explícito no código (`ROUND_HALF_EVEN` padrão; regra fiscal define o seu e cita a fonte).

## Câmbio
- Taxas guardadas por data e tipo (`ptax_buy`, `ptax_sell`); nunca "taxa atual" em cálculo histórico.
- Qual PTAX usar em cada cálculo fiscal é definido em `docs/fiscal/` com fonte legal.

## Datas e horas
- Instantes: `datetime` com timezone, gravado em `TIMESTAMPTZ` UTC. `datetime.now()` sem tz é proibido (ruff DTZ).
- Datas de negócio (pregão, data-com, pagamento, competência, vencimento): `date` / `DATE`, no fuso `America/Sao_Paulo`.
- Mês de apuração de IR: tipo `YearMonth`, nunca string.
- Web: formatar com `Intl` em `pt-BR`; a centralização fica em `apps/web/src/lib/format.ts`.
