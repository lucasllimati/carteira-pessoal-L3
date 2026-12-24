from datetime import date
from decimal import Decimal
from time import perf_counter

from carteira.application.reconcile import (
    EventMatch,
    settled_duplicates,
    stated_events,
    traded_duplicates,
)
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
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


def _event(
    day: date, quantity: str, kind: CorporateEventKind = CorporateEventKind.BONUS, **changes: str
) -> CorporateEvent:
    return CorporateEvent(
        day, changes.get("ticker", "ITSA4"), kind, Decimal(quantity), Currency.BRL
    )


def test_a_statement_event_already_entered_by_hand_is_the_same_one() -> None:
    """À mão vai a data-ex e as inteiras; o extrato traz o crédito, dias depois, e a fração."""
    manual = [_event(date(2024, 12, 3), "3"), _event(date(2025, 12, 19), "1")]
    statement = [_event(date(2025, 12, 29), "1.52"), _event(date(2024, 12, 6), "3.65")]
    assert stated_events(statement, manual) == EventMatch({0: 1, 1: 0}, 0)


def test_each_manual_event_covers_one_statement_event() -> None:
    day = date(2024, 12, 6)
    found = stated_events([_event(day, "3"), _event(day, "3.2")], [_event(day, "3")])
    assert found == EventMatch({0: 0}, 0)


def test_one_line_per_broker_adds_up_to_the_total_the_person_entered() -> None:
    """A busca calcula sobre a posição inteira; o extrato traz uma linha por corretora."""
    day = date(2024, 12, 6)
    lines = [_event(day, "2.6"), _event(day, "1.05")]
    assert stated_events(lines, [_event(date(2024, 12, 3), "3")]) == EventMatch({0: 0, 1: 0}, 0)
    # Uma por corretora também à mão: cada uma com a sua.
    apart = [_event(date(2024, 12, 3), "1"), _event(date(2024, 12, 3), "2")]
    assert stated_events(lines, apart) == EventMatch({0: 1, 1: 0}, 0)


def test_lines_of_different_kinds_are_not_added_up() -> None:
    day = date(2024, 12, 6)
    lines = [_event(day, "2"), _event(day, "1", CorporateEventKind.SPLIT)]
    found = stated_events(lines, [_event(date(2024, 12, 3), "3")])
    assert found == EventMatch({}, 2)


def test_another_quantity_in_the_same_weeks_is_only_a_warning() -> None:
    found = stated_events([_event(date(2024, 12, 6), "2")], [_event(date(2024, 12, 3), "3")])
    assert found == EventMatch({}, 1)


def test_other_assets_dates_directions_and_subscriptions_do_not_match() -> None:
    manual = [_event(date(2024, 12, 3), "3")]
    subscription, reverse = CorporateEventKind.SUBSCRIPTION, CorporateEventKind.REVERSE_SPLIT
    for event in (
        _event(date(2024, 12, 6), "3", ticker="KLBN4"),
        _event(date(2025, 3, 6), "3"),
        _event(date(2024, 11, 20), "3"),
        _event(date(2024, 12, 6), "3", subscription),
        _event(date(2024, 12, 6), "3", reverse),
    ):
        assert stated_events([event], manual) == EventMatch({}, 0)


def test_event_matching_stays_fast_on_a_hostile_statement() -> None:
    same = [_event(date(2024, 12, 3), "3")] * 5000
    started = perf_counter()
    assert len(stated_events(same, same).duplicates) == 5000
    assert len(stated_events([_event(date(2024, 12, 3), "2")] * 5000, same).duplicates) == 0
    assert perf_counter() - started < 2
