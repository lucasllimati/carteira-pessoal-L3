"""Projeção dos proventos, uma regra só para todas as telas (ADR 0057).

Para cada ativo e mês, a partir do que ele já pagou **por cota** (líquido, em cotas de hoje):

- **Normal**: o que pagou no mesmo mês do último ano. Quem paga todo mês e ainda não tem um ano
  de histórico (ou pulou aquele mês) repete a mediana dos últimos 12 meses.
- **Pessimista**: o menor valor que pagou num mês nos últimos 3 anos, nos meses em que costuma
  pagar. Nunca acima da normal.
- **Eventual**: pagamento fora do padrão, que não entra na normal nem na pessimista. É o mês em
  que o ativo só pagou no último ano, tendo tido a chance antes (vale o mês vizinho: a data anda
  alguns dias), ou o pedaço acima do dobro do costume.

**O certo substitui a projeção.** Quando já há valor lançado, estimado (a data com passou) ou
anunciado, ele toma o lugar dela, para mais ou para menos. A exceção é o valor que não chega à
metade do projetado: costuma ser só uma parte (um JCP pequeno antes do dividendo), então a
projeção fica até o resto aparecer. No mês em curso, o que já caiu conta como certo e só
aparece o que falta. Nos meses fechados só existe o que caiu; ao lado dele vai a projeção que
se teria feito na véspera do mês, só com o que se sabia, para conferir se ela acerta.

É uma referência, não uma promessa: não prevê compras, vendas nem mudança de distribuição.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
from enum import StrEnum
from statistics import median

from carteira.domain.calendar import YearMonth
from carteira.domain.income import RECURRING_INCOME, IncomeEvent, per_share_amount
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency

YEAR = 12
MEMORY = 36  # meses que a projeção olha para trás
_ZERO = Decimal(0)
# Paga "todo mês" quem pagou em pelo menos 3 de cada 4 meses do último ano (e em 3 ou mais).
_MONTHLY_PAID, _MONTHLY_OF, _MONTHLY_MIN = 3, 4, 3
_OUT_OF_PATTERN = 2  # vezes o costume
_ENOUGH = 4  # meses pagos para dizer o que é costume

type Asset = tuple[Currency, str]
type History = Mapping[YearMonth, Decimal]


class Basis(StrEnum):
    """De onde saiu a projeção de um ativo num mês."""

    LAST_YEAR = "last_year"  # o mesmo mês do último ano
    ONCE = "once"  # idem, mas sem ano anterior para confirmar o costume
    RECENT = "recent"  # paga todo mês: a mediana recente
    EVENTUAL = "eventual"  # só fora do padrão


@dataclass(frozen=True, slots=True)
class Guess:
    """Por cota, em cotas de hoje."""

    normal: Decimal
    low: Decimal
    eventual: Decimal
    basis: Basis
    low_month: YearMonth | None  # quando pagou o menor valor


@dataclass(frozen=True, slots=True)
class AssetMonth:
    ticker: str
    quantity: Decimal  # cotas de hoje (no conferido, as do começo do mês)
    recorded: Decimal
    estimated: Decimal
    announced: Decimal
    normal: Decimal  # o que se espera: o certo ou, sem ele, a projeção normal
    low: Decimal
    eventual: Decimal
    guessed: Decimal  # a projeção normal pura, para comparar com o certo
    guessed_low: Decimal
    guess: Guess | None


@dataclass(frozen=True, slots=True)
class ProjectedMonth:
    month: YearMonth
    assets: tuple[AssetMonth, ...]

    def total(self, part: str) -> Decimal:
        return sum((getattr(asset, part) for asset in self.assets), _ZERO)


@dataclass(frozen=True, slots=True)
class CheckedAsset:
    ticker: str
    normal: Decimal
    low: Decimal
    received: Decimal


@dataclass(frozen=True, slots=True)
class CheckedMonth:
    month: YearMonth
    assets: tuple[CheckedAsset, ...]


@dataclass(frozen=True, slots=True)
class Upcoming:
    """O que já se sabe que vem, cada parte separada."""

    recorded: Sequence[IncomeEvent] = ()  # lançado (extrato ou à mão)
    estimated: Sequence[IncomeEvent] = ()  # a data com passou
    announced: Sequence[IncomeEvent] = ()  # a data com está por vir


@dataclass(frozen=True, slots=True)
class Projection:
    this_month: ProjectedMonth
    months: list[ProjectedMonth]  # os próximos 12
    checked: list[CheckedMonth] = field(default_factory=list)  # os fechados, do mais antigo


def guess(history: History, month: YearMonth, known_until: YearMonth) -> Guess | None:
    """A projeção de um ativo para `month`, só com o que se sabia até o fim de `known_until`;
    `None` quando nada indica que ele pague."""
    paid = {m: v for m, v in history.items() if m <= known_until and v > 0}
    if not paid:
        return None
    recent = {m: v for m, v in paid.items() if m > known_until.shift(-MEMORY)}
    if not recent:
        return None
    first = min(paid)
    last_year = [m for m in recent if m > known_until.shift(-YEAR)]
    monthly = _pays_every_month(last_year, first, known_until)
    reference = month.shift(-YEAR)
    value = paid.get(reference)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        low_month = min(recent, key=lambda m: (recent[m], m))
        if value is None:
            if not monthly:
                return None
            usual = median(recent[m] for m in last_year)
            return Guess(usual, min(usual, recent[low_month]), _ZERO, Basis.RECENT, low_month)
        earlier = [m for n in (1, 2) if (m := reference.shift(-YEAR * n)) >= first]
        if not monthly and earlier and not any(_near(paid, m) for m in earlier):
            return Guess(_ZERO, _ZERO, value, Basis.EVENTUAL, None)
        normal = value
        if len(recent) >= _ENOUGH:
            usual = max([median(recent.values()), *(paid.get(m, _ZERO) for m in earlier)])
            if value > usual * _OUT_OF_PATTERN:
                normal = usual
        basis = Basis.LAST_YEAR if monthly or earlier else Basis.ONCE
        return Guess(normal, min(normal, recent[low_month]), value - normal, basis, low_month)


def _pays_every_month(last_year: Sequence[YearMonth], first: YearMonth, end: YearMonth) -> bool:
    start = max(first, end.shift(1 - YEAR))
    span = (end.year - start.year) * YEAR + end.month - start.month + 1
    return len(last_year) >= _MONTHLY_MIN and len(last_year) * _MONTHLY_OF >= span * _MONTHLY_PAID


def _near(paid: History, month: YearMonth) -> bool:
    return any(month.shift(step) in paid for step in (-1, 0, 1))


def histories(
    events: Sequence[IncomeEvent],
    units: Sequence[Decimal | None],
    now: Mapping[str, Decimal],
    today: date,
) -> dict[Asset, dict[YearMonth, Decimal]]:
    """Quanto cada ativo pagou por cota em cada mês, só o que se repete e já caiu. Sem as cotas
    da época (`units`), vale o recebido pelas de hoje."""
    found: dict[Asset, dict[YearMonth, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for event, unit in zip(events, units, strict=True):
            if event.pay_date > today or event.kind not in RECURRING_INCOME:
                continue
            held = now.get(event.ticker, _ZERO)
            if unit is None and held <= 0:
                continue
            value = event.amount.amount / held if unit is None else unit
            asset = (event.amount.currency, event.ticker)
            found[asset][YearMonth.from_date(event.pay_date)] += value
    return {asset: dict(months) for asset, months in found.items()}


def _sums(
    events: Iterable[IncomeEvent], *, after: date | None = None, until: date | None = None
) -> dict[tuple[Asset, YearMonth], Decimal]:
    found: dict[tuple[Asset, YearMonth], Decimal] = defaultdict(Decimal)
    for event in events:
        if (after is None or event.pay_date > after) and (until is None or event.pay_date <= until):
            asset = (event.amount.currency, event.ticker)
            found[asset, YearMonth.from_date(event.pay_date)] += event.amount.amount
    return found


def project_income(
    history: Mapping[Asset, History],
    upcoming: Upcoming,
    now: Mapping[str, Decimal],
    today: date,
    *,
    received: Iterable[IncomeEvent] = (),
    held_at: Mapping[tuple[str, date], Decimal] | None = None,
) -> dict[Currency, Projection]:
    """A projeção do mês em curso e dos próximos 12, por moeda e ativo. `now`: cotas de hoje.
    `received`: o que já caiu. `held_at`: as cotas nas datas de `check_days`, para conferir os
    meses fechados."""
    current = YearMonth.from_date(today)
    parts = [
        _sums(events, after=today)
        for events in (upcoming.recorded, upcoming.estimated, upcoming.announced)
    ]
    fell = _sums(received, until=today)
    assets = {*history, *(key[0] for part in [*parts, fell] for key in part)}

    def one(asset: Asset, month: YearMonth) -> AssetMonth | None:
        recorded, estimated, announced = (part.get((asset, month), _ZERO) for part in parts)
        quantity = now.get(asset[1], _ZERO)
        known = current.previous() if month == current else current
        found = guess(history.get(asset, {}), month, known) if quantity > 0 else None
        certain = recorded + estimated + announced
        got = fell.get((asset, month), _ZERO)  # só no mês em curso
        normal = guessed = low = guessed_low = eventual = _ZERO
        if found is not None:
            guessed = per_share_amount(found.normal, quantity)
            guessed_low = per_share_amount(found.low, quantity)
            whole = per_share_amount(found.normal + found.eventual, quantity)
            eventual = max(_ZERO, whole - max(guessed, got + certain))
        if (got + certain) * 2 >= guessed:
            normal = low = certain
        else:
            normal = max(certain, guessed - got)
            low = min(normal, max(certain, guessed_low - got))
        if normal == 0 and eventual == 0:
            return None
        return AssetMonth(
            asset[1],
            quantity,
            recorded,
            estimated,
            announced,
            normal,
            low,
            eventual,
            guessed,
            guessed_low,
            found,
        )

    result: dict[Currency, Projection] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for currency in sorted({asset[0] for asset in assets}, key=lambda c: c.value):
            mine = sorted(asset for asset in assets if asset[0] is currency)

            def month_of(month: YearMonth, mine: list[Asset] = mine) -> ProjectedMonth:
                rows = [row for asset in mine if (row := one(asset, month)) is not None]
                rows.sort(key=lambda row: (-row.normal, -row.eventual, row.ticker))
                return ProjectedMonth(month, tuple(rows))

            result[currency] = Projection(
                month_of(current),
                [month_of(current.shift(n)) for n in range(1, YEAR + 1)],
                [] if held_at is None else _checked(mine, history, fell, held_at, current),
            )
    return result


def check_days(history: Mapping[Asset, History], today: date) -> list[tuple[str, date]]:
    """As datas em que é preciso saber as cotas para conferir: a véspera de cada mês fechado."""
    current = YearMonth.from_date(today)
    ends = [current.shift(-n - 1).last_day() for n in range(1, YEAR + 1)]
    return [(ticker, day) for ticker in {asset[1] for asset in history} for day in ends]


def _checked(
    assets: Sequence[Asset],
    history: Mapping[Asset, History],
    fell: Mapping[tuple[Asset, YearMonth], Decimal],
    held_at: Mapping[tuple[str, date], Decimal],
    current: YearMonth,
) -> list[CheckedMonth]:
    result = []
    for month in (current.shift(-n) for n in range(YEAR, 0, -1)):
        before = month.previous()
        rows = []
        for asset in assets:
            quantity = held_at.get((asset[1], before.last_day()), _ZERO)
            found = guess(history.get(asset, {}), month, before) if quantity > 0 else None
            normal = _ZERO if found is None else per_share_amount(found.normal, quantity)
            low = _ZERO if found is None else per_share_amount(found.low, quantity)
            received = fell.get((asset, month), _ZERO)
            if normal or received:
                rows.append(CheckedAsset(asset[1], normal, low, received))
        rows.sort(key=lambda row: (-max(row.normal, row.received), row.ticker))
        result.append(CheckedMonth(month, tuple(rows)))
    # Antes da primeira projeção não há o que conferir.
    start = next((i for i, m in enumerate(result) if any(a.normal for a in m.assets)), len(result))
    return result[start:]
