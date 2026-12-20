"""Posição de direitos e recibos de subscrição (ADR 0030): só a visão, fora do ledger."""

from datetime import date
from decimal import Decimal

from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.rights import (
    Conversion,
    RightsMove,
    RightsMoveKind,
    rights_positions,
)

K = RightsMoveKind


def brl(value: str) -> Money:
    return Money(Decimal(value), Currency.BRL)


def move(day: int, ticker: str, kind: RightsMoveKind, qty: str, price: str | None = None):
    return RightsMove(
        date(2026, 2, day), ticker, kind, Decimal(qty), None if price is None else brl(price)
    )


def test_rights_received_bought_and_exercised_become_receipts() -> None:
    moves = [
        move(1, "XPML12", K.RECEIVED, "3"),
        move(3, "XPML12", K.BOUGHT, "2", "1.50"),
        move(5, "XPML12", K.EXERCISED, "5"),
        move(6, "XPML13", K.RECEIPT, "5"),
    ]

    rights, receipts = rights_positions(moves, [])

    assert (rights.ticker, rights.kind, rights.quantity) == ("XPML12", "right", Decimal(0))
    assert (rights.received, rights.exercised) == (Decimal(3), Decimal(5))
    assert rights.bought == brl("3.00")
    assert rights.main_ticker == "XPML11"
    assert (receipts.ticker, receipts.kind, receipts.quantity) == ("XPML13", "receipt", Decimal(5))
    assert [m.kind for m in receipts.moves] == [K.RECEIPT]


def test_receipts_end_when_the_main_code_gets_the_conversion() -> None:
    moves = [move(6, "XPML13", K.RECEIPT, "5"), move(6, "BBAS9", K.RECEIPT, "4")]
    conversions = [Conversion(date(2026, 3, 10), "XPML11", Decimal(5))]

    first, second = rights_positions(moves, conversions)

    assert (first.ticker, first.quantity) == ("BBAS9", Decimal(4))
    assert (second.ticker, second.quantity, second.converted) == ("XPML13", Decimal(0), Decimal(5))
    assert second.converted_on == date(2026, 3, 10)


def test_a_conversion_before_the_receipt_does_not_consume_it() -> None:
    moves = [move(6, "XPML13", K.RECEIPT, "5")]

    [receipt] = rights_positions(moves, [Conversion(date(2026, 1, 1), "XPML11", Decimal(5))])

    assert receipt.quantity == Decimal(5)


def test_an_explicit_debit_on_the_receipt_is_not_counted_twice() -> None:
    moves = [move(6, "XPML13", K.RECEIPT, "5"), move(20, "XPML13", K.CONVERTED, "5")]
    conversions = [Conversion(date(2026, 2, 20), "XPML11", Decimal(5))]

    [receipt] = rights_positions(moves, conversions)

    assert (receipt.quantity, receipt.converted) == (Decimal(0), Decimal(5))


def test_sales_and_lapsed_rights_never_go_below_zero() -> None:
    moves = [
        move(1, "ABCB1", K.RECEIVED, "10"),
        move(4, "ABCB1", K.SOLD, "4", "0.80"),
        move(9, "ABCB1", K.LAPSED, "8"),
    ]

    [right] = rights_positions(moves, [])

    assert right.quantity == Decimal(0)
    assert right.sold == brl("3.20")
    assert right.lapsed == Decimal(6)  # só o que ainda havia
    assert right.main_ticker == "ABCB3"


def test_a_sale_without_price_counts_quantity_but_no_amount() -> None:
    [right] = rights_positions(
        [move(1, "ABCB2", K.RECEIVED, "10"), move(2, "ABCB2", K.SOLD, "10")], []
    )

    assert (right.quantity, right.sold, right.sold_without_price) == (Decimal(0), None, True)
