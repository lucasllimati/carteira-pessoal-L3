"""Aportes por mês e valor aplicado (custo das posições abertas) ao longo do tempo."""

from datetime import date
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Split, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.history import monthly_history
from carteira.domain.portfolio.position import build_portfolio, replay


def money(amount: str, currency: Currency = Currency.BRL) -> Money:
    return Money(Decimal(amount), currency)


def trade(
    day: date,
    ticker: str,
    side: TradeSide,
    quantity: str,
    price: str,
    *,
    fees: str = "0",
    currency: Currency = Currency.BRL,
) -> Trade:
    return Trade(
        day, ticker, side, Decimal(quantity), money(price, currency), money(fees, currency)
    )


BUY, SELL = TradeSide.BUY, TradeSide.SELL


def test_month_flows_and_invested_value() -> None:
    entries = [
        trade(date(2026, 1, 10), "ITSA4", BUY, "100", "10", fees="5"),
        trade(date(2026, 3, 5), "ITSA4", SELL, "50", "12", fees="1"),
        trade(date(2026, 3, 20), "MXRF11", BUY, "10", "10"),
    ]

    history = monthly_history(entries)

    assert [(h.month, h.bought, h.sold, h.invested) for h in history] == [
        (YearMonth(2026, 1), money("1005"), money("0"), money("1005")),
        (YearMonth(2026, 2), money("0"), money("0"), money("1005")),
        (YearMonth(2026, 3), money("100"), money("599"), money("602.5")),
    ]


def test_history_extends_to_the_requested_month() -> None:
    history = monthly_history(
        [trade(date(2026, 1, 10), "ITSA4", BUY, "1", "10")], until=YearMonth(2026, 3)
    )

    assert [h.month for h in history] == [YearMonth(2026, m) for m in (1, 2, 3)]
    assert history[-1].invested == money("10")


def test_currencies_are_kept_apart() -> None:
    history = monthly_history(
        [
            trade(date(2026, 1, 10), "ITSA4", BUY, "1", "10"),
            trade(date(2026, 1, 11), "VOO", BUY, "1", "500", currency=Currency.USD),
        ]
    )

    assert {(h.currency, h.invested) for h in history} == {
        (Currency.BRL, money("10")),
        (Currency.USD, money("500", Currency.USD)),
    }


def test_splits_keep_cost_and_later_sales_use_the_new_quantity() -> None:
    history = monthly_history(
        [
            trade(date(2026, 1, 10), "ITSA4", BUY, "10", "10"),
            Split(date(2026, 2, 1), "ITSA4", 1, 2),  # 10 viram 20, custo segue 100
            trade(date(2026, 3, 10), "ITSA4", SELL, "5", "8"),  # baixa 5/20 do custo
        ]
    )

    assert [h.invested for h in history] == [money("100"), money("100"), money("75")]


def test_empty_ledger_has_no_history() -> None:
    assert monthly_history([]) == []


def test_replay_matches_build_portfolio_sales() -> None:
    entries = [
        trade(date(2026, 1, 10), "ITSA4", BUY, "100", "10"),
        trade(date(2026, 2, 10), "ITSA4", SELL, "40", "11"),
    ]

    sales = [step.sale for step in replay(entries) if step.sale is not None]

    assert sales == list(build_portfolio(entries).realized)


def test_subscription_is_a_contribution_and_bonus_only_raises_the_invested_value() -> None:
    history = monthly_history(
        [
            trade(date(2026, 1, 10), "ITSA4", BUY, "100", "10"),
            CorporateEvent(
                date(2026, 2, 3),
                "ITSA4",
                CorporateEventKind.BONUS,
                Decimal("10"),
                Currency.BRL,
                money("2"),
            ),
            CorporateEvent(
                date(2026, 2, 20),
                "XPML11",
                CorporateEventKind.SUBSCRIPTION,
                Decimal("3"),
                Currency.BRL,
                money("100"),
            ),
        ]
    )

    february = history[1]
    assert february.bought == money("300")  # só a subscrição saiu do bolso
    assert february.invested == money("1320")
