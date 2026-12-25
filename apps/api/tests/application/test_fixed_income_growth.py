"""Curva desde a aplicação (ADR 0020): taxas de cada época e o real ao lado do projetado."""

import time
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from carteira.application.fixed_income import (
    IPCA_START,
    MAX_CURVE_POINTS,
    NO_PREMISES,
    TreasuryQuote,
    growth,
    premises,
)
from carteira.application.holdings import EntryView, HoldingView
from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.fixed_income import (
    Assumptions,
    Indexer,
    IndexKind,
    TreasuryBond,
    TreasuryPrice,
    business_days,
    ipca_by_day,
    project,
    project_days,
)
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind, summarize_holding
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass

TODAY = date(2026, 11, 16)
START = date(2020, 3, 2)
MATURITY = date(2029, 1, 2)
CENT = Decimal("0.01")
PREFIXED = Indexer(IndexKind.PREFIXED, Decimal(10))
DEPOSIT, BALANCE = HoldingEntryKind.DEPOSIT, HoldingEntryKind.BALANCE
WITHDRAWAL = HoldingEntryKind.WITHDRAWAL


def brl(value: str) -> Money:
    return Money(Decimal(value), Currency.BRL)


def view(
    *moves: tuple[date, HoldingEntryKind, str],
    indexer: Indexer | None = PREFIXED,
    maturity: date | None = MATURITY,
) -> HoldingView:
    entries = [HoldingEntry(day, kind, brl(value)) for day, kind, value in moves]
    return HoldingView(
        id=uuid.uuid4(),
        name="Exemplo",
        asset_class=AssetClass.TESOURO,
        currency=Currency.BRL,
        institution=None,
        is_emergency_reserve=False,
        imported=False,
        summary=summarize_holding(entries, Currency.BRL),
        entries=tuple(
            EntryView(uuid.uuid4(), entry, False, datetime(2025, 1, 1, tzinfo=UTC))
            for entry in entries
        ),
        maturity_date=maturity,
        indexer=indexer,
    )


def compound(value: str, annual: str, start: date, end: date) -> Decimal:
    factor = (1 + Decimal(annual) / 100) ** (Decimal(business_days(start, end)) / 252)
    return (Decimal(value) * factor).quantize(CENT)


def test_the_curve_goes_from_the_purchase_to_the_maturity_and_passes_today() -> None:
    found = growth(view((START, DEPOSIT, "1000")), NO_PREMISES, TODAY)

    assert found is not None
    values = {day: money.amount for day, money in found.points}
    assert (found.points[0][0], found.points[-1][0]) == (START, MATURITY)
    assert values[START] == 1000
    assert values[TODAY] == compound("1000", "10", START, TODAY)
    assert values[MATURITY] == compound("1000", "10", START, MATURITY)


def test_a_balance_in_the_middle_does_not_restart_the_curve() -> None:
    day = date(2023, 3, 1)
    found = growth(view((START, DEPOSIT, "1000"), (day, BALANCE, "1200")), NO_PREMISES, TODAY)

    assert found is not None
    [real] = found.reals
    projected = compound("1000", "10", START, day)
    assert (real.day, real.value.amount) == (day, 1200)
    assert real.projected == Money(projected, Currency.BRL)
    assert real.gap == Money(1200 - projected, Currency.BRL)
    assert real.gap_pct == (1200 - projected) / projected * 100


def test_later_deposits_and_withdrawals_count_from_their_own_day() -> None:
    more, out = date(2021, 3, 1), date(2022, 3, 2)
    found = growth(
        view((START, DEPOSIT, "1000"), (more, DEPOSIT, "500"), (out, WITHDRAWAL, "300")),
        NO_PREMISES,
        TODAY,
    )

    assert found is not None
    values = {day: money.amount for day, money in found.points}
    expected = (
        compound("1000", "10", START, TODAY)
        + compound("500", "10", more, TODAY)
        - compound("300", "10", out, TODAY)
    )
    assert abs(values[TODAY] - expected) <= CENT
    assert values[date(2021, 2, 1)] == compound("1000", "10", START, date(2021, 2, 1))


