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

    match = settled_duplicates(
        [buy(date(2026, 1, 12)), buy(date(2026, 1, 12)), buy(date(2026, 1, 20))], saved
    )

    # O dia 08 casa com uma das liquidações do dia 12; o dia 01 está fora da janela das
    # outras; cada salvo casa uma vez só.
    assert set(match.duplicates) == {0}
    assert match.duplicates[0] == 0


def test_settlement_does_not_match_other_quantities_prices_or_statement_trades() -> None:
    saved = [
        (buy(date(2026, 1, 8), quantity="99"), "b3_negociacao"),
        (buy(date(2026, 1, 8), price="10.01"), "template_csv"),
        (buy(date(2026, 1, 8)), "b3_movimentacao"),
    ]

    match = settled_duplicates([buy(date(2026, 1, 12))], saved)

    assert match.duplicates == {}
    assert match.near_misses == 1  # mesmo ativo e lado na semana: avisa


def test_trade_matches_a_saved_settlement_after_it() -> None:
    saved = [(buy(date(2026, 1, 12)), "b3_movimentacao")]

    match = traded_duplicates([buy(date(2026, 1, 8)), buy(date(2026, 1, 13))], saved)

    assert match.duplicates == {0: 0}


def test_statement_order_newest_first_still_pairs_each_trade_with_its_settlement() -> None:
    # Pregões nos dias 1 e 4, liquidações nos dias 5 e 3 (o extrato vem do mais novo).
    saved = [(buy(date(2026, 1, 1)), "b3_negociacao"), (buy(date(2026, 1, 4)), "b3_negociacao")]

    match = settled_duplicates([buy(date(2026, 1, 6)), buy(date(2026, 1, 3))], saved)

    assert match.duplicates == {1: 0, 0: 1}


def test_settlement_that_sums_the_trades_of_the_day_is_one_business() -> None:
    saved = [
        (buy(date(2026, 1, 8), quantity="60", price="10"), "b3_negociacao"),
        (buy(date(2026, 1, 8), quantity="40", price="10.10"), "b3_negociacao"),
    ]

    # 100 ao preço médio 10,04 (604 + 404 = 1.004).
    match = settled_duplicates([buy(date(2026, 1, 12), quantity="100", price="10.04")], saved)

    assert set(match.duplicates) == {0}


def test_trades_of_the_day_that_sum_a_saved_settlement_are_all_duplicates() -> None:
    saved = [(buy(date(2026, 1, 12), quantity="100", price="10.04"), "b3_movimentacao")]

    match = traded_duplicates(
        [
            buy(date(2026, 1, 8), quantity="60", price="10"),
            buy(date(2026, 1, 8), quantity="40", price="10.10"),
        ],
        saved,
    )

    assert match.duplicates == {0: 0, 1: 0}
