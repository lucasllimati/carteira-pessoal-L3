"""Histórico do ativo: tudo o que a carteira considera, com a posição depois de cada passo."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.asset_history import StepKind, asset_history


def brl(value: str) -> Money:
    return Money(Decimal(value), Currency.BRL)


def trade(day: date, quantity: str, price: str, side: TradeSide = TradeSide.BUY) -> Trade:
    return Trade(
        trade_date=day,
        ticker="ABCB4",
        side=side,
        quantity=Decimal(quantity),
        unit_price=brl(price),
        fees=brl("0"),
    )


def paid(day: date, quantity: str, amount: str, ex_date: date | None = None) -> IncomeEvent:
    return IncomeEvent(
        pay_date=day,
        ticker="ABCB4",
        kind=IncomeKind.JCP,
        amount=brl(amount),
        quantity=Decimal(quantity),
        ex_date=ex_date,
    )


LEDGER = [
    ("t1", trade(date(2022, 5, 30), "3", "16.60")),
    ("t2", trade(date(2022, 6, 6), "50", "16.10")),
    ("t3", trade(date(2022, 6, 17), "5", "15.00")),
    ("t4", trade(date(2022, 7, 6), "10", "15.25")),
]


def test_each_step_shows_the_position_and_average_after_it() -> None:
    rows = asset_history(LEDGER, [], "ABCB4")

    assert [(r.ref, r.kind, r.held) for r in rows] == [
        ("t1", StepKind.BUY, Decimal(3)),
        ("t2", StepKind.BUY, Decimal(53)),
        ("t3", StepKind.BUY, Decimal(58)),
        ("t4", StepKind.BUY, Decimal(68)),
    ]
    assert rows[1].average is not None
    assert rows[1].average.amount.quantize(Decimal("0.01")) == Decimal("16.13")


def test_income_shows_what_the_portfolio_held_on_its_day() -> None:
    income = [("i1", paid(date(2022, 7, 13), "58", "20.30", ex_date=date(2022, 6, 30)))]

    rows = asset_history(LEDGER, income, "ABCB4")

    [row] = [r for r in rows if r.kind is StepKind.INCOME]
    assert (row.ref, row.quantity, row.held, row.held_on) == (
        "i1",
        Decimal(58),
        Decimal(58),
        date(2022, 6, 30),
    )
    assert [r.ref for r in rows] == ["t1", "t2", "t3", "t4", "i1"]


def test_without_ex_date_income_compares_with_the_payment_day() -> None:
    income = [("i1", paid(date(2022, 7, 13), "58", "20.30"))]

    [row] = [r for r in asset_history(LEDGER, income, "ABCB4") if r.kind is StepKind.INCOME]

    assert (row.held, row.held_on) == (Decimal(68), date(2022, 7, 13))


def test_a_sale_shows_its_result_and_events_change_the_position() -> None:
    ledger = [
        *LEDGER[:2],
        (
            "e1",
            CorporateEvent(
                date(2022, 6, 10),
                "ABCB4",
                CorporateEventKind.SUBSCRIPTION,
                Decimal(3),
                Currency.BRL,
                brl("14.48"),
            ),
        ),
        ("t5", trade(date(2022, 8, 1), "6", "20.00", TradeSide.SELL)),
    ]

    rows = asset_history(ledger, [], "ABCB4")

    assert [(r.ref, r.kind, r.held) for r in rows] == [
        ("t1", StepKind.BUY, Decimal(3)),
        ("t2", StepKind.BUY, Decimal(53)),
        ("e1", StepKind.SUBSCRIPTION, Decimal(56)),
        ("t5", StepKind.SELL, Decimal(50)),
    ]
    assert rows[2].unit_price == brl("14.48")
    assert rows[3].result is not None
    assert rows[3].result.amount > 0


def test_selling_everything_leaves_no_average() -> None:
    ledger = [LEDGER[0], ("t9", trade(date(2022, 6, 1), "3", "17.00", TradeSide.SELL))]

    last = asset_history(ledger, [], "ABCB4")[-1]

    assert (last.held, last.average) == (Decimal(0), None)
    assert last.cost_pending is False


def test_a_sale_with_an_incomplete_result_is_marked_even_when_nothing_is_left() -> None:
    """Venda aceita maior que a posição: a linha dela diz que o resultado está incompleto."""
    sale = trade(date(2022, 6, 1), "5", "17.00", TradeSide.SELL)
    ledger = [LEDGER[0], ("t9", replace(sale, accepts_shortfall=True))]

    first, last = asset_history(ledger, [], "ABCB4")

    assert (last.held, last.cost_pending) == (Decimal(0), True)
    assert first.cost_pending is False


def test_other_assets_are_left_out() -> None:
    other = Trade(
        trade_date=date(2022, 6, 1),
        ticker="ITSA4",
        side=TradeSide.BUY,
        quantity=Decimal(1),
        unit_price=brl("10"),
        fees=brl("0"),
    )

    rows = asset_history([*LEDGER, ("x", other)], [], "ABCB4")

    assert "x" not in {r.ref for r in rows}