def test_each_day_matches_the_direct_calculation() -> None:
    """A conta anda de uma data para a outra; tem que dar o mesmo que recomeçar do zero."""
    indexer = Indexer(IndexKind.CDI, Decimal(110))
    assumptions = Assumptions(cdi_annual_pct=Decimal(12), ipca_annual_pct=None)
    every = (START + timedelta(days=i) for i in range((TODAY - START).days))
    # Só dia útil tem CDI publicado; o dia 9 falta de propósito e usa a premissa.
    published = {
        day: Decimal("0.04")
        for day in every
        if business_days(day, day + timedelta(days=1)) and day.day != 9
    }
    flows = [(START + timedelta(days=40 * i), Decimal(100 + i)) for i in range(40)]
    days = [START + timedelta(days=97 * i) for i in range(30)]

    found = project_days(flows, days, indexer, assumptions, TODAY, published)

    for day in days:
        until = [flow for flow in flows if flow[0] <= day]
        direct = project(until, day, indexer, assumptions, TODAY, published)
        assert direct is not None
        assert abs(found[day] - direct.amount) <= CENT


def test_thousands_of_entries_stay_fast() -> None:
    moves = [
        (START + timedelta(days=i % 2000), DEPOSIT if i % 2 else BALANCE, "1000")
        for i in range(5000)
    ]
    holding = view(*moves)
    before = time.perf_counter()

    assert growth(holding, NO_PREMISES, TODAY) is not None
    assert time.perf_counter() - before < 2


def test_an_opening_balance_is_the_start_and_not_a_comparison() -> None:
    found = growth(view((START, BALANCE, "1000")), NO_PREMISES, TODAY)

    assert found is not None
    assert found.points[0][0] == START
    assert found.reals == []


def test_past_months_use_the_published_ipca_of_each_month() -> None:
    """O IPCA de 2020 não é o de hoje: 1% ao mês no passado, 0,4% nos 12 últimos meses."""
    asked: list[date] = []

    class Ipca:
        def monthly_ipca(self, start: date, end: date) -> dict[YearMonth, Decimal]:
            asked.append(start)
            months = month_range(YearMonth.from_date(start), YearMonth.from_date(end).previous())
            recent = YearMonth.from_date(TODAY).shift(-12)
            return {m: Decimal("0.4") if m >= recent else Decimal(1) for m in months}

    first = date(2020, 1, 1)
    holding = view((first, DEPOSIT, "1000"), indexer=Indexer(IndexKind.IPCA, Decimal(0)))
    found = premises(
        [holding], lambda _a, _b: {}, Ipca(), TODAY, lambda _a, _b: {}, since_start=True
    )
    curve = growth(holding, found, TODAY)

    assert curve is not None
    values = {day: money.amount for day, money in curve.points}
    assert values[date(2021, 1, 1)] == (1000 * Decimal("1.01") ** 12).quantize(CENT)
    assert asked == [IPCA_START]  # a data da pessoa não sai


def test_the_day_of_the_purchase_is_not_sent_to_the_central_bank() -> None:
    asked: list[date] = []

    def rates(start: date, _end: date) -> dict[date, Decimal]:
        asked.append(start)
        return {}

    cdi = view((date(2023, 5, 17), DEPOSIT, "1000"), indexer=Indexer(IndexKind.CDI, Decimal(100)))
    premises([cdi], rates, None, TODAY, rates, since_start=True)

    assert asked == [date(2020, 1, 1)]


def test_a_month_of_ipca_adds_up_to_the_month() -> None:
    days = ipca_by_day({YearMonth(2026, 2): Decimal("0.7"), YearMonth(2026, 3): Decimal("-0.1")})
    factor = Decimal(1)
    for day, rate in days.items():
        if day.month == 2:
            factor *= 1 + rate / 100

    assert abs(factor - Decimal("1.007")) < Decimal("1e-15")
    assert len(days) == business_days(date(2026, 2, 1), date(2026, 4, 1))


