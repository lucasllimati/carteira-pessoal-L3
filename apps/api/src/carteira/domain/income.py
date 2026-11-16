"""Proventos recebidos (dividendos, JCP, rendimentos de FII) e suas agregações.

O valor guardado é o **recebido**, como informado pela fonte (extrato da B3 ou a
pessoa). O domínio não calcula IR de JCP nem converte moeda: reais e dólares somam
separados. "Últimos 12 meses" são os 12 meses do calendário terminando no mês atual.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext
from enum import StrEnum

from carteira.domain.calendar import YearMonth
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money

_HUNDRED = Decimal(100)
_WINDOW_MONTHS = 12


class IncomeKind(StrEnum):
    DIVIDEND = "dividendo"
    JCP = "jcp"
    FII_INCOME = "rendimento"
    OTHER = "outro"


def _is_plain_date(value: object) -> bool:
    return isinstance(value, date) and not isinstance(value, datetime)


@dataclass(frozen=True, slots=True)
class IncomeEvent:
    pay_date: date
    ticker: str
    kind: IncomeKind
    amount: Money
    ex_date: date | None = None
    quantity: Decimal | None = None

    def __post_init__(self) -> None:
        if not _is_plain_date(self.pay_date):
            raise InvalidTransactionError("Data de pagamento deve ser uma data.")
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        try:
            object.__setattr__(self, "kind", IncomeKind(self.kind))
        except ValueError:
            raise InvalidTransactionError("Tipo de provento desconhecido.") from None
        if self.amount.amount <= 0:
            raise InvalidTransactionError("Valor do provento deve ser positivo.")
        if self.ex_date is not None:
            if not _is_plain_date(self.ex_date):
                raise InvalidTransactionError("Data com deve ser uma data.")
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
            {name: Money.zero(currency) for name in ("total", "window", "this", "previous")},
        )
        month = YearMonth.from_date(event.pay_date)
        bucket["total"] += event.amount
        if start <= event.pay_date and month <= current:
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
            )
            for currency, bucket in sums.items()
        }


def yield_on_cost(income: Money, cost: Money) -> Decimal | None:
    """Proventos / custo da posição x 100. Sem custo positivo, não há yield."""
    if income.currency != cost.currency or cost.amount <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return income.amount / cost.amount * _HUNDRED
