"""Aporte planejado e feito: meses, plano por vigência e o que conta como dinheiro novo."""

from datetime import date
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind, cash_moves
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.contribution_plan import (
    PlanStep,
    monthly_contributions,
    planned_for,
)

BRL = Currency.BRL


def step(month: str, amount: str) -> PlanStep:
    return PlanStep(YearMonth.parse(month), Decimal(amount))


def entry(day: str, kind: HoldingEntryKind, amount: str) -> HoldingEntry:
    return HoldingEntry(date.fromisoformat(day), kind, Money(Decimal(amount), BRL))


def test_changing_the_plan_keeps_what_was_agreed_in_past_months() -> None:
    steps = [step("2026-03", "1000"), step("2026-01", "500")]

    assert planned_for(YearMonth(2025, 12), steps) is None
    assert planned_for(YearMonth(2026, 2), steps) == Decimal(500)
    assert planned_for(YearMonth(2026, 3), steps) == Decimal(1000)
    assert planned_for(YearMonth(2027, 1), steps) == Decimal(1000)


def test_a_zero_step_ends_the_plan_from_that_month_on() -> None:
    steps = [step("2026-01", "500"), step("2026-03", "0")]

    assert planned_for(YearMonth(2026, 2), steps) == Decimal(500)
    assert planned_for(YearMonth(2026, 3), steps) is None


def test_months_add_stocks_and_holdings_without_gaps() -> None:
    result = monthly_contributions(
        [(date(2026, 1, 31), Decimal(300)), (date(2026, 1, 5), Decimal(-100))],
        [(date(2026, 1, 10), Decimal(50)), (date(2026, 3, 1), Decimal(-70))],
        [step("2026-02", "200")],
        until=YearMonth(2026, 3),
        months=3,
    )

    assert [str(m.month) for m in result] == ["2026-01", "2026-02", "2026-03"]
    assert [m.done for m in result] == [Decimal(250), Decimal(0), Decimal(-70)]
    assert [m.planned for m in result] == [None, Decimal(200), Decimal(200)]


def test_months_outside_the_window_do_not_count() -> None:
    result = monthly_contributions(
        [(date(2025, 12, 31), Decimal(300)), (date(2026, 2, 1), Decimal(9))],
        [],
        [],
        until=YearMonth(2026, 1),
        months=1,
    )

    assert [(str(m.month), m.done) for m in result] == [("2026-01", Decimal(0))]


def test_cash_moves_count_deposits_and_redemptions_but_not_balances() -> None:
    entries = [
        entry("2026-01-05", HoldingEntryKind.BALANCE, "50000"),  # saldo de partida
        entry("2026-02-05", HoldingEntryKind.DEPOSIT, "1000"),
        entry("2026-03-05", HoldingEntryKind.BALANCE, "51500"),
        entry("2026-04-05", HoldingEntryKind.WITHDRAWAL, "500"),
        entry("2026-05-05", HoldingEntryKind.CLOSE, "0"),
    ]

    assert cash_moves(entries, BRL) == [
        (date(2026, 2, 5), Decimal(1000)),
        (date(2026, 4, 5), Decimal(-500)),
        (date(2026, 5, 5), Decimal(-51000)),
    ]


def test_a_redemption_without_the_deposit_in_the_statement_still_came_back() -> None:
    # O extrato começa no meio: o valor do resgate é conhecido e, reaplicado, se anula.
    entries = [entry("2026-01-05", HoldingEntryKind.WITHDRAWAL, "800")]

    assert cash_moves(entries, BRL) == [(date(2026, 1, 5), Decimal(-800))]
