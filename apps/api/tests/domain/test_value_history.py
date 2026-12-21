"""Série do valor da carteira no tempo: ledger + fechamentos públicos, recalculada."""

from datetime import date
from decimal import Decimal

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.value_history import (
    ValuePoint,
    daily_start,
    series_points,
    value_series,
)

BRL = Currency.BRL


def brl(amount: str) -> Money:
    return Money(Decimal(amount), BRL)


def trade(day: date, ticker: str, side: TradeSide, quantity: str, price: str) -> Trade:
    return Trade(
        trade_date=day,
        ticker=ticker,
        side=side,
        quantity=Decimal(quantity),
        unit_price=brl(price),
        fees=brl("0"),
    )


def closes(**series: dict[date, str]) -> dict[str, dict[date, Decimal]]:
    return {ticker: {day: Decimal(v) for day, v in days.items()} for ticker, days in series.items()}


JAN, FEB, MAR = date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31)


def test_points_are_every_weekday_until_today() -> None:
    """Um ponto por dia útil (o fim de semana não tem pregão) e, por último, hoje."""
    assert series_points(date(2026, 3, 2), date(2026, 3, 9)) == [
        date(2026, 3, 2),
        date(2026, 3, 3),
        date(2026, 3, 4),
        date(2026, 3, 5),
        date(2026, 3, 6),
        date(2026, 3, 9),
    ]


def test_today_on_a_weekend_is_still_the_last_point() -> None:
    assert series_points(date(2026, 3, 5), date(2026, 3, 7))[-2:] == [
        date(2026, 3, 6),
        date(2026, 3, 7),
    ]


def test_older_than_five_years_is_one_point_per_week() -> None:
    today = date(2026, 3, 9)

    points = series_points(date(2019, 1, 1), today)

    daily_start = date(2021, 3, 9)
    weekly = [p for p in points if p < daily_start]
    daily = [p for p in points[:-1] if p >= daily_start]
    assert all(p.weekday() == 4 for p in weekly)  # sextas
    assert weekly[0] == date(2019, 1, 4)
    assert all(p.weekday() < 5 for p in daily)
    assert len(daily) == len(set(daily))
    assert points[-1] == today


def test_a_first_trade_today_gives_only_today() -> None:
    assert series_points(date(2026, 3, 9), date(2026, 3, 9)) == [date(2026, 3, 9)]


def test_series_values_each_point_with_the_last_close_and_the_cost_then() -> None:
    entries = [
        trade(date(2026, 1, 10), "ITSA4", TradeSide.BUY, "100", "10"),
        trade(date(2026, 3, 5), "ITSA4", TradeSide.SELL, "50", "12"),
    ]
    prices = closes(
        ITSA4={date(2026, 1, 30): "11", date(2026, 2, 27): "9", date(2026, 3, 31): "12"}
    )

    series = value_series(entries, prices, [JAN, FEB, MAR], currency=BRL)

    assert series == [
        ValuePoint(JAN, BRL, brl("1000"), brl("1100"), brl("0"), 0, brl("1000"), Decimal(100)),
        ValuePoint(FEB, BRL, brl("1000"), brl("900"), brl("0"), 0, brl("1000"), Decimal(100)),
        # Vendeu 50 a 12: o aplicado cai pelo custo (500); o dinheiro novo, pelo que voltou.
        ValuePoint(MAR, BRL, brl("500"), brl("600"), brl("0"), 0, brl("400"), Decimal(50)),
    ]


def test_close_older_than_ten_days_does_not_count_and_the_cost_is_used() -> None:
    entries = [trade(date(2026, 1, 5), "ITSA4", TradeSide.BUY, "100", "10")]
    ten_days = closes(ITSA4={date(2026, 1, 21): "11"})
    eleven_days = closes(ITSA4={date(2026, 1, 20): "11"})

    assert value_series(entries, ten_days, [JAN], currency=BRL)[0].market_value == brl("1100")
    stale = value_series(entries, eleven_days, [JAN], currency=BRL)[0]
    assert (stale.market_value, stale.without_price) == (brl("1000"), 1)


