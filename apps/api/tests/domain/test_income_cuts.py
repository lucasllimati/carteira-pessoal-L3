"""Rendimento de fundo que caiu contra o valor de costume."""

from datetime import date
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_cuts import IncomeCut, income_cuts
from carteira.domain.money import Currency, Money

TODAY = date(2026, 12, 26)
HELD = {"ZZZZ11": Decimal(100)}


def paid(
    month: int, amount: str, *, kind: IncomeKind = IncomeKind.FII_INCOME, quantity: int = 100
) -> IncomeEvent:
    return IncomeEvent(
        pay_date=date(2026, month, 14),
        ticker="ZZZZ11",
        kind=kind,
        amount=Money(Decimal(amount), Currency.BRL),
        quantity=Decimal(quantity),
    )


def test_a_month_well_below_the_usual_is_a_cut() -> None:
    events = [paid(m, "10") for m in range(7, 12)] + [paid(12, "8")]

    assert income_cuts(events, HELD, TODAY) == [
        IncomeCut(
            "ZZZZ11", YearMonth(2026, 12), Decimal("0.0800"), Decimal("0.1000"), Decimal("-20.0")
        )
    ]


def test_an_extra_payment_does_not_turn_the_next_month_into_a_cut() -> None:
    events = [paid(m, "10") for m in range(7, 11)] + [paid(11, "25"), paid(12, "9.50")]

    assert income_cuts(events, HELD, TODAY) == []


def test_two_payments_in_a_month_add_up() -> None:
    events = [paid(m, "10") for m in range(8, 12)] + [paid(12, "6"), paid(12, "4")]

    assert income_cuts(events, HELD, TODAY) == []


def test_what_cannot_be_compared_stays_out() -> None:
    old = [paid(m, "10") for m in range(5, 10)] + [paid(10, "5")]  # o último é de outubro
    short = [paid(10, "10"), paid(11, "10"), paid(12, "5")]
    steady = [paid(m, "10") for m in range(7, 12)]

    assert income_cuts(old, HELD, TODAY) == []
    assert income_cuts(short, HELD, TODAY) == []
    assert income_cuts([*steady, paid(12, "5", kind=IncomeKind.DIVIDEND)], HELD, TODAY) == []
    assert income_cuts([*steady, paid(12, "5", quantity=70)], HELD, TODAY) == []
    assert income_cuts([*steady, paid(12, "5")], {}, TODAY) == []
    # Pago depois de hoje ainda não conta.
    assert income_cuts([*steady, paid(12, "5")], HELD, date(2026, 12, 1)) == []
