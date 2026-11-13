# carteira.domain: regras de negócio puras

Coração do sistema. Código **sem I/O**: não acessa banco, rede, arquivo nem relógio do sistema; recebe dados e devolve resultados. Por isso é 100% testável com testes unitários e de propriedade.

| Item | Para que serve |
|---|---|
| `errors.py` | Hierarquia de erros de domínio: `DomainError` (base), `InvalidAmountError`, `CurrencyMismatchError`, `InvalidTransactionError`, `InsufficientPositionError`. Mensagens em pt-BR (vão ao usuário), sem PII. |
| `money.py` | `Currency` (BRL, USD) e `Money(amount, currency)`: valor sempre `Decimal` finito (float, int e str são rejeitados); soma/subtração só na mesma moeda; multiplicação só por `Decimal`; `Money.zero(moeda)`. |
| `ledger.py` | Lançamentos canônicos, a fonte da verdade: `Trade` (compra/venda com quantidade, preço unitário e custos da operação, validados; ticker normalizado) e `Split` (desdobramento/grupamento por fator, com efeito na data-ex). `LedgerEntry` = `Trade` ou `Split`. |
| `portfolio` | Carteira derivada do ledger: posições abertas, preço médio e resultados realizados (ver [portfolio/README.md](portfolio/README.md)). |

## Exemplo

```python
from datetime import date
from decimal import Decimal
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import build_portfolio

brl = lambda v: Money(Decimal(v), Currency.BRL)
state = build_portfolio(
    [
        Trade(date(2026, 3, 2), "PETR4", TradeSide.BUY, Decimal("100"), brl("10.00"), brl("10.00")),
        Trade(date(2026, 3, 3), "PETR4", TradeSide.SELL, Decimal("40"), brl("15.00"), brl("4.00")),
    ]
)
state.positions["PETR4"].average_cost  # R$ 10,10 (custos entram no preço médio)
state.realized[0].profit  # R$ 192,00 (596,00 líquido − 404,00 de custo)
```

## Ainda não coberto (próximas etapas)

- Bonificação, amortização, subscrição e leilão de frações.
- Separação de day trade (o preço médio do swing trade exclui operações de day trade).
- `AssetClass`/`Asset` (classe de ativo para regras fiscais).

> Os custos da operação entram no preço médio, convenção das plataformas e base do cálculo de IR. Antes de o motor fiscal usar este valor, a regra deve ser validada na fonte (skill `tax-rules`, status `confirmar`).

Regras de código: `.claude/rules/python.md` e `.claude/rules/money-and-dates.md`.
