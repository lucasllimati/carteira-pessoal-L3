from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.domain.benchmark import Comparison, compare_periods, compound_pct
from carteira.domain.holdings import ValuationPeriod
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def business_days(start: date, end: date, rate: str) -> dict[date, Decimal]:
    days: dict[date, Decimal] = {}
    day = start
    while day <= end:
        if day.weekday() < 5:
            days[day] = Decimal(rate)
        day += timedelta(days=1)
    return days


def chained(rate: str, days: int) -> Decimal:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return ((1 + Decimal(rate) / 100) ** days - 1) * 100


def test_cdi_counts_the_business_days_from_the_start_up_to_the_day_before_the_end() -> None:
    rates = business_days(date(2026, 1, 1), date(2026, 1, 31), "0.05")

    # Saldo do fim do dia 05/01 (segunda) ao fim do dia 09/01 (sexta): rende 05 a 08.
    assert compound_pct(rates, date(2026, 1, 5), date(2026, 1, 9)) == chained("0.05", 4)


def test_cdi_needs_the_whole_period_covered() -> None:
    rates = business_days(date(2026, 1, 1), date(2026, 1, 15), "0.05")

    assert compound_pct(rates, date(2026, 1, 5), date(2026, 1, 31)) is None
    assert compound_pct(rates, date(2025, 12, 1), date(2026, 1, 9)) is None
    assert compound_pct({}, date(2026, 1, 5), date(2026, 1, 9)) is None


def test_periods_are_chained_and_compared_with_the_same_days() -> None:
    rates = business_days(date(2026, 1, 1), date(2026, 3, 31), "0.05")
    periods = [
        ValuationPeriod(date(2026, 1, 5), date(2026, 1, 9), brl("2"), brl("1000")),
        ValuationPeriod(date(2026, 1, 9), date(2026, 1, 16), brl("3"), brl("1000")),
    ]

    comparison = compare_periods(periods, rates)

    assert comparison is not None
    assert (comparison.start, comparison.end) == (date(2026, 1, 5), date(2026, 1, 16))
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        assert comparison.yield_pct == (Decimal("1.002") * Decimal("1.003") - 1) * 100
    assert comparison.benchmark_pct == chained("0.05", 9)


def test_comparison_since_a_date_keeps_only_the_later_periods() -> None:
    rates = business_days(date(2026, 1, 1), date(2026, 3, 31), "0.05")
    periods = [
        ValuationPeriod(date(2026, 1, 5), date(2026, 1, 30), brl("9"), brl("1000")),
        ValuationPeriod(date(2026, 1, 30), date(2026, 2, 27), brl("8"), brl("1000")),
    ]

    comparison = compare_periods(periods, rates, since=date(2026, 2, 1))

    assert comparison is not None
    assert comparison.start == date(2026, 1, 30)
    assert compare_periods(periods, rates, since=date(2026, 3, 1)) is None


def test_percentage_of_the_benchmark() -> None:
    day = date(2026, 1, 5)

    assert Comparison(day, day, Decimal(1), Decimal("1.25")).pct_of_benchmark == Decimal(80)
    assert Comparison(day, day, Decimal(1), Decimal(0)).pct_of_benchmark is None


def test_periods_without_percentage_or_cdi_are_left_out() -> None:
    rates = business_days(date(2026, 1, 1), date(2026, 1, 31), "0.05")
    periods = [
        ValuationPeriod(date(2026, 1, 5), date(2026, 1, 9), brl("1"), brl("0")),
        ValuationPeriod(date(2026, 1, 9), date(2026, 2, 20), brl("1"), brl("1000")),
    ]

    assert compare_periods(periods, rates) is None


def test_a_hole_inside_the_period_gives_no_comparison() -> None:
    rates = business_days(date(2026, 1, 1), date(2026, 1, 30), "0.05")
    rates |= business_days(date(2026, 3, 2), date(2026, 3, 31), "0.05")

    assert compound_pct(rates, date(2026, 1, 5), date(2026, 3, 20)) is None
    assert compound_pct(rates, date(2026, 2, 10), date(2026, 3, 20)) is None
    assert compound_pct(rates, date(2026, 1, 5), date(2026, 1, 9)) == chained("0.05", 4)
    assert compound_pct(rates, date(2026, 3, 9), date(2026, 3, 13)) == chained("0.05", 4)


def test_carnival_is_not_a_hole() -> None:
    rates = business_days(date(2026, 2, 2), date(2026, 2, 27), "0.05")
    del rates[date(2026, 2, 16)], rates[date(2026, 2, 17)]

    assert compound_pct(rates, date(2026, 2, 9), date(2026, 2, 23)) == chained("0.05", 8)
