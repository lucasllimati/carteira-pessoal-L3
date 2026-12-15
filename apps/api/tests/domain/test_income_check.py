"""Conferência dos proventos lançados com os do provedor: faltando, sobrando, valor
diferente e o pareamento pela data."""

import time
from datetime import date, timedelta
from decimal import Decimal

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_check import CheckStatus, ProviderDividend, check_ticker
from carteira.domain.money import Currency, Money

BRL = Currency.BRL
START = date(2026, 1, 1)


def brl(amount: str) -> Money:
    return Money(Decimal(amount), BRL)


def paid(
    day: date, amount: str, *, ex: date | None = None, kind: IncomeKind = IncomeKind.DIVIDEND
) -> IncomeEvent:
    return IncomeEvent(pay_date=day, ticker="ITSA4", kind=kind, amount=brl(amount), ex_date=ex)


def check(
    provider: list[tuple[date, str]],
    recorded: list[IncomeEvent],
    quantity: str = "100",
) -> list[tuple[CheckStatus, date | None, date | None]]:
    dividends = [ProviderDividend(day, Decimal(value)) for day, value in provider]
    held = {d.ex_date: Decimal(quantity) for d in dividends}
    items = check_ticker("ITSA4", BRL, dividends, held, recorded, start=START)
    return [(item.status, item.ex_date, item.pay_date) for item in items]


def test_matching_values_give_no_difference() -> None:
    assert check([(date(2026, 3, 2), "0.20")], [paid(date(2026, 3, 20), "20.00")]) == []


def test_small_rounding_is_tolerated_but_a_real_gap_is_shown() -> None:
    assert check([(date(2026, 3, 2), "0.20")], [paid(date(2026, 3, 20), "20.03")]) == []
    assert check([(date(2026, 3, 2), "0.20")], [paid(date(2026, 3, 20), "17.00")]) == [
        (CheckStatus.DIFFERENT, date(2026, 3, 2), date(2026, 3, 20))
    ]


def test_missing_and_extra_are_listed() -> None:
    result = check(
        [(date(2026, 3, 2), "0.20"), (date(2026, 6, 1), "0.20")],
        [paid(date(2026, 3, 20), "20.00"), paid(date(2026, 2, 10), "5.00")],
    )

    assert result == [
        (CheckStatus.EXTRA, None, date(2026, 2, 10)),
        (CheckStatus.MISSING, date(2026, 6, 1), None),
    ]


def test_data_com_pairs_with_the_next_ex_date() -> None:
    # Pago bem depois, com outra data-ex no meio: a data com decide o par.
    result = check(
        [(date(2026, 3, 2), "0.20"), (date(2026, 6, 1), "0.30")],
        [
            paid(date(2026, 8, 1), "20.00", ex=date(2026, 2, 27)),
            paid(date(2026, 6, 15), "30.00"),
        ],
    )

    assert result == []


def test_entries_paid_the_same_day_are_added_before_comparing() -> None:
    result = check(
        [(date(2026, 3, 2), "0.50")],
        [
            paid(date(2026, 3, 20), "30.00"),
            paid(date(2026, 3, 20), "20.00", kind=IncomeKind.JCP),
        ],
    )

    assert result == []


def test_nothing_is_expected_without_a_position() -> None:
    assert check([(date(2026, 3, 2), "0.20")], [], quantity="0") == []


def test_provider_dividend_before_the_start_only_serves_as_a_pair() -> None:
    result = check(
        [(date(2025, 12, 1), "0.20")],
        [paid(date(2026, 1, 15), "20.00")],
    )

    assert result == []
    assert check([(date(2025, 12, 1), "0.20")], []) == []


def test_other_income_and_other_tickers_are_ignored() -> None:
    other = IncomeEvent(
        pay_date=date(2026, 3, 20), ticker="ITSA4", kind=IncomeKind.OTHER, amount=brl("9")
    )
    another = IncomeEvent(
        pay_date=date(2026, 3, 20), ticker="PETR4", kind=IncomeKind.DIVIDEND, amount=brl("9")
    )

    assert check([], [other, another]) == []


def test_expected_amount_uses_the_quantity_before_the_ex_date() -> None:
    dividends = [ProviderDividend(date(2026, 3, 2), Decimal("0.333"))]
    (item,) = check_ticker(
        "ITSA4", BRL, dividends, {date(2026, 3, 2): Decimal("10")}, [], start=START
    )

    assert item.status is CheckStatus.MISSING
    assert item.expected == brl("3.33")
    assert item.quantity == Decimal("10")


FII = IncomeKind.FII_INCOME
MONTHLY = [(date(2026, 3, 2), "1.00"), (date(2026, 4, 1), "1.00")]


def sure(provider: list[tuple[date, str]], recorded: list[IncomeEvent]) -> list[date]:
    """Pagamentos com valor diferente e par certo: os que o app pode corrigir."""
    dividends = [ProviderDividend(day, Decimal(value)) for day, value in provider]
    held = {d.ex_date: Decimal("100") for d in dividends}
    items = check_ticker("ITSA4", BRL, dividends, held, recorded, start=START)
    return [i.pay_date for i in items if i.sure and i.status is CheckStatus.DIFFERENT if i.pay_date]


def test_monthly_fund_income_has_a_sure_pair() -> None:
    march, april = date(2026, 3, 13), date(2026, 4, 15)
    assert sure(MONTHLY, [paid(march, "30.00", kind=FII), paid(april, "30.00", kind=FII)]) == [
        march,
        april,
    ]
    with_hint = paid(date(2026, 6, 15), "30.00", kind=FII, ex=date(2026, 2, 27))
    assert sure(MONTHLY, [with_hint]) == [date(2026, 6, 15)]


def test_a_guessed_pair_is_never_sure() -> None:
    """Auditoria da ADR 0025: pagamentos certos de empresa, sem data com, casam trocados."""
    provider = [(date(2026, 3, 10), "1.00"), (date(2026, 6, 5), "0.40")]
    recorded = [paid(date(2026, 6, 30), "100.00"), paid(date(2026, 8, 30), "40.00")]

    assert [status for status, *_ in check(provider, recorded)] == [CheckStatus.DIFFERENT] * 2
    assert sure(provider, recorded) == []


def test_jcp_disputed_and_late_payments_are_not_sure() -> None:
    day = date(2026, 3, 13)
    assert sure(MONTHLY, [paid(day, "85.00", kind=IncomeKind.JCP, ex=date(2026, 2, 27))]) == []
    # Dois pagamentos possíveis para a mesma data-ex (o extraordinário não está no Yahoo).
    both = [paid(day, "30.00", kind=FII), paid(date(2026, 3, 25), "7.00", kind=FII)]
    assert sure(MONTHLY[:1], both) == []
    # Longe demais da data-ex, ou com duas datas-ex no prazo.
    assert sure(MONTHLY[:1], [paid(date(2026, 4, 20), "30.00", kind=FII)]) == []
    close = [(date(2026, 3, 2), "1.00"), (date(2026, 3, 9), "1.00")]
    assert sure(close, [paid(day, "30.00", kind=FII)]) == []


def test_pairing_a_long_history_is_fast() -> None:
    days = [date(2016, 1, 1) + timedelta(days=n) for n in range(0, 3650, 2)]
    held = {day: Decimal(1) for day in days}
    many = [paid(day + timedelta(days=n % 9), "1.00") for n, day in enumerate(days * 10)]
    started = time.perf_counter()

    dividends = [ProviderDividend(day, Decimal(1)) for day in days]
    check_ticker("ITSA4", BRL, dividends, held, many, start=START)

    assert time.perf_counter() - started < 5
