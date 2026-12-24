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
  líquido do IR) e o provedor pode trazer o bruto: a diferença aparece e a pessoa decide.
- **Em dólar**, o esperado é o líquido dos 30% retidos nos EUA (`withheld_abroad`), com o
  bruto ao lado. O lançado confere se bater com o líquido **ou** com o bruto: a pessoa pode
  ter digitado qualquer um dos dois, e a corretora pode não ter retido.
- **Par certo** (`CheckItem.sure`): o pareamento pela data de pagamento é um palpite, bom
  para avisar e ruim para gravar. Só é certo num rendimento de FII em reais (mensal, pago
  no mês seguinte, sem imposto retido), lançado uma vez só e com a data com ou com uma
  única data-ex possível em `FII_PAY_DAYS`, que nenhum outro pagamento disputa.
- **Data com que falta** (`propose_dates`): um lançamento real (extrato ou à mão) sem data
  com pode ganhá-la do provedor. O valor escolhe a data: só vale se **uma única** data-ex
  da janela de pagamento (`FII_PAY_DAYS` num FII, `PAY_DAYS` no resto) dá o valor lançado
  (posição na véspera vezes o valor por ação, na mesma tolerância) e nenhum outro pagamento
  disputa essa data-ex. Na dúvida (valores iguais em meses seguidos, JCP líquido do
  IR) não propõe nada. Só a data com muda: valor e pagamento ficam.
