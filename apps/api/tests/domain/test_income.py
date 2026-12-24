"""Proventos: validação e agregações por mês, ativo e janela de 12 meses."""

from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.income import (
    IncomeEvent,
    IncomeKind,
    income_by_month,
    income_by_ticker,
    income_outlook,
    income_summary,
    yield_on_cost,
)
from carteira.domain.money import Currency, Money


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def event(
    pay: date,
    ticker: str = "ITSA4",
    amount: str = "10",
    kind: IncomeKind = IncomeKind.DIVIDEND,
    currency: Currency = Currency.BRL,
) -> IncomeEvent:
    return IncomeEvent(pay, ticker, kind, Money(Decimal(amount), currency))


def test_income_event_normalizes_ticker_and_kind() -> None:
    item = IncomeEvent(date(2026, 1, 5), " itsa4 ", "jcp", brl("1.5"))  # type: ignore[arg-type]

    assert item.ticker == "ITSA4"
    assert item.kind is IncomeKind.JCP


@pytest.mark.parametrize("amount", ["0", "-1"])
def test_income_must_be_positive(amount: str) -> None:
    with pytest.raises(InvalidTransactionError):
        event(date(2026, 1, 5), amount=amount)


def test_ex_date_cannot_come_after_payment() -> None:
    with pytest.raises(InvalidTransactionError):
        IncomeEvent(
            date(2026, 1, 5), "ITSA4", IncomeKind.DIVIDEND, brl("1"), ex_date=date(2026, 2, 1)
        )


def test_income_by_month_sums_per_currency() -> None:
    totals = income_by_month(
        [
            event(date(2026, 1, 5), amount="10"),
            event(date(2026, 1, 20), "MXRF11", "2.5", IncomeKind.FII_INCOME),
            event(date(2026, 2, 1), "VOO", "3", currency=Currency.USD),
        ]
    )

    assert totals == {
        (YearMonth(2026, 1), Currency.BRL): brl("12.5"),
        (YearMonth(2026, 2), Currency.USD): Money(Decimal(3), Currency.USD),
    }


def test_summary_uses_the_12_closed_months() -> None:
    """O mês em curso fica de fora da janela e da média (está em `this_month`): um mês
    pela metade não puxa a média para baixo nem é comparado com meses cheios."""
    events = [
        event(date(2025, 10, 31), amount="1000"),  # fora: antes dos 12 meses fechados
        event(date(2025, 11, 1), amount="100"),
        event(date(2025, 12, 1), amount="10"),
        event(date(2026, 10, 15), amount="10"),
        event(date(2026, 11, 2), amount="30"),  # mês em curso
    ]

    summary = income_summary(events, today=date(2026, 11, 16))[Currency.BRL]

    assert summary.last_12_months == brl("120")
    assert (summary.monthly_average, summary.average_months) == (brl("10"), 12)
    assert summary.total == brl("1150")
    assert summary.this_month == brl("30")
    assert summary.previous_month == brl("10")


def test_the_average_divides_by_the_closed_months_since_the_first_income() -> None:
    """Cinco meses de histórico: a média é por 5, não por 12. O mês sem provento no meio
    conta; o mês em curso, não."""
    events = [
        event(date(2026, 7, 15), amount="60"),
        event(date(2026, 9, 10), amount="40"),
        event(date(2026, 12, 5), amount="500"),  # mês em curso
    ]

    summary = income_summary(events, today=date(2026, 12, 24))[Currency.BRL]

    assert summary.average_months == 5  # de julho a novembro
    assert summary.monthly_average == brl("20")


def test_the_history_of_the_average_is_per_currency() -> None:
    events = [
        event(date(2025, 1, 10), amount="12"),
        event(date(2026, 3, 10), amount="24"),
        event(date(2026, 11, 10), "VOO", "3", currency=Currency.USD),
    ]

    summaries = income_summary(events, today=date(2026, 12, 24))

    assert (summaries[Currency.BRL].average_months, summaries[Currency.USD].average_months) == (
        12,
        1,
    )
    assert summaries[Currency.USD].monthly_average == Money(Decimal(3), Currency.USD)


