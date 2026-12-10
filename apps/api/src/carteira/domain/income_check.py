"""Conferência dos proventos lançados com o histórico de um provedor (ex.: Yahoo).

Só aponta diferenças para a pessoa revisar; nunca altera nada.

- **Esperado:** cada provento do provedor (data-ex, valor por ação da época) vezes a
  quantidade em carteira no fim do dia anterior à data-ex. Sem quantidade, nada é
  esperado.
- **Pareamento** de cada lançamento (vários no mesmo dia de pagamento contam como um):
  com a data com, o provento do provedor com data-ex até `MAX_EX_GAP_DAYS` dias depois;
  sem ela, o provento com a data-ex mais próxima antes do pagamento (até
  `MAX_PAY_GAP_DAYS` dias), de preferência um ainda sem par.
- **Diferenças:** `missing` (o provedor tem e não há lançamento), `extra` (lançamento sem
  par no provedor) e `different` (valor fora da tolerância: `RELATIVE_TOLERANCE` do
  esperado e no mínimo `MIN_ABSOLUTE_TOLERANCE`). O lançado é o **recebido** (JCP
  líquido do IR; no exterior, líquido da retenção) e o provedor pode trazer o bruto: a
  diferença aparece e a pessoa decide.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum

from carteira.domain.income import RECURRING_INCOME, IncomeEvent
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money

MAX_EX_GAP_DAYS = 7
MAX_PAY_GAP_DAYS = 400
RELATIVE_TOLERANCE = Decimal("0.02")
MIN_ABSOLUTE_TOLERANCE = Decimal("0.05")
_CENT = Decimal("0.01")


class CheckStatus(StrEnum):
    MISSING = "missing"
    EXTRA = "extra"
    DIFFERENT = "different"


@dataclass(frozen=True, slots=True)
class ProviderDividend:
    ex_date: date
    per_share: Decimal


@dataclass(frozen=True, slots=True)
class CheckItem:
    ticker: str
    currency: Currency
    status: CheckStatus
    ex_date: date | None  # do provedor
    pay_date: date | None  # do lançamento
    quantity: Decimal | None  # em carteira na véspera da data-ex
    per_share: Decimal | None
    expected: Money | None
    recorded: Money | None


@dataclass(slots=True)
class _Expected:
    dividend: ProviderDividend
    quantity: Decimal
    amount: Money
    recorded: Money | None = None
    pay_date: date | None = None


def check_ticker(
    ticker: str,
    currency: Currency,
    provider: Sequence[ProviderDividend],
    quantity_before: Mapping[date, Decimal],
    recorded: Iterable[IncomeEvent],
    *,
    start: date,
) -> list[CheckItem]:
    """Diferenças de um ativo. `quantity_before[data-ex]`: quantidade no fim da véspera.

    Proventos do provedor antes de `start` só servem de par (um pagamento no período
    pode ser de uma data-ex anterior); só os de `start` em diante podem faltar.
    """
    expected = _expected(provider, quantity_before, currency)
    unmatched: list[tuple[date, Money]] = []
    for pay_date, ex_hint, amount in _grouped(ticker, currency, recorded):
        target = _match(expected, pay_date, ex_hint)
        if target is None:
            unmatched.append((pay_date, amount))
            continue
        target.recorded = amount if target.recorded is None else target.recorded + amount
        target.pay_date = target.pay_date or pay_date
    items = [
        CheckItem(ticker, currency, CheckStatus.EXTRA, None, pay, None, None, None, amount)
        for pay, amount in unmatched
        if pay >= start
    ]
    for item in expected:
        status = _status(item)
        if status is None or (status is CheckStatus.MISSING and item.dividend.ex_date < start):
            continue
        items.append(
            CheckItem(
                ticker,
                currency,
                status,
                item.dividend.ex_date,
                item.pay_date,
                item.quantity,
                item.dividend.per_share,
                item.amount,
                item.recorded,
            )
        )
    return sorted(items, key=lambda i: (i.ex_date or i.pay_date or start, i.status.value))


def _expected(
    provider: Sequence[ProviderDividend],
    quantity_before: Mapping[date, Decimal],
    currency: Currency,
) -> list[_Expected]:
    result: list[_Expected] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for dividend in sorted(provider, key=lambda d: d.ex_date):
            quantity = quantity_before.get(dividend.ex_date, Decimal(0))
            if quantity <= 0:
                continue
            amount = (dividend.per_share * quantity).quantize(_CENT, rounding=ROUND_HALF_EVEN)
            result.append(_Expected(dividend, quantity, Money(amount, currency)))
    return result


def _grouped(
    ticker: str, currency: Currency, recorded: Iterable[IncomeEvent]
) -> list[tuple[date, date | None, Money]]:
    """Lançamentos recorrentes do ativo somados por (pagamento, data com)."""
    totals: defaultdict[tuple[date, date | None], Money] = defaultdict(lambda: Money.zero(currency))
    for event in recorded:
        if (
            event.ticker == ticker
            and event.amount.currency is currency
            and event.kind in RECURRING_INCOME
        ):
            totals[(event.pay_date, event.ex_date)] += event.amount
    return [(pay, ex, amount) for (pay, ex), amount in sorted(totals.items(), key=_key)]


def _key(item: tuple[tuple[date, date | None], Money]) -> tuple[date, date]:
    (pay, ex), _ = item
    return (pay, ex or pay)


def _match(expected: list[_Expected], pay_date: date, ex_hint: date | None) -> _Expected | None:
    if ex_hint is not None:
        after = [
            e
            for e in expected
            if timedelta(0) < e.dividend.ex_date - ex_hint <= timedelta(days=MAX_EX_GAP_DAYS)
        ]
        return after[0] if after else None
    before = [
        e
        for e in expected
        if timedelta(0) <= pay_date - e.dividend.ex_date <= timedelta(days=MAX_PAY_GAP_DAYS)
    ]
    if not before:
        return None
    free = [e for e in before if e.recorded is None]
    return (free or before)[-1]


def _status(item: _Expected) -> CheckStatus | None:
    if item.recorded is None:
        return CheckStatus.MISSING
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        gap = abs(item.recorded.amount - item.amount.amount)
        tolerance = max(item.amount.amount * RELATIVE_TOLERANCE, MIN_ABSOLUTE_TOLERANCE)
    return CheckStatus.DIFFERENT if gap > tolerance else None
