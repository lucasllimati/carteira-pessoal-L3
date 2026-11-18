from datetime import date
from decimal import Decimal

from carteira.application.reconcile import settled_duplicates, traded_duplicates
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money


def buy(day: date, quantity: str = "100", price: str = "10") -> Trade:
    brl = Currency.BRL
    return Trade(
        day, "ITSA4", TradeSide.BUY, Decimal(quantity), Money(Decimal(price), brl), Money.zero(brl)
    )


def test_settlement_matches_a_trade_up_to_seven_days_before() -> None:
    saved = [(buy(date(2026, 1, 8)), "b3_negociacao"), (buy(date(2026, 1, 1)), None)]

    matched = settled_duplicates(
        [buy(date(2026, 1, 12)), buy(date(2026, 1, 12)), buy(date(2026, 1, 20))], saved
    )

    # O dia 08 casa com a primeira liquidação; o dia 01 está fora da janela da segunda
    # (11 dias) e da terceira; cada salvo casa uma vez só.
    assert matched == {0}


def test_settlement_does_not_match_other_quantities_prices_or_statement_trades() -> None:
    saved = [
        (buy(date(2026, 1, 8), quantity="99"), "b3_negociacao"),
        (buy(date(2026, 1, 8), price="10.01"), "template_csv"),
        (buy(date(2026, 1, 8)), "b3_movimentacao"),
    ]

    assert settled_duplicates([buy(date(2026, 1, 12))], saved) == set()


def test_trade_matches_a_saved_settlement_after_it() -> None:
    saved = [(buy(date(2026, 1, 12)), "b3_movimentacao")]

    assert traded_duplicates([buy(date(2026, 1, 8)), buy(date(2026, 1, 13))], saved) == {0}
