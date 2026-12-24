import json
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

from carteira.adapters.market_data.yahoo_history import parse_closes
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Split, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.issues import (
    Issue,
    IssueKind,
    fingerprint,
    position_issues,
    price_outliers,
    sale_shortfalls,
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


def test_a_price_far_from_the_close_is_an_outlier() -> None:
    trades = [("a", buy(D1, "ITSA4", "100", "100.00")), ("b", buy(D2, "ITSA4", "100", "10.40"))]
    closes = {"ITSA4": {D1: Decimal("10.00"), D2: Decimal("10.00")}}
    found = price_outliers(trades, closes)
    assert [(key, issue.kind, issue.deviation) for key, issue in found] == [
        ("a", IssueKind.PRICE_OUTLIER, Decimal("900.00"))
    ]
    assert found[0][1].close == Decimal("10.00")


def test_the_price_before_a_split_is_compared_with_the_close_of_that_day() -> None:
    # Comprou a 100 antes de um desdobro 1:2. O histórico já é gravado sem o ajuste: 100.
    body = json.dumps(
        {
            "chart": {
                "result": [
                    {
                        "meta": {"currency": "BRL", "gmtoffset": 0},
                        "timestamp": [_noon(D1), _noon(D3)],
                        "indicators": {"quote": [{"close": [50, 50]}]},
                        "events": {
                            "splits": {"1": {"date": _noon(D2), "numerator": 2, "denominator": 1}}
                        },
                    }
                ]
            }
        }
    ).encode()
    closes = {"WEGE3": parse_closes(body, Currency.BRL, D1, D4)}
    assert closes["WEGE3"] == {D1: Decimal(100), D3: Decimal(50)}
    right = [("a", buy(D1, "WEGE3", "100", "100.00"))]
    assert price_outliers(right, closes) == []
    # O preço já ajustado (50) está errado para aquele dia: a quantidade é a da época.
    wrong = [("a", buy(D1, "WEGE3", "100", "50.00"))]
    assert [issue.deviation for _, issue in price_outliers(wrong, closes)] == [Decimal("-50.00")]


def _noon(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, 12, tzinfo=UTC).timestamp())


def test_without_a_close_nothing_is_said() -> None:
    trades = [("a", buy(D1, "ITSA4", "100", "100.00"))]
    assert price_outliers(trades, {}) == []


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


def sell(day: date, ticker: str, quantity: str, price: str, *, accepted: bool = False) -> Trade:
    return replace(
        buy(day, ticker, quantity, price), side=TradeSide.SELL, accepts_shortfall=accepted
    )


def test_an_accepted_sale_larger_than_the_position_is_an_issue_until_it_closes() -> None:
    first, sale = buy(D1, "ITSA4", "100", "10.00"), sell(D3, "ITSA4", "130", "12", accepted=True)
    other = buy(D1, "PETR4", "10", "30.00")

    [(key, issue)] = sale_shortfalls([("a", first), ("b", other), ("c", sale)], [])

    assert key == "c"
    assert (issue.kind, issue.ticker, issue.trade_date) == (IssueKind.SALE_SHORTFALL, "ITSA4", D3)
    assert (issue.quantity, issue.held, issue.price) == (Decimal(130), Decimal(100), brl("12"))
    # A bonificação ou a compra que faltava entrou: some.
    bonus = event(D2, "ITSA4", CorporateEventKind.BONUS, "30")
    assert sale_shortfalls([("a", first), ("c", sale)], [bonus]) == []
    late = [("a", first), ("b", buy(D2, "ITSA4", "30", "11")), ("c", sale)]
    assert sale_shortfalls(late, []) == []


def test_sales_that_close_are_never_an_issue() -> None:
    entries = [("a", buy(D1, "ITSA4", "100", "10.00")), ("b", sell(D2, "ITSA4", "100", "12.00"))]
    assert sale_shortfalls(entries, []) == []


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


def test_the_fingerprint_follows_the_trade_not_the_quote() -> None:
    """A confirmação vale enquanto o lançamento não muda; o fechamento do cache não conta."""
    base = Issue(
        IssueKind.PRICE_OUTLIER,
        "AESB3",
        trade_date=date(2024, 9, 13),
        price=brl("11.60"),
        close=Decimal("11.47"),
        deviation=Decimal("1.1"),
    )

    assert fingerprint(base) == "price_outlier|AESB3|2024-09-13|11.6||||"
    assert fingerprint(replace(base, close=Decimal(5))) == fingerprint(base)
    assert fingerprint(replace(base, price=brl("11.61"))) != fingerprint(base)