def test_the_treasury_price_enters_as_the_last_real_value() -> None:
    price = TreasuryPrice(
        TreasuryBond.PREFIXED, MATURITY, date(2026, 11, 13), Decimal("800"), Decimal(14)
    )
    found = growth(
        view((START, DEPOSIT, "1000"), (date(2024, 1, 2), BALANCE, "1300")),
        NO_PREMISES,
        TODAY,
        TreasuryQuote(brl("1600"), price),
    )

    assert found is not None
    assert [(r.day.year, r.from_treasury) for r in found.reals] == [(2024, False), (2026, True)]


def quoted(*history: tuple[date, str]) -> TreasuryQuote:
    price = TreasuryPrice(
        TreasuryBond.PREFIXED, MATURITY, date(2026, 11, 13), Decimal("800"), Decimal(14)
    )
    return TreasuryQuote(brl("1600"), price, tuple((day, brl(value)) for day, value in history))


def test_the_treasury_history_starts_at_the_last_purchase() -> None:
    """Antes dela a quantidade era outra: multiplicar pela de hoje inventaria um valor."""
    more = date(2026, 9, 10)
    holding = view((START, DEPOSIT, "1000"), (more, DEPOSIT, "500"))
    before, first, last = date(2026, 8, 31), date(2026, 9, 30), date(2026, 10, 30)

    found = growth(
        holding,
        NO_PREMISES,
        TODAY,
        quoted((before, "1400"), (first, "1500"), (last, "1550"), (date(2026, 12, 1), "9")),
    )

    assert found is not None
    assert [(r.day, r.value.amount) for r in found.market] == [(first, 1500), (last, 1550)]
    values = dict(found.points)
    assert all(r.projected is not None and r.from_treasury for r in found.market)
    assert first not in values  # a curva segue nos dias dela


def test_one_month_of_history_is_not_a_line() -> None:
    found = growth(
        view((START, DEPOSIT, "1000")), NO_PREMISES, TODAY, quoted((date(2026, 10, 30), "1550"))
    )

    assert found is not None
    assert found.market == []


def test_after_the_maturity_the_curve_stops_and_there_is_no_comparison() -> None:
    end = date(2025, 1, 2)
    found = growth(
        view((START, DEPOSIT, "1000"), (date(2026, 1, 5), BALANCE, "1500"), maturity=end),
        NO_PREMISES,
        TODAY,
    )

    assert found is not None
    assert found.points[-1][0] == end
    assert (found.reals[0].projected, found.reals[0].gap, found.reals[0].gap_pct) == (None,) * 3


def test_without_maturity_it_looks_twelve_months_ahead() -> None:
    found = growth(view((START, DEPOSIT, "1000"), maturity=None), NO_PREMISES, TODAY)

    assert found is not None
    assert found.points[-1][0] == date(2027, 11, 1)


def test_a_long_term_keeps_the_answer_small() -> None:
    found = growth(
        view((date(2001, 1, 2), DEPOSIT, "1000"), maturity=date(2084, 12, 15)), NO_PREMISES, TODAY
    )

    assert found is not None
    assert len(found.points) <= 2 * MAX_CURVE_POINTS + 3


@pytest.mark.parametrize(
    "holding",
    [
        view((START, DEPOSIT, "1000"), indexer=None),
        view((START, DEPOSIT, "1000"), (TODAY, WITHDRAWAL, "1000")),
        view(),
        view((START, DEPOSIT, "1000"), indexer=Indexer(IndexKind.CDI, Decimal(100))),
    ],
    ids=["sem taxa", "zerado", "sem movimento", "sem premissa"],
)
def test_nothing_to_draw(holding: HoldingView) -> None:
    assert growth(holding, NO_PREMISES, TODAY) is None