def test_for_returns_the_last_close_holds_however_old() -> None:
    """Rentabilidade (ADR 0015): cair para o custo e voltar criaria uma queda falsa."""
    entries = [trade(date(2026, 1, 5), "ITSA4", TradeSide.BUY, "100", "10")]
    old = closes(ITSA4={date(2026, 1, 5): "50"})

    [point] = value_series(entries, old, [JAN], currency=BRL, max_stale_days=None)

    assert (point.market_value, point.without_price) == (brl("5000"), 0)


def test_split_in_the_middle_keeps_the_value_with_unadjusted_closes() -> None:
    entries = [
        trade(date(2026, 1, 5), "ITSA4", TradeSide.BUY, "100", "20"),
        CorporateEvent(
            event_date=date(2026, 2, 10),
            ticker="ITSA4",
            kind=CorporateEventKind.SPLIT,
            quantity=Decimal(100),
            currency=BRL,
        ),
    ]
    prices = closes(ITSA4={date(2026, 1, 30): "20", date(2026, 2, 27): "10"})

    series = value_series(entries, prices, [JAN, FEB], currency=BRL)

    assert [p.market_value for p in series] == [brl("2000"), brl("2000")]


def test_selling_everything_and_buying_again_counts_nothing_in_between() -> None:
    entries = [
        trade(date(2026, 1, 5), "ITSA4", TradeSide.BUY, "10", "10"),
        trade(date(2026, 1, 20), "ITSA4", TradeSide.SELL, "10", "11"),
        trade(date(2026, 3, 2), "ITSA4", TradeSide.BUY, "10", "12"),
    ]
    prices = closes(ITSA4={date(2026, 1, 30): "11", date(2026, 2, 27): "11", MAR: "12"})

    series = value_series(entries, prices, [JAN, FEB, MAR], currency=BRL)

    assert [p.market_value for p in series] == [brl("0"), brl("0"), brl("120")]


def test_filter_by_asset_and_accumulated_income_by_date() -> None:
    entries = [
        trade(date(2026, 1, 5), "ITSA4", TradeSide.BUY, "10", "10"),
        trade(date(2026, 1, 6), "MXRF11", TradeSide.BUY, "10", "10"),
    ]
    income = [
        IncomeEvent(
            pay_date=date(2026, 1, 15), ticker="ITSA4", kind=IncomeKind.DIVIDEND, amount=brl("5")
        ),
        IncomeEvent(
            pay_date=date(2026, 2, 15), ticker="ITSA4", kind=IncomeKind.JCP, amount=brl("3")
        ),
        IncomeEvent(
            pay_date=date(2026, 2, 15), ticker="MXRF11", kind=IncomeKind.FII_INCOME, amount=brl("9")
        ),
    ]
    prices = closes(ITSA4={JAN: "10", FEB: "10"}, MXRF11={JAN: "10", FEB: "10"})

    series = value_series(
        entries, prices, [JAN, FEB], currency=BRL, include=lambda t: t == "ITSA4", income=income
    )

    assert [(p.invested, p.income) for p in series] == [
        (brl("100"), brl("5")),
        (brl("100"), brl("8")),
    ]


def test_other_currency_is_left_out() -> None:
    entries = [
        trade(date(2026, 1, 5), "ITSA4", TradeSide.BUY, "10", "10"),
        Trade(
            trade_date=date(2026, 1, 6),
            ticker="VOO",
            side=TradeSide.BUY,
            quantity=Decimal(1),
            unit_price=Money(Decimal(500), Currency.USD),
            fees=Money(Decimal(0), Currency.USD),
        ),
    ]

    (point,) = value_series(
        entries, closes(ITSA4={JAN: "10"}, VOO={JAN: "600"}), [JAN], currency=BRL
    )

    assert (point.invested, point.market_value) == (brl("100"), brl("100"))