"""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum
from uuid import UUID

from carteira.domain.income import RECURRING_INCOME, IncomeEvent, IncomeKind, net_of
from carteira.domain.income_estimates import FII_PAY_DAYS, PAY_DAYS, withheld_abroad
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
    # Os lançamentos do par (vários no mesmo pagamento contam como um).
    events: tuple[IncomeEvent, ...] = ()
    sure: bool = False  # o par não é um palpite (ver o topo do arquivo)
    # O lançado à mão com total fixo que pode virar por cota (ADR 0025).
    fix_id: UUID | None = None
    gross: Money | None = None  # antes do retido no exterior; `expected` é o líquido


@dataclass(slots=True)
class _Expected:
    dividend: ProviderDividend
    quantity: Decimal
    amount: Money  # líquido do retido no exterior
    gross: Money | None = None  # só quando há retenção
    recorded: Money | None = None
    pay_date: date | None = None
    events: list[IncomeEvent] = field(default_factory=list)
    sure: bool = False


@dataclass(frozen=True, slots=True)
class DateProposal:
    """A data-ex do provedor que explica o valor de um lançamento real sem data com."""

    ticker: str
    currency: Currency
    ex_date: date  # do provedor
    pay_date: date
    quantity: Decimal  # em carteira na véspera da data-ex
    per_share: Decimal
    expected: Money
    recorded: Money
    events: tuple[IncomeEvent, ...]
    gross: Money | None = None  # o lançado bate com o líquido dos 30% (EUA) deste bruto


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
    dates = [e.dividend.ex_date for e in expected]
    unmatched: list[tuple[date, Money]] = []
    groups = _grouped(ticker, currency, recorded)
    pays = [pay for pay, *_ in groups]
    for pay_date, ex_hint, amount, events in groups:
        target = _match(expected, dates, pay_date, ex_hint)
        if target is None:
            unmatched.append((pay_date, amount))
            continue
        target.recorded = amount if target.recorded is None else target.recorded + amount
        target.pay_date = target.pay_date or pay_date
        target.events += events
        target.sure = len(target.events) == 1 and _is_sure(
            target.events[0], target.dividend.ex_date, dates, pays
        )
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
                tuple(item.events),
                item.sure,
                gross=item.gross,
            )
        )
    return sorted(items, key=lambda i: (i.ex_date or i.pay_date or start, i.status.value))


def propose_dates(
    ticker: str,
    currency: Currency,
    provider: Sequence[ProviderDividend],
    quantity_before: Mapping[date, Decimal],
    recorded: Iterable[IncomeEvent],
) -> list[DateProposal]:
    """Data-ex para os lançamentos reais sem data com (ver o topo do arquivo)."""
    expected = _expected(provider, quantity_before, currency)
    dates = [e.dividend.ex_date for e in expected]
    groups = _grouped(ticker, currency, recorded)
    taken = {
        id(target)
        for pay, ex_hint, _, _ in groups
        if ex_hint is not None and (target := _match(expected, dates, pay, ex_hint)) is not None
    }
    claims: dict[int, list[int]] = defaultdict(list)  # candidata -> grupos que a querem
    for number, (pay, ex_hint, amount, events) in enumerate(groups):
        if ex_hint is not None:
            continue
        found = _candidates(expected, dates, pay, amount, events)
        if len(found) == 1 and id(found[0]) not in taken:
            claims[id(found[0])].append(number)
    proposals: list[DateProposal] = []
    for item in expected:
        wanted = claims.get(id(item), [])
        if len(wanted) != 1:
            continue
        pay, _, amount, events = groups[wanted[0]]
        net = item.gross is None or _near(item.amount, amount)
        proposals.append(
            DateProposal(
                ticker,
                currency,
                item.dividend.ex_date,
                pay,
                item.quantity,
                item.dividend.per_share,
                item.amount if net else item.gross or item.amount,
                amount,
                events,
                gross=item.gross if net else None,
            )
        )
    return sorted(proposals, key=lambda p: (p.pay_date, p.ex_date))


def _candidates(
    expected: Sequence[_Expected],
    dates: Sequence[date],
    pay_date: date,
    amount: Money,
    events: Sequence[IncomeEvent],
) -> list[_Expected]:
    """Datas-ex da janela de pagamento cujo valor esperado é o lançado."""
    fund = all(event.kind is IncomeKind.FII_INCOME for event in events)
    window = timedelta(days=FII_PAY_DAYS if fund else PAY_DAYS)
    first = bisect_left(dates, pay_date - window)
    end = bisect_right(dates, pay_date)
    return [item for item in expected[first:end] if _fits(item, amount)]


def _fits(item: _Expected, amount: Money) -> bool:
    return _near(item.amount, amount) or (item.gross is not None and _near(item.gross, amount))


def _near(expected: Money, amount: Money) -> bool:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        gap = abs(amount.amount - expected.amount)
        tolerance = max(expected.amount * RELATIVE_TOLERANCE, MIN_ABSOLUTE_TOLERANCE)
    return gap <= tolerance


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
            gross = (dividend.per_share * quantity).quantize(_CENT, rounding=ROUND_HALF_EVEN)
            rate = withheld_abroad(currency, dividend.ex_date)
            result.append(
                _Expected(
                    dividend,
                    quantity,
                    Money(net_of(gross, rate), currency),
                    Money(gross, currency) if rate else None,
                )
            )
    return result


def _grouped(
    ticker: str, currency: Currency, recorded: Iterable[IncomeEvent]
) -> list[tuple[date, date | None, Money, tuple[IncomeEvent, ...]]]:
    """Lançamentos recorrentes do ativo somados por (pagamento, data com)."""
    groups: defaultdict[tuple[date, date | None], list[IncomeEvent]] = defaultdict(list)
    for event in recorded:
        if (
            event.ticker == ticker
            and event.amount.currency is currency
            and event.kind in RECURRING_INCOME
        ):
            groups[(event.pay_date, event.ex_date)].append(event)
    return [
        (pay, ex, sum((e.amount for e in events), Money.zero(currency)), tuple(events))
        for (pay, ex), events in sorted(groups.items(), key=_key)
    ]


def _key(item: tuple[tuple[date, date | None], list[IncomeEvent]]) -> tuple[date, date]:
    (pay, ex), _ = item
    return (pay, ex or pay)


def _match(
    expected: Sequence[_Expected], dates: Sequence[date], pay_date: date, ex_hint: date | None
) -> _Expected | None:
    """O par de um pagamento; `dates` são as datas-ex de `expected`, em ordem."""
    if ex_hint is not None:
        index = bisect_right(dates, ex_hint)
        near = index < len(dates) and dates[index] - ex_hint <= timedelta(days=MAX_EX_GAP_DAYS)
        return expected[index] if near else None
    first = bisect_left(dates, pay_date - timedelta(days=MAX_PAY_GAP_DAYS))
    end = bisect_right(dates, pay_date)
    if first == end:
        return None
    for index in range(end - 1, first - 1, -1):
        if expected[index].recorded is None:
            return expected[index]
    return expected[end - 1]


def _is_sure(
    event: IncomeEvent, ex_date: date, dates: Sequence[date], pays: Sequence[date]
) -> bool:
    """O par de `event` com `ex_date` é o único possível (datas e pagamentos em ordem)."""
    if event.kind is not IncomeKind.FII_INCOME or event.amount.currency is not Currency.BRL:
        return False
    if event.ex_date is not None:
        return True
    window = timedelta(days=FII_PAY_DAYS)
    first = bisect_left(dates, event.pay_date - window)
    only_date = bisect_right(dates, event.pay_date) - first == 1 and dates[first] == ex_date
    only_pay = bisect_right(pays, ex_date + window) - bisect_left(pays, ex_date) == 1
    return only_date and only_pay


def _status(item: _Expected) -> CheckStatus | None:
    if item.recorded is None:
        return CheckStatus.MISSING
    return None if _fits(item, item.recorded) else CheckStatus.DIFFERENT
