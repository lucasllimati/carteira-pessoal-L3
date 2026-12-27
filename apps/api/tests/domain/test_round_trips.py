"""Ação que saiu e voltou pela mesma quantidade e preço: pode ser empréstimo."""

from datetime import date, timedelta
from decimal import Decimal

from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.issues import LoanExit, fingerprint, loan_returns, round_trips

OUT = date(2024, 3, 1)


def trade(side: TradeSide, day: date, quantity: str = "100", price: str = "10") -> Trade:
    brl = Currency.BRL
    return Trade(day, "ITSA4", side, Decimal(quantity), Money(Decimal(price), brl), Money.zero(brl))


SALE = trade(TradeSide.SELL, OUT)


def pairs(*others: Trade) -> list[tuple[int, int]]:
    return [(out, back) for out, back, _ in round_trips(list(enumerate([SALE, *others])))]


def test_the_same_quantity_and_price_within_a_year_is_asked() -> None:
    assert pairs(trade(TradeSide.BUY, OUT + timedelta(days=365))) == [(0, 1)]
    assert pairs(trade(TradeSide.BUY, OUT)) == [(0, 1)]


def test_what_is_not_a_round_trip() -> None:
    assert pairs(trade(TradeSide.BUY, OUT + timedelta(days=366))) == []
    assert pairs(trade(TradeSide.BUY, OUT - timedelta(days=1))) == []  # comprou e depois vendeu
    assert pairs(trade(TradeSide.BUY, OUT, quantity="50")) == []
    assert pairs(trade(TradeSide.BUY, OUT, price="10.01")) == []


def test_each_purchase_returns_only_one_sale() -> None:
    again = trade(TradeSide.SELL, OUT + timedelta(days=5))
    first = trade(TradeSide.BUY, OUT + timedelta(days=9))
    assert pairs(again, first) == [(0, 2)]
    assert pairs(again, first, trade(TradeSide.BUY, OUT + timedelta(days=20))) == [(0, 2), (1, 3)]


def test_another_return_date_brings_the_question_back() -> None:
    prints = {
        fingerprint(
            round_trips([(0, SALE), (1, trade(TradeSide.BUY, OUT + timedelta(days=n)))])[0][2]
        )
        for n in (3, 4)
    }
    assert len(prints) == 2


def test_the_first_equal_purchase_after_a_loan_left_is_asked() -> None:
    out = LoanExit(OUT, "ITSA4", Decimal(100))
    before = trade(TradeSide.BUY, OUT - timedelta(days=1))
    other = trade(TradeSide.BUY, OUT + timedelta(days=3), quantity="50")
    back = trade(TradeSide.BUY, OUT + timedelta(days=30), price="12")
    later = trade(TradeSide.BUY, OUT + timedelta(days=60))
    found = loan_returns([out], list(enumerate([before, other, back, later])))
    assert [(key, issue.trade_date, issue.out_on) for key, issue in found] == [
        (2, back.trade_date, OUT)
    ]
    assert loan_returns([out], [(0, trade(TradeSide.BUY, OUT + timedelta(days=366)))]) == []
    assert len(loan_returns([out, out], list(enumerate([back, later])))) == 2
