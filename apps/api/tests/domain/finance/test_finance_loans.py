"""Dívidas e financiamentos: tabelas SAC e Price, saldo informado e amortização."""

from decimal import Decimal

import pytest

from carteira.domain.finance.loans import (
    Loan,
    Method,
    RatePeriod,
    loan_schedule,
    monthly_rate,
    prepay,
    schedule,
    state_after,
    yearly_pct,
)

ONE = Decimal("0.01")
D = Decimal


def test_price_keeps_the_same_payment_and_ends_at_zero() -> None:
    rows = schedule(Method.PRICE, D(10000), ONE, 12)

    # 10.000 * 0,01 / (1 - 1,01^-12) = 888,4879 (conta à mão)
    assert [r.payment for r in rows[:11]] == [D("888.49")] * 11
    assert (rows[0].interest, rows[0].principal) == (D("100.00"), D("788.49"))
    assert abs(rows[-1].payment - D("888.49")) < D("0.10")
    assert rows[-1].balance == 0
    assert sum(r.principal for r in rows) == 10000


def test_sac_pays_the_same_principal_and_the_payment_falls() -> None:
    rows = schedule(Method.SAC, D(12000), ONE, 12)

    assert [r.principal for r in rows] == [1000] * 12
    assert [rows[0].payment, rows[1].payment, rows[-1].payment] == [1120, 1110, 1010]
    assert sum(r.interest for r in rows) == 780


@pytest.mark.parametrize("method", list(Method))
@pytest.mark.parametrize(("amount", "months"), [("1000.01", 7), ("0.05", 3), ("350000", 420)])
def test_every_schedule_pays_the_whole_debt(method: Method, amount: str, months: int) -> None:
    rows = schedule(method, D(amount), D("0.0079"), months)

    assert sum(r.principal for r in rows) == D(amount)
    assert rows[-1].balance == 0
    assert all(r.payment == r.interest + r.principal and r.principal >= 0 for r in rows)
    assert len(rows) <= months


def test_without_interest_it_is_a_plain_division() -> None:
    assert [r.payment for r in schedule(Method.PRICE, D(100), D(0), 3)] == [
        D("33.33"),
        D("33.33"),
        D("33.34"),
    ]


def test_the_yearly_rate_is_the_effective_one() -> None:
    rate = monthly_rate(D("12.682503"), RatePeriod.YEAR)

    assert round(rate, 6) == ONE
    assert round(yearly_pct(rate), 6) == D("12.682503")
    assert monthly_rate(D(1), RatePeriod.MONTH) == ONE


def test_the_balance_from_the_bank_recalculates_what_is_left() -> None:
    loan = Loan(Method.SAC, D(12000), ONE, 12, balance=D(9500), paid=2)

    rows = loan_schedule(loan)
    state = state_after(loan, rows, 2)

    assert len(rows) == 12
    assert (state.balance, state.interest_paid) == (9500, 230)
    assert state.next is not None
    assert (state.next.number, state.next.principal, state.next.interest) == (3, 950, 95)
    assert rows[-1].balance == 0


def test_the_state_before_the_first_and_after_the_last() -> None:
    loan = Loan(Method.SAC, D(1200), ONE, 12)
    rows = loan_schedule(loan)

    start, end = state_after(loan, rows, 0), state_after(loan, rows, 12)

    assert (start.balance, start.interest_paid, start.interest_left) == (1200, 0, 78)
    assert (end.balance, end.interest_left, end.next) == (0, 0, None)


def test_paying_extra_ends_sooner_or_makes_the_payment_smaller() -> None:
    left = schedule(Method.SAC, D(12000), ONE, 12)

    found = prepay(Method.SAC, ONE, left, D(3000))

    # Mesma parte que abate (1.000): 9 meses, juros de 1% sobre 9.000 a 1.000 = 450.
    assert (found.shorter.months, found.shorter.interest) == (9, 450)
    assert found.shorter.interest_saved == 330
    # Mesmo prazo: 750 por mês mais juros; 1% sobre 9.000 a 750 = 585.
    assert (found.lighter.months, found.lighter.payment) == (12, 840)
    assert found.lighter.interest_saved == 195


def test_ending_sooner_always_saves_at_least_as_much() -> None:
    left = schedule(Method.PRICE, D(50000), D("0.015"), 60)

    found = prepay(Method.PRICE, D("0.015"), left, D(10000))

    assert found.shorter.payment == left[0].payment
    assert found.shorter.months < 60
    assert found.shorter.interest_saved > found.lighter.interest_saved > 0


def test_paying_everything_ends_the_debt() -> None:
    left = schedule(Method.PRICE, D(1000), ONE, 10)

    found = prepay(Method.PRICE, ONE, left, D(1000))

    assert (found.shorter.months, found.shorter.payment) == (0, 0)
    assert found.shorter.interest_saved == sum(r.interest for r in left)


@pytest.mark.parametrize("extra", ["0", "-1", "1000.01"])
def test_an_impossible_extra_is_refused(extra: str) -> None:
    left = schedule(Method.PRICE, D(1000), ONE, 10)

    with pytest.raises(ValueError, match="extra"):
        prepay(Method.PRICE, ONE, left, D(extra))


def test_invalid_contracts_are_refused() -> None:
    with pytest.raises(ValueError, match="loan"):
        Loan(Method.SAC, D(0), ONE, 12)
    with pytest.raises(ValueError, match="loan"):
        Loan(Method.SAC, D(1), ONE, 481)
    with pytest.raises(ValueError, match="balance"):
        Loan(Method.SAC, D(1), ONE, 12, balance=D(1), paid=12)
    with pytest.raises(ValueError, match="rate"):
        monthly_rate(D(-1), RatePeriod.MONTH)
