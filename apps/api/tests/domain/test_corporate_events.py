from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.errors import (
    InsufficientPositionError,
    InvalidTransactionError,
    NoPositionError,
    UnsupportedOperationError,
)
from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Trade,
    TradeSide,
)
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import apply_candidates, build_portfolio

D1 = date(2026, 3, 2)
D2 = date(2026, 3, 3)
D3 = date(2026, 3, 4)
SPLIT = CorporateEventKind.SPLIT
REVERSE_SPLIT = CorporateEventKind.REVERSE_SPLIT
BONUS = CorporateEventKind.BONUS
SUBSCRIPTION = CorporateEventKind.SUBSCRIPTION


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def buy(day: date, ticker: str, quantity: str, price: str) -> Trade:
    return Trade(day, ticker, TradeSide.BUY, Decimal(quantity), brl(price), brl("0"))


def sell(day: date, ticker: str, quantity: str, price: str) -> Trade:
    return Trade(day, ticker, TradeSide.SELL, Decimal(quantity), brl(price), brl("0"))


def event(
    day: date, ticker: str, kind: CorporateEventKind, quantity: str, unit_cost: str | None = None
) -> CorporateEvent:
    return CorporateEvent(
        event_date=day,
        ticker=ticker,
        kind=kind,
        quantity=Decimal(quantity),
        currency=Currency.BRL,
        unit_cost=None if unit_cost is None else brl(unit_cost),
    )


def test_split_adds_the_received_shares_and_keeps_the_total_cost() -> None:
    state = build_portfolio([buy(D1, "ITSA4", "100", "10"), event(D2, "ITSA4", SPLIT, "900")])

    position = state.positions["ITSA4"]
    assert position.quantity == Decimal("1000")
    assert position.total_cost == brl("1000")
    assert position.average_cost == brl("1")
    assert not position.cost_pending


def test_reverse_split_sets_the_new_quantity_and_keeps_the_total_cost() -> None:
    state = build_portfolio([buy(D1, "MGLU3", "100", "2"), event(D2, "MGLU3", REVERSE_SPLIT, "10")])

    assert state.positions["MGLU3"].quantity == Decimal("10")
    assert state.positions["MGLU3"].total_cost == brl("200")


def test_bonus_with_informed_cost_enters_the_average_price() -> None:
    state = build_portfolio(
        [buy(D1, "ITSA4", "100", "10"), event(D2, "ITSA4", BONUS, "10", unit_cost="5")]
    )

    position = state.positions["ITSA4"]
    assert position.quantity == Decimal("110")
    assert position.total_cost == brl("1050")
    assert not position.cost_pending


def test_bonus_without_cost_is_pending_and_the_flag_follows_the_sales() -> None:
    state = build_portfolio(
        [
            buy(D1, "ITSA4", "100", "10"),
            event(D2, "ITSA4", BONUS, "10"),
            sell(D3, "ITSA4", "55", "12"),
        ]
    )

    assert state.positions["ITSA4"].cost_pending
    assert state.positions["ITSA4"].total_cost == brl("500")
    assert state.realized[0].cost_pending


def test_subscription_can_open_a_position() -> None:
    state = build_portfolio([event(D1, "XPML11", SUBSCRIPTION, "7", unit_cost="100")])

    assert state.positions["XPML11"].quantity == Decimal("7")
    assert state.positions["XPML11"].total_cost == brl("700")


def test_closing_the_position_clears_the_pending_flag() -> None:
    state = build_portfolio(
        [
            event(D1, "XPML11", SUBSCRIPTION, "7"),
            sell(D2, "XPML11", "7", "100"),
            buy(D3, "XPML11", "1", "100"),
        ]
    )

    assert not state.positions["XPML11"].cost_pending


@pytest.mark.parametrize("kind", [SPLIT, REVERSE_SPLIT])
def test_split_without_position_is_refused(kind: CorporateEventKind) -> None:
    with pytest.raises(NoPositionError):
        build_portfolio([event(D1, "ITSA4", kind, "10")])


def test_events_come_before_trades_on_the_same_day() -> None:
    # Desdobro 1:2 e venda de 150 no mesmo dia: só fecha se o desdobro vier antes.
    state = build_portfolio(
        [
            buy(D1, "ITSA4", "100", "10"),
            sell(D2, "ITSA4", "150", "6"),
            event(D2, "ITSA4", SPLIT, "100"),
        ]
    )

    assert state.positions["ITSA4"].quantity == Decimal("50")


def test_unit_cost_only_for_bonus_and_subscription() -> None:
    with pytest.raises(InvalidTransactionError):
        event(D1, "ITSA4", SPLIT, "10", unit_cost="1")


def test_event_quantity_must_be_positive() -> None:
    with pytest.raises(InvalidTransactionError):
        event(D1, "ITSA4", BONUS, "0")


def test_event_cost_in_another_currency_is_refused() -> None:
    with pytest.raises(InvalidTransactionError):
        CorporateEvent(
            D1, "ITSA4", BONUS, Decimal("1"), Currency.BRL, Money(Decimal("1"), Currency.USD)
        )