def test_without_a_closed_month_there_is_no_average_yet() -> None:
    events = [event(date(2026, 12, 5)), event(date(2027, 1, 5))]

    summary = income_summary(events, today=date(2026, 12, 24))[Currency.BRL]

    assert (summary.monthly_average, summary.average_months) == (brl("0"), 0)


def test_only_what_is_still_to_come_has_no_average() -> None:
    summary = income_summary([event(date(2027, 1, 5))], today=date(2026, 12, 24))[Currency.BRL]

    assert (summary.upcoming, summary.average_months) == (brl("10"), 0)


def test_the_estimated_part_of_what_was_received_is_told_apart() -> None:
    """O anúncio com a data já passada entra no recebido, e o resumo diz quanto dele ainda é
    estimativa. O que não caiu fica só em `upcoming`."""
    recorded = [event(date(2026, 10, 5), amount="10")]
    estimated = [
        event(date(2025, 11, 5), amount="1"),  # antes dos 12 meses fechados
        event(date(2026, 11, 5), amount="4"),
        event(date(2026, 12, 5), amount="2"),
        event(date(2026, 12, 30), amount="7"),
    ]

    summary = income_summary(recorded, date(2026, 12, 24), estimated=estimated)[Currency.BRL]

    assert (summary.total, summary.estimated_total) == (brl("17"), brl("7"))
    assert (summary.last_12_months, summary.estimated_12_months) == (brl("14"), brl("4"))
    assert (summary.this_month, summary.estimated_this_month) == (brl("2"), brl("2"))
    assert summary.upcoming == brl("7")
    assert summary.average_months == 12


def test_income_by_ticker_since_a_date() -> None:
    totals = income_by_ticker(
        [
            event(date(2026, 1, 5), "ITSA4", "10"),
            event(date(2026, 2, 5), "ITSA4", "5"),
            event(date(2025, 1, 5), "MXRF11", "7"),
        ],
        since=date(2026, 1, 1),
    )

    assert totals == {("ITSA4", Currency.BRL): brl("15")}


def test_income_by_ticker_before_a_date_leaves_the_current_month_out() -> None:
    totals = income_by_ticker(
        [event(date(2026, 10, 5), "ITSA4", "10"), event(date(2026, 11, 5), "ITSA4", "5")],
        since=date(2025, 11, 1),
        before=date(2026, 11, 1),
    )

    assert totals == {("ITSA4", Currency.BRL): brl("10")}


def test_yield_on_cost() -> None:
    assert yield_on_cost(brl("12"), brl("100")) == Decimal(12)
    assert yield_on_cost(brl("12"), brl("0")) is None


pay_dates = st.dates(min_value=date(2020, 1, 1), max_value=date(2027, 12, 31))
amounts = st.decimals(min_value=Decimal("0.01"), max_value=Decimal(100_000), places=2)


@given(st.lists(st.tuples(pay_dates, amounts), max_size=40))
def test_monthly_sums_add_up_to_the_total(items: list[tuple[date, Decimal]]) -> None:
    events = [event(day, amount=str(value)) for day, value in items]

    by_month = income_by_month(events)

    total = sum((e.amount.amount for e in events), Decimal(0))
    assert sum((m.amount for m in by_month.values()), Decimal(0)) == total


def test_what_is_still_to_be_paid_is_not_received() -> None:
    events = [
        event(date(2026, 11, 2), amount="30"),
        event(date(2026, 11, 16), amount="5"),  # hoje: já recebido
        event(date(2026, 11, 25), amount="40"),  # mês atual, ainda não caiu
        event(date(2027, 1, 20), amount="7"),
    ]

    summary = income_summary(events, today=date(2026, 11, 16))[Currency.BRL]

    assert (summary.total, summary.last_12_months, summary.this_month) == (
        brl("35"),
        brl("0"),  # o mês em curso não entra na janela fechada
        brl("35"),
    )
    assert summary.upcoming == brl("47")


