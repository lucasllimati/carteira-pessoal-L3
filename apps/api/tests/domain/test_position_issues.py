from dataclasses import replace
from datetime import date
from decimal import Decimal

from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Split, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.issues import (
    IssueKind,
    position_issues,
    price_outliers,
    split_factor,
    value_outliers,
)

D1 = date(2026, 3, 2)
D2 = date(2026, 3, 3)
D3 = date(2026, 3, 4)
D4 = date(2026, 3, 5)


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def buy(day: date, ticker: str, quantity: str, price: str) -> Trade:
    return Trade(
        trade_date=day,
        ticker=ticker,
        side=TradeSide.BUY,
        quantity=Decimal(quantity),
        unit_price=brl(price),
        fees=brl("0"),
    )


def event(day: date, ticker: str, kind: CorporateEventKind, quantity: str) -> CorporateEvent:
    return CorporateEvent(
        event_date=day,
        ticker=ticker,
        kind=kind,
        quantity=Decimal(quantity),
        currency=Currency.BRL,
    )


def kinds(entries: list[Trade | Split | CorporateEvent]) -> list[tuple[IssueKind, str]]:
    return [(issue.kind, issue.ticker) for issue in position_issues(entries)]


def test_a_clean_portfolio_has_no_issue() -> None:
    assert kinds([buy(D1, "ITSA4", "100", "10.00")]) == []


def test_a_bonus_without_cost_is_pending() -> None:
    entries = [buy(D1, "ITSA4", "100", "10.00"), event(D2, "ITSA4", CorporateEventKind.BONUS, "10")]
    assert kinds(entries) == [(IssueKind.COST_PENDING, "ITSA4")]


def test_a_position_that_costs_nothing_is_flagged() -> None:
    entries = [buy(D1, "ABCD3", "100", "0.00")]
    assert kinds(entries) == [(IssueKind.ZERO_COST, "ABCD3")]


def test_a_new_code_with_the_same_quantity_suggests_a_ticker_change() -> None:
    # TRPL4 parou de se mexer e ISAE4 apareceu sem custo com as mesmas 100 ações.
    entries = [
        buy(D1, "TRPL4", "100", "25.00"),
        event(D3, "ISAE4", CorporateEventKind.BONUS, "100"),
    ]
    issues = position_issues(entries)
    assert [(i.kind, i.ticker, i.other) for i in issues] == [
        (IssueKind.TICKER_CHANGE, "ISAE4", "TRPL4")
    ]


def test_no_ticker_change_when_the_old_code_moved_after_the_new_one_appeared() -> None:
    entries = [
        event(D2, "ISAE4", CorporateEventKind.BONUS, "100"),
        buy(D1, "TRPL4", "50", "25.00"),
        buy(D3, "TRPL4", "50", "25.00"),
    ]
    assert kinds(entries) == [(IssueKind.COST_PENDING, "ISAE4")]


def test_the_split_factor_counts_only_events_after_the_day() -> None:
    entries = [
        buy(D1, "WEGE3", "100", "40.00"),
        Split(ex_date=D2, ticker="WEGE3", from_quantity=1, to_quantity=2),
        event(D3, "WEGE3", CorporateEventKind.SPLIT, "200"),
    ]
    # 100 → 200 (1:2) → 400 (desdobro que dá mais 200): fator 4 antes de D2.
    assert split_factor(entries, "WEGE3", D1) == Decimal(4)
    assert split_factor(entries, "WEGE3", D2) == Decimal(2)
    assert split_factor(entries, "WEGE3", D4) == Decimal(1)


def test_a_reverse_split_divides_the_factor() -> None:
    entries = [
        buy(D1, "MGLU3", "100", "2.00"),
        event(D2, "MGLU3", CorporateEventKind.REVERSE_SPLIT, "10"),
    ]
    assert split_factor(entries, "MGLU3", D1) == Decimal("0.1")


