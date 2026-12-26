"""Proventos de 12 meses contra os 12 anteriores, descontada a inflação."""

from datetime import date
from decimal import Decimal

from carteira.application.income import real_growth
from carteira.domain.calendar import YearMonth
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money

TODAY = date(2026, 12, 26)
# Preços parados, menos em dezembro de 2025, que subiu 10%.
IPCA = {YearMonth(2024, 1).shift(i): Decimal(0) for i in range(35)} | {
    YearMonth(2025, 12): Decimal(10)
}


def paid(day: date, amount: str, currency: Currency = Currency.BRL) -> IncomeEvent:
    return IncomeEvent(
        pay_date=day,
        ticker="MXRF11",
        kind=IncomeKind.FII_INCOME,
        amount=Money(Decimal(amount), currency),
    )


def test_a_rise_equal_to_inflation_is_no_real_growth() -> None:
    events = [
        paid(date(2024, 12, 10), "60"),
        paid(date(2025, 11, 10), "40"),
        paid(date(2025, 12, 10), "50"),
        paid(date(2026, 11, 10), "60"),
        paid(date(2026, 12, 10), "999"),  # mês em curso: fora
        paid(date(2026, 5, 10), "999", Currency.USD),
    ]

    found = real_growth(events, IPCA, TODAY)

    assert found is not None
    assert (found.first, found.last) == (YearMonth(2025, 12), YearMonth(2026, 11))
    assert (found.before, found.now, found.pct) == (100, 110, 10)
    assert (found.before_real, found.now_real, found.real_pct) == (110, 110, 0)


def test_the_window_waits_for_the_last_ipca() -> None:
    late = {month: pct for month, pct in IPCA.items() if month < YearMonth(2026, 11)}
    events = [paid(date(2024, 11, 10), "10"), paid(date(2026, 1, 10), "10")]

    found = real_growth(events, late, TODAY)

    assert found is not None
    assert found.last == YearMonth(2026, 10)


def test_without_ipca_or_two_whole_years_there_is_no_answer() -> None:
    whole = [paid(date(2024, 12, 10), "10"), paid(date(2026, 1, 10), "10")]

    assert real_growth(whole, {}, TODAY) is None
    assert real_growth(whole[1:], IPCA, TODAY) is None
    assert real_growth([paid(date(2025, 1, 10), "10")], IPCA, TODAY) is None
    assert real_growth([], IPCA, TODAY) is None
