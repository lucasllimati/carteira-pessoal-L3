"""Avisos de provento na central (ADR 0023): por cota sem cotas e extrato que não bate."""

import uuid
from datetime import date
from decimal import Decimal

from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.issues import IncomeCheck, IssueKind, income_issues


def buy(day: date, quantity: str, side: TradeSide = TradeSide.BUY) -> Trade:
    return Trade(
        trade_date=day,
        ticker="ITSA4",
        side=side,
        quantity=Decimal(quantity),
        unit_price=Money(Decimal(10), Currency.BRL),
        fees=Money(Decimal(0), Currency.BRL),
    )


def check(**changes: object) -> IncomeCheck:
    fields: dict[str, object] = {
        "id": uuid.uuid4(),
        "ticker": "ITSA4",
        "pay_date": date(2026, 9, 15),
        "ex_date": None,
        "quantity": Decimal(100),
        "per_share": False,
        "imported": True,
    }
    fields.update(changes)
    return IncomeCheck(**fields)  # type: ignore[arg-type]


LEDGER = [buy(date(2026, 1, 10), "100")]


def test_per_share_without_shares_on_the_ex_date_is_flagged() -> None:
    row = check(per_share=True, imported=False, ex_date=date(2025, 12, 30))
    [(row_id, issue)] = income_issues(LEDGER, [row])
    assert (row_id, issue.kind, issue.ticker) == (
        row.id,
        IssueKind.INCOME_WITHOUT_POSITION,
        "ITSA4",
    )
    assert (issue.ex_date, issue.held) == (date(2025, 12, 30), Decimal(0))


def test_per_share_with_shares_is_fine() -> None:
    row = check(per_share=True, imported=False, ex_date=date(2026, 2, 27))
    assert income_issues(LEDGER, [row]) == []


def test_file_quantity_that_matches_the_ex_date_is_fine() -> None:
    assert income_issues(LEDGER, [check(ex_date=date(2026, 8, 31))]) == []


def test_file_quantity_that_differs_from_the_ex_date_is_flagged() -> None:
    row = check(ex_date=date(2026, 8, 31), quantity=Decimal(1000))
    [(row_id, issue)] = income_issues(LEDGER, [row])
    assert (row_id, issue.kind) == (row.id, IssueKind.INCOME_QUANTITY_MISMATCH)
    assert (issue.quantity, issue.held) == (Decimal(1000), Decimal(100))


def test_without_ex_date_a_trade_between_ex_date_and_payment_is_not_noise() -> None:
    """O extrato da B3 não traz a data com: vale a posição no pagamento ou 45 dias antes."""
    ledger = [*LEDGER, buy(date(2026, 9, 1), "40", TradeSide.SELL)]  # vendeu depois da data com
    assert income_issues(ledger, [check()]) == []


def test_without_ex_date_a_quantity_never_held_is_flagged() -> None:
    [(_, issue)] = income_issues(LEDGER, [check(quantity=Decimal(10))])
    assert (issue.kind, issue.held) == (IssueKind.INCOME_QUANTITY_MISMATCH, Decimal(100))


def test_manual_totals_and_rows_without_quantity_are_not_checked() -> None:
    rows = [
        check(imported=False, quantity=Decimal(999)),  # total lançado à mão
        check(quantity=None),  # extrato sem quantidade
    ]
    assert income_issues(LEDGER, rows) == []
