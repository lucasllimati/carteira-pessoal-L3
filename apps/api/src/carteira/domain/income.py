"""Proventos recebidos (dividendos, JCP, rendimentos de FII) e suas agregações.

O valor guardado é o **recebido**, como informado pela fonte (extrato da B3 ou a
pessoa). O domínio não calcula IR de JCP nem converte moeda: reais e dólares somam
separados. "Últimos 12 meses" são os 12 meses do calendário terminando no mês atual.

**Recebido** é o que tem pagamento até hoje; o que ainda vai cair (anunciado ou estimado
com data futura) fica fora dos totais e aparece como "a receber".
"""

from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from enum import StrEnum

from carteira.domain.calendar import YearMonth
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.ledger import normalize_ticker, require_business_date
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money

_HUNDRED = Decimal(100)
_WINDOW_MONTHS = 12


class IncomeKind(StrEnum):
    DIVIDEND = "dividendo"
    JCP = "jcp"
    FII_INCOME = "rendimento"
    OTHER = "outro"


# Proventos que se repetem: base da sugestão Bazin e do número mágico.
RECURRING_INCOME = frozenset({IncomeKind.DIVIDEND, IncomeKind.JCP, IncomeKind.FII_INCOME})


@dataclass(frozen=True, slots=True)
class IncomeEvent:
    pay_date: date
    ticker: str
    kind: IncomeKind
    amount: Money
    ex_date: date | None = None
    quantity: Decimal | None = None

    def __post_init__(self) -> None:
        require_business_date(self.pay_date, "Data de pagamento")
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        try:
            object.__setattr__(self, "kind", IncomeKind(self.kind))
        except ValueError:
            raise InvalidTransactionError("Tipo de provento desconhecido.") from None
        if self.amount.amount <= 0:
            raise InvalidTransactionError("Valor do provento deve ser positivo.")
        if self.ex_date is not None:
            require_business_date(self.ex_date, "Data com")
            if self.ex_date > self.pay_date:
                raise InvalidTransactionError("A data com não pode ser depois do pagamento.")
        if self.quantity is not None and (not self.quantity.is_finite() or self.quantity <= 0):
            raise InvalidTransactionError("Quantidade do provento deve ser positiva.")


@dataclass(frozen=True, slots=True)
class IncomeSummary:
    currency: Currency
    total: Money
    last_12_months: Money
    monthly_average: Money
    this_month: Money
    previous_month: Money
    upcoming: Money  # pagamento depois de hoje: ainda não recebido


def income_by_month(events: Iterable[IncomeEvent]) -> dict[tuple[YearMonth, Currency], Money]:
    totals: dict[tuple[YearMonth, Currency], Money] = {}
    for event in events:
        key = (YearMonth.from_date(event.pay_date), event.amount.currency)
        totals[key] = totals.get(key, Money.zero(event.amount.currency)) + event.amount
    return totals


def income_by_ticker(
    events: Iterable[IncomeEvent], since: date | None = None
) -> dict[tuple[str, Currency], Money]:
    totals: dict[tuple[str, Currency], Money] = {}
    for event in events:
        if since is not None and event.pay_date < since:
            continue
        key = (event.ticker, event.amount.currency)
        totals[key] = totals.get(key, Money.zero(event.amount.currency)) + event.amount
    return totals


def window_start(today: date) -> date:
    """Primeiro dia da janela de 12 meses que termina no mês de `today`."""
    return YearMonth.from_date(today).shift(1 - _WINDOW_MONTHS).first_day()


def income_summary(events: Iterable[IncomeEvent], today: date) -> dict[Currency, IncomeSummary]:
    current = YearMonth.from_date(today)
    previous = current.previous()
    start = window_start(today)
    sums: dict[Currency, dict[str, Money]] = {}
    for event in events:
        currency = event.amount.currency
        bucket = sums.setdefault(
            currency,
            {n: Money.zero(currency) for n in ("total", "window", "this", "previous", "upcoming")},
        )
        if event.pay_date > today:
            bucket["upcoming"] += event.amount
            continue
        month = YearMonth.from_date(event.pay_date)
        bucket["total"] += event.amount
        if start <= event.pay_date:
            bucket["window"] += event.amount
        if month == current:
            bucket["this"] += event.amount
        elif month == previous:
            bucket["previous"] += event.amount
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return {
            currency: IncomeSummary(
                currency=currency,
                total=bucket["total"],
                last_12_months=bucket["window"],
                monthly_average=Money(bucket["window"].amount / _WINDOW_MONTHS, currency),
                this_month=bucket["this"],
                previous_month=bucket["previous"],
                upcoming=bucket["upcoming"],
            )
            for currency, bucket in sums.items()
        }


def yield_on_cost(income: Money, cost: Money) -> Decimal | None:
    """Proventos / custo da posição x 100. Sem custo positivo, não há yield."""
    if income.currency != cost.currency or cost.amount <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return income.amount / cost.amount * _HUNDRED


@dataclass(frozen=True, slots=True)
class OutlookMonth:
    month: YearMonth
    announced: Money  # já registrado com pagamento nesse mês (anunciado ou estimado)
    expected: Money  # por ativo, o maior entre o anunciado e o do mesmo mês no último ano


def income_outlook(
    events: Iterable[IncomeEvent], held: Collection[str], today: date
) -> dict[Currency, list[OutlookMonth]]:
    """Os próximos 12 meses, a partir do que vem: para cada ativo **ainda na carteira**, o
    maior entre o que já está registrado para o mês e o que ele pagou no mesmo mês do
    calendário no último ano. É uma referência ("se repetir"), não uma promessa: não
    considera compras, vendas futuras nem mudança de política de distribuição."""
    first = YearMonth.from_date(today).next()
    months = [first.shift(i) for i in range(_WINDOW_MONTHS)]
    year_ago = today.replace(year=today.year - 1, day=min(today.day, 28))
    announced: dict[tuple[Currency, str, YearMonth], Decimal] = defaultdict(Decimal)
    repeated: dict[tuple[Currency, str, int], Decimal] = defaultdict(Decimal)
    currencies: set[Currency] = set()
    for item in events:
        currency, amount = item.amount.currency, item.amount.amount
        currencies.add(currency)
        month = YearMonth.from_date(item.pay_date)
        if item.pay_date > today:
            announced[(currency, item.ticker, month)] += amount
        elif item.pay_date > year_ago and item.ticker in held:
            repeated[(currency, item.ticker, month.month)] += amount
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        result: dict[Currency, list[OutlookMonth]] = {}
        for currency in sorted(currencies, key=lambda c: c.value):
            tickers = {t for c, t, _ in [*announced, *repeated] if c is currency}
            result[currency] = [
                OutlookMonth(
                    m,
                    Money(
                        sum(
                            (announced.get((currency, t, m), Decimal(0)) for t in tickers),
                            Decimal(0),
                        ),
                        currency,
                    ),
                    Money(
                        sum(
                            (
                                max(
                                    announced.get((currency, t, m), Decimal(0)),
                                    repeated.get((currency, t, m.month), Decimal(0)),
                                )
                                for t in tickers
                            ),
                            Decimal(0),
                        ),
                        currency,
                    ),
                )
                for m in months
            ]
    return result