def test_live_price_is_used_only_on_the_last_point() -> None:
    entries = [trade(date(2026, 1, 5), "ITSA4", TradeSide.BUY, "10", "10")]
    today = date(2026, 2, 3)

    series = value_series(
        entries,
        closes(ITSA4={JAN: "11"}),
        [JAN, today],
        currency=BRL,
        live={"ITSA4": brl("13")},
    )

    assert [p.market_value for p in series] == [brl("110"), brl("130")]


def test_empty_ledger_has_no_points() -> None:
    assert value_series([], {}, [], currency=BRL) == []


def test_two_income_payments_on_the_same_day_add_up() -> None:
    entries = [trade(date(2026, 1, 5), "ITSA4", TradeSide.BUY, "10", "10")]
    income = [
        IncomeEvent(
            pay_date=date(2026, 1, 15), ticker="ITSA4", kind=IncomeKind.DIVIDEND, amount=brl("5")
        ),
        IncomeEvent(
            pay_date=date(2026, 1, 15), ticker="ITSA4", kind=IncomeKind.JCP, amount=brl("3")
        ),
    ]

    (point,) = value_series(entries, closes(ITSA4={JAN: "10"}), [JAN], currency=BRL, income=income)

    assert point.income == brl("8")


def point(invested: str, market: str) -> ValuePoint:
    zero = Money(Decimal(0), BRL)
    return ValuePoint(
        date(2026, 3, 31), BRL, Money(Decimal(invested), BRL), Money(Decimal(market), BRL), zero, 0
    )


def test_gain_is_market_minus_invested_and_can_be_a_loss() -> None:
    loss = point("1000.00", "800.00")

    assert loss.gain == Money(Decimal("-200.00"), BRL)
    assert loss.gain_pct == Decimal(-20)


def test_gain_pct_needs_something_invested() -> None:
    assert point("0", "0").gain_pct is None
    assert point("400.00", "500.00").gain_pct == Decimal(25)


def test_the_daily_part_starts_five_years_before_today() -> None:
    assert daily_start(date(2026, 3, 9)) == date(2021, 3, 9)
    assert daily_start(date(2024, 2, 29)) == date(2019, 2, 28)  # 29/02 vira 28/02


def test_the_boundary_day_is_already_daily() -> None:
    """O dia exato de 5 anos atrás (uma terça) já entra na parte diária."""
    points = series_points(date(2021, 3, 1), date(2026, 3, 9))

    assert date(2021, 3, 9) in points  # terça na fronteira
    assert date(2021, 3, 8) not in points  # segunda antes dela: parte semanal
    assert date(2021, 3, 5) in points  # a sexta da parte semanal


def test_new_money_counts_buys_with_fees_minus_what_sales_returned() -> None:
    entries = [
        Trade(
            trade_date=date(2026, 1, 10),
            ticker="ITSA4",
            side=TradeSide.BUY,
            quantity=Decimal(100),
            unit_price=brl("10"),
            fees=brl("1.50"),
        ),
        trade(date(2026, 1, 12), "VOO", TradeSide.BUY, "1", "500"),  # outra classe na série
        CorporateEvent(
            event_date=date(2026, 2, 2),
            ticker="ITSA4",
            kind=CorporateEventKind.BONUS,
            quantity=Decimal(10),
            currency=BRL,
            unit_cost=brl("5"),
        ),
        CorporateEvent(
            event_date=date(2026, 2, 3),
            ticker="ITSA4",
            kind=CorporateEventKind.SUBSCRIPTION,
            quantity=Decimal(10),
            currency=BRL,
            unit_cost=brl("8"),
        ),
    ]

    series = value_series(
        entries, {}, [JAN, FEB], currency=BRL, include=lambda ticker: ticker == "ITSA4"
    )

    # Compra com custos (1.001,50); a bonificação não sai do bolso; a subscrição sai (80).
    assert [p.contributed for p in series] == [brl("1001.50"), brl("1081.50")]