def test_a_price_far_from_the_close_is_an_outlier() -> None:
    trades = [("a", buy(D1, "ITSA4", "100", "100.00")), ("b", buy(D2, "ITSA4", "100", "10.40"))]
    closes = {"ITSA4": {D1: Decimal("10.00"), D2: Decimal("10.00")}}
    found = price_outliers(trades, closes, entries=[t for _, t in trades])
    assert [(key, issue.kind, issue.deviation) for key, issue in found] == [
        ("a", IssueKind.PRICE_OUTLIER, Decimal("900.00"))
    ]
    assert found[0][1].close == Decimal("10.00")


def test_the_price_before_a_split_is_compared_with_the_adjusted_close() -> None:
    # Comprou a 40 antes do desdobro 1:2; o fechamento ajustado do dia mostra 20.
    entries: list[Trade | Split | CorporateEvent] = [
        buy(D1, "WEGE3", "100", "40.00"),
        Split(ex_date=D2, ticker="WEGE3", from_quantity=1, to_quantity=2),
    ]
    trades = [("a", entries[0])]
    closes = {"WEGE3": {D1: Decimal("20.00")}}
    assert price_outliers(trades, closes, entries=entries) == []


def test_without_a_close_nothing_is_said() -> None:
    trades = [("a", buy(D1, "ITSA4", "100", "100.00"))]
    assert price_outliers(trades, {}, entries=[t for _, t in trades]) == []


def test_the_old_code_keeps_the_kind_of_share() -> None:
    # TAEE11 (unit) também tem 100 e parou, mas uma PN (final 4) não vira unit (final 11).
    entries = [
        buy(D1, "TAEE11", "100", "34.00"),
        buy(D1, "TRPL4", "100", "25.00"),
        event(D3, "ISAE4", CorporateEventKind.BONUS, "100"),
    ]
    issues = position_issues(entries)
    assert [(i.kind, i.other) for i in issues] == [(IssueKind.TICKER_CHANGE, "TRPL4")]


def test_two_candidates_are_not_guessed() -> None:
    entries = [
        buy(D1, "TRPL4", "100", "25.00"),
        buy(D1, "CPLE6", "100", "9.00"),
        buy(D1, "GOAU4", "100", "9.00"),
        event(D3, "ISAE4", CorporateEventKind.BONUS, "100"),
    ]
    assert kinds(entries) == [(IssueKind.COST_PENDING, "ISAE4")]


def test_a_trade_with_extra_zeros_stands_out_without_any_quote() -> None:
    usual = [(n, buy(D1, "ITSA4", "100", "10.00")) for n in range(5)]
    wrong = (9, buy(D2, "PETR4", "1000000", "26.40"))

    found = value_outliers([*usual, wrong])

    assert [(key, issue.kind, issue.ticker) for key, issue in found] == [
        (9, IssueKind.VALUE_OUTLIER, "PETR4")
    ]
    issue = found[0][1]
    assert (issue.price, issue.close, issue.quantity) == (
        brl("26400000.00"),
        Decimal("1000.00"),
        Decimal(1000000),
    )


def test_big_but_plausible_trades_and_short_histories_say_nothing() -> None:
    usual = [(n, buy(D1, "ITSA4", "100", "10.00")) for n in range(5)]
    assert value_outliers([*usual, (9, buy(D2, "PETR4", "4900", "10.00"))]) == []
    assert value_outliers([*usual[:3], (9, buy(D2, "PETR4", "1000000", "10.00"))]) == []


def test_each_currency_is_compared_with_itself() -> None:
    usual = [(n, buy(D1, "ITSA4", "1", "10.00")) for n in range(5)]
    dollars = replace(
        buy(D2, "VOO", "10", "500"),
        unit_price=Money(Decimal(500), Currency.USD),
        fees=Money(Decimal(0), Currency.USD),
    )
    assert value_outliers([*usual, (9, dollars)]) == []