def test_candidates_that_do_not_fit_are_rejected_and_the_rest_is_accepted() -> None:
    existing = [buy(D1, "ITSA4", "100", "10")]
    candidates: list[LedgerEntry] = [
        sell(D2, "PETR4", "10", "30"),  # sem compra anterior: histórico começa no meio
        buy(D2, "ITSA4", "10", "11"),
        event(D3, "BBAS3", SPLIT, "10"),  # desdobro sem posição
        sell(D3, "ITSA4", "110", "12"),
    ]

    outcome = apply_candidates(existing, candidates)

    assert outcome.accepted == (1, 3)
    assert [index for index, _ in outcome.rejected] == [0, 2]
    assert all(reason for _, reason in outcome.rejected)


def test_candidate_day_trade_with_a_saved_buy_is_accepted() -> None:
    existing = [buy(D1, "ITSA4", "100", "10"), buy(D2, "ITSA4", "10", "10")]
    candidates = [sell(D2, "ITSA4", "10", "11"), buy(D3, "ITSA4", "1", "10")]

    outcome = apply_candidates(existing, candidates)

    assert outcome.accepted == (0, 1)
    assert outcome.rejected == ()


def test_candidate_that_would_break_a_saved_entry_is_rejected() -> None:
    # Um grupamento novo antes de uma venda já salva reduz a posição e a venda salva
    # deixaria de caber: quem é recusado é o candidato, nunca o lançamento salvo.
    existing = [buy(D1, "ITSA4", "100", "10"), sell(D3, "ITSA4", "50", "10")]
    candidates: list[LedgerEntry] = [
        event(D2, "ITSA4", REVERSE_SPLIT, "10"),
        buy(D2, "PETR4", "1", "30"),
    ]

    outcome = apply_candidates(existing, candidates)

    assert outcome.rejected == ((0, "Conflita com lançamentos já salvos deste ativo."),)
    assert outcome.accepted == (1,)


def test_candidate_buy_and_sell_on_the_same_day_are_both_accepted() -> None:
    candidates = [buy(D1, "ITSA4", "10", "10"), sell(D1, "ITSA4", "10", "11")]

    outcome = apply_candidates([], candidates)

    assert outcome.accepted == (0, 1)


def test_candidate_day_trade_selling_more_than_held_is_rejected() -> None:
    # Compra 10 e vende 15 no dia sem posição anterior: a sobra (5) não tem de onde sair.
    candidates = [buy(D1, "ITSA4", "10", "10"), sell(D1, "ITSA4", "15", "11")]

    outcome = apply_candidates([], candidates)

    assert outcome.accepted == (0,)
    assert [index for index, _ in outcome.rejected] == [1]


def test_rejected_day_trade_candidate_does_not_change_the_day_match() -> None:
    # A venda de 20 no dia não cabe e sai; sem ela, a compra de 10 vai para a posição e a
    # venda do dia seguinte cabe.
    candidates = [
        buy(D1, "ITSA4", "10", "10"),
        sell(D1, "ITSA4", "20", "11"),
        sell(D2, "ITSA4", "10", "12"),
    ]

    outcome = apply_candidates([], candidates)

    assert outcome.accepted == (0, 2)
    assert [index for index, _ in outcome.rejected] == [1]


def test_inconsistent_saved_ledger_raises() -> None:
    existing = [buy(D1, "ITSA4", "1", "10"), sell(D2, "ITSA4", "2", "10")]

    with pytest.raises(InsufficientPositionError):
        apply_candidates(existing, [buy(D3, "ITSA4", "1", "10")])


def test_reverse_split_must_reduce_the_quantity() -> None:
    with pytest.raises(InvalidTransactionError):
        build_portfolio([buy(D1, "MGLU3", "10", "2"), event(D2, "MGLU3", REVERSE_SPLIT, "20")])


def test_events_on_the_same_day_follow_a_fixed_order() -> None:
    entries: list[LedgerEntry] = [
        buy(D1, "ITSA4", "100", "10"),
        event(D2, "ITSA4", BONUS, "10", unit_cost="1"),
        event(D2, "ITSA4", REVERSE_SPLIT, "11"),
    ]

    forward = build_portfolio(entries).positions["ITSA4"]
    backward = build_portfolio([entries[0], entries[2], entries[1]]).positions["ITSA4"]

    # Grupamento antes da bonificação, qualquer que seja a ordem da lista.
    assert forward == backward
    assert forward.quantity == Decimal(21)


def test_recheck_work_is_budgeted_for_the_whole_import(monkeypatch: pytest.MonkeyPatch) -> None:
    from carteira.domain.portfolio import position  # noqa: PLC0415

    monkeypatch.setattr(position, "MAX_RECHECK_WORK", 10)
    existing: list[LedgerEntry] = []
    candidates: list[LedgerEntry] = []
    for ticker in ("AAAA3", "BBBB3"):
        existing += [buy(D1, ticker, "10", "1"), sell(D3, ticker, "10", "1")]
        # Venda nova antes da venda salva: força a decisão candidato a candidato.
        candidates += [sell(D2, ticker, "5", "1"), buy(date(2026, 3, 9), ticker, "1", "1")]

    # Cada ativo sozinho cabe no teto (2 x 4 = 8), os dois juntos não (16).
    with pytest.raises(UnsupportedOperationError):
        apply_candidates(existing, candidates)
