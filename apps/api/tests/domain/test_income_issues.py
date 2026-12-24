"""Avisos de provento na central (ADR 0023): por cota sem cotas e extrato que não bate."""

import uuid
from dataclasses import replace
from datetime import date
from decimal import Decimal

from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.issues import IncomeCheck, IssueKind, RightsBook, income_issues
from carteira.domain.portfolio.rights import (
    Conversion,
    RightsMove,
    RightsMoveKind,
    rights_held_at,
)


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


FRACTION = [*LEDGER, buy(date(2026, 2, 2), "0.1")]  # sobra de bonificação, leiloada depois


def test_a_fraction_left_out_of_the_payment_is_fine() -> None:
    """O extrato pode pagar só pelas inteiras (100) ou pela fração também (100,1)."""
    for ex_date in (date(2026, 8, 31), None):
        assert income_issues(FRACTION, [check(ex_date=ex_date)]) == []
        paid = check(ex_date=ex_date, quantity=Decimal("100.1"))
        assert income_issues(LEDGER, [paid]) == []


def test_a_whole_share_of_difference_is_still_flagged() -> None:
    day = date(2026, 8, 31)
    for quantity in ("101", "99", "99.9", "100.2"):
        found = income_issues(FRACTION, [check(ex_date=day, quantity=Decimal(quantity))])
        assert [issue.kind for _, issue in found] == [IssueKind.INCOME_QUANTITY_MISMATCH]


def test_less_than_one_share_or_foreign_fractions_must_match() -> None:
    half = [buy(date(2026, 1, 10), "0.5")]
    assert income_issues(half, [check(quantity=Decimal(0))]) != []
    foreign = [replace(entry, ticker="VOO") for entry in FRACTION]
    assert income_issues(foreign, [check(ticker="VOO")]) != []


def test_without_ex_date_a_trade_between_ex_date_and_payment_is_not_noise() -> None:
    """O extrato da B3 não traz a data com: vale a posição no pagamento ou 45 dias antes."""
    ledger = [*LEDGER, buy(date(2026, 9, 1), "40", TradeSide.SELL)]  # vendeu depois da data com
    assert income_issues(ledger, [check()]) == []


def test_without_ex_date_a_quantity_held_inside_the_window_is_fine() -> None:
    """Pago por 58 em 13/07: a carteira teve 58 de 17/06 a 05/07 (a data com caiu aí) e 68
    depois da compra de 06/07. Nem o pagamento nem 45 dias antes mostram 58."""
    ledger = [
        buy(date(2022, 5, 30), "3"),
        buy(date(2022, 6, 6), "50"),
        buy(date(2022, 6, 17), "5"),
        buy(date(2022, 7, 6), "10"),
    ]
    row = check(pay_date=date(2022, 7, 13), quantity=Decimal(58))

    assert income_issues(ledger, [row]) == []


def test_without_ex_date_a_quantity_held_only_before_the_window_is_flagged() -> None:
    ledger = [buy(date(2022, 1, 10), "58"), buy(date(2022, 5, 2), "10")]
    row = check(pay_date=date(2022, 7, 13), quantity=Decimal(58))

    [(_, issue)] = income_issues(ledger, [row])

    assert (issue.kind, issue.held) == (IssueKind.INCOME_QUANTITY_MISMATCH, Decimal(68))


def test_without_ex_date_a_quantity_never_held_is_flagged() -> None:
    [(_, issue)] = income_issues(LEDGER, [check(quantity=Decimal(10))])
    assert (issue.kind, issue.held) == (IssueKind.INCOME_QUANTITY_MISMATCH, Decimal(100))


def test_manual_totals_and_rows_without_quantity_are_not_checked() -> None:
    rows = [
        check(imported=False, quantity=Decimal(999)),  # total lançado à mão
        check(quantity=None),  # extrato sem quantidade
    ]
    assert income_issues(LEDGER, rows) == []


K = RightsMoveKind
SUBSCRIPTION = RightsBook(
    moves=[
        RightsMove(date(2023, 5, 22), "HGLG12", K.RECEIVED, Decimal(4)),
        RightsMove(date(2023, 6, 1), "HGLG12", K.EXERCISED, Decimal(4)),
        RightsMove(date(2023, 6, 2), "HGLG13", K.RECEIPT, Decimal(4)),
        RightsMove(date(2023, 6, 16), "HGLG14", K.RECEIPT, Decimal(9)),
    ],
    conversions=[
        Conversion(date(2023, 8, 2), "HGLG11", Decimal(9)),
        Conversion(date(2023, 8, 2), "HGLG11", Decimal(4)),
    ],
)


def test_income_on_receipts_is_checked_against_the_receipts() -> None:
    """O rendimento pro rata dos recibos (HGLG13, HGLG14) é conferido com os recibos que a
    pessoa tinha, não com o ledger (onde os recibos não entram, ADR 0030)."""
    rows = [
        check(ticker="HGLG13", pay_date=date(2023, 7, 14), quantity=Decimal(4)),
        check(ticker="HGLG14", pay_date=date(2023, 7, 14), quantity=Decimal(9)),
    ]

    assert income_issues([], rows, SUBSCRIPTION) == []


def test_income_on_receipts_the_statement_never_brought_is_not_flagged() -> None:
    """Sem nenhum movimento do recibo guardado não há com o que comparar: o próprio pagamento
    mostra que a pessoa tinha os recibos."""
    row = check(ticker="HGLG13", quantity=Decimal(24))

    assert income_issues(LEDGER, [row]) == []
    # Um código comum que não está na carteira continua avisando.
    assert len(income_issues(LEDGER, [check(ticker="HGLG11", quantity=Decimal(24))])) == 1


def test_income_on_receipts_after_the_conversion_is_still_flagged() -> None:
    """Fora da janela da data com (45 dias antes do pagamento), os recibos já viraram cotas."""
    row = check(ticker="HGLG13", pay_date=date(2023, 10, 16), quantity=Decimal(4))

    [(_, issue)] = income_issues([], [row], SUBSCRIPTION)

    assert (issue.kind, issue.held) == (IssueKind.INCOME_QUANTITY_MISMATCH, Decimal(0))


def test_rights_quantities_on_each_day() -> None:
    held = rights_held_at(
        SUBSCRIPTION.moves,
        SUBSCRIPTION.conversions,
        [("HGLG13", date(2023, 6, 1)), ("HGLG13", date(2023, 7, 14)), ("HGLG14", date(2023, 8, 2))],
    )

    assert held == {
        ("HGLG13", date(2023, 6, 1)): Decimal(0),
        ("HGLG13", date(2023, 7, 14)): Decimal(4),
        ("HGLG14", date(2023, 8, 2)): Decimal(0),
    }