def test_the_outlook_repeats_the_last_year_for_what_is_still_held() -> None:
    today = date(2026, 11, 16)
    events = [
        event(date(2025, 12, 10), amount="10"),  # dezembro passado, ainda na carteira
        event(date(2025, 12, 12), "VENDIDO3", "99"),  # não está mais na carteira
        event(date(2025, 11, 5), amount="500"),  # mais de um ano atrás
        event(date(2026, 11, 3), amount="7"),  # novembro deste ano
        event(date(2027, 1, 20), "MXRF11", "40"),  # anunciado
    ]

    months = income_outlook(events, {"ITSA4", "MXRF11"}, today)[Currency.BRL]

    assert [m.month for m in months][:3] == [
        YearMonth(2026, 12),
        YearMonth(2027, 1),
        YearMonth(2027, 2),
    ]
    assert len(months) == 12
    by = {m.month: (m.recorded.amount, m.expected.amount) for m in months}
    assert by[YearMonth(2026, 12)] == (Decimal(0), Decimal(10))
    assert by[YearMonth(2027, 1)] == (Decimal(40), Decimal(40))
    assert by[YearMonth(2027, 11)] == (Decimal(0), Decimal(7))


def test_the_outlook_keeps_recorded_estimated_and_announced_apart() -> None:
    today = date(2026, 11, 16)
    recorded = [event(date(2026, 12, 10), "MXRF11", "8")]  # real com pagamento futuro
    estimated = [event(date(2026, 12, 15), amount="5")]  # estimado pela data com que passou
    announced = [event(date(2027, 1, 20), amount="12", kind=IncomeKind.JCP)]  # data com por vir

    months = income_outlook(
        recorded, {"ITSA4", "MXRF11"}, today, estimated=estimated, announced=announced
    )[Currency.BRL]

    by = {
        m.month: (m.recorded.amount, m.estimated.amount, m.announced.amount, m.expected.amount)
        for m in months
    }
    assert by[YearMonth(2026, 12)] == (Decimal(8), Decimal(5), Decimal(0), Decimal(13))
    assert by[YearMonth(2027, 1)] == (Decimal(0), Decimal(0), Decimal(12), Decimal(12))


def test_a_past_estimate_counts_for_the_repeat_and_an_announcement_beats_it() -> None:
    today = date(2026, 11, 16)
    estimated = [event(date(2026, 1, 20), amount="10")]  # janeiro passado, estimado
    announced = [event(date(2027, 1, 20), amount="4")]

    months = income_outlook([], {"ITSA4"}, today, estimated=estimated, announced=announced)[
        Currency.BRL
    ]

    january = next(m for m in months if m.month == YearMonth(2027, 1))
    assert (january.announced.amount, january.expected.amount) == (Decimal(4), Decimal(10))


def test_only_announcements_bring_the_outlook() -> None:
    announced = [event(date(2026, 12, 21), amount="50")]

    months = income_outlook([], set(), date(2026, 11, 20), announced=announced)[Currency.BRL]

    assert sum(m.announced.amount for m in months) == Decimal(50)
    assert sum(m.expected.amount for m in months) == Decimal(50)


@given(st.decimals(min_value="0.01", max_value=1000, places=2))
def test_what_is_expected_is_never_below_what_was_announced(amount: Decimal) -> None:
    events = [event(date(2026, 12, 10), amount=str(amount))]

    months = income_outlook(events, {"ITSA4"}, date(2026, 11, 16))[Currency.BRL]

    assert all(m.expected.amount >= m.recorded.amount for m in months)


@given(
    st.decimals(min_value="0.01", max_value=1000, places=2),
    st.decimals(min_value="0.01", max_value=1000, places=2),
    st.decimals(min_value="0.01", max_value=1000, places=2),
)
def test_what_is_expected_covers_every_part(real: Decimal, guess: Decimal, news: Decimal) -> None:
    pay = date(2026, 12, 10)
    months = income_outlook(
        [event(pay, amount=str(real))],
        {"ITSA4"},
        date(2026, 11, 16),
        estimated=[event(pay, amount=str(guess))],
        announced=[event(pay, amount=str(news))],
    )[Currency.BRL]

    december = months[0]
    parts = december.recorded.amount + december.estimated.amount + december.announced.amount
    assert december.expected.amount == parts
