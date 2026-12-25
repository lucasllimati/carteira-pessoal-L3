"""Números por posição (sem banco): proventos pagos, Bazin, variação do dia e metas."""

from datetime import UTC, date, datetime
from decimal import Decimal

from carteira.application.position_metrics import (
    MetricsInput,
    effective_targets,
    months_held,
    position_metrics,
)
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.position import Position
from carteira.domain.portfolio.valuation import ValuedPosition, value_positions

TODAY = date(2026, 4, 2)
ACOES = AssetClass.ACOES


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def position(ticker: str, quantity: str, cost: str) -> Position:
    return Position(ticker=ticker, quantity=Decimal(quantity), total_cost=brl(cost))


def quote(ticker: str, price: str, change: str | None = None) -> Quote:
    return Quote(
        ticker=ticker,
        price=brl(price),
        day_change_pct=None if change is None else Decimal(change),
        as_of=datetime(2026, 4, 1, 18, tzinfo=UTC),
    )


def income(day: date, amount: str, kind: IncomeKind = IncomeKind.DIVIDEND) -> IncomeEvent:
    return IncomeEvent(
        pay_date=day, ticker="ITSA4", kind=kind, amount=brl(amount), quantity=Decimal(100)
    )


def valued(*quotes: Quote) -> list[ValuedPosition]:
    positions = [position("ITSA4", "100", "1000"), position("BBAS3", "20", "500")]
    return value_positions(positions, {q.ticker: q for q in quotes})


CLASSES = {"ITSA4": ACOES, "BBAS3": ACOES}


def test_income_paid_after_today_is_not_received_yet() -> None:
    events = (income(date(2026, 3, 1), "30.00"), income(date(2026, 5, 1), "40.00"))
    extra = MetricsInput(income_events=events, today=TODAY)

    itsa = position_metrics(valued(quote("ITSA4", "12")), CLASSES, extra)["ITSA4"]

    assert itsa.income == brl("30.00")
    assert itsa.total_return == brl("230.00")


def test_bazin_uses_the_rolling_twelve_months_up_to_today() -> None:
    """De 03/04/2025 a 02/04/2026: o pagamento de 15/04/2025 entra; o de 15/03/2025, não."""
    events = (
        income(date(2025, 3, 15), "50.00"),
        income(date(2025, 4, 15), "30.00"),
        income(date(2026, 3, 15), "30.00", IncomeKind.JCP),
        income(date(2026, 2, 1), "99.00", IncomeKind.OTHER),
    )
    extra = MetricsInput(income_events=events, today=TODAY)

    itsa = position_metrics(valued(), CLASSES, extra)["ITSA4"]

    assert itsa.bazin_ceiling == brl("10")  # (0,30 + 0,30) / 6%
    assert itsa.recurring_per_share == Decimal("0.60")


def trade(day: date, quantity: str, side: TradeSide = TradeSide.BUY) -> Trade:
    return Trade(
        trade_date=day,
        ticker="ITSA4",
        side=side,
        quantity=Decimal(quantity),
        unit_price=brl("10"),
        fees=brl("0"),
    )


def test_months_held_counts_whole_months_and_stops_at_twelve() -> None:
    recent = [trade(date(2026, 1, 20), "100")]
    old = [trade(date(2020, 1, 20), "100")]

    assert months_held(recent, ["ITSA4"], TODAY) == {"ITSA4": 2}
    assert months_held(old, ["ITSA4"], TODAY) == {"ITSA4": 12}
    assert months_held([trade(TODAY, "100")], ["ITSA4"], TODAY) == {"ITSA4": 0}


def test_months_held_starts_again_after_selling_everything() -> None:
    entries = [
        trade(date(2020, 1, 20), "100"),
        trade(date(2025, 10, 10), "100", TradeSide.SELL),
        trade(date(2026, 1, 20), "50"),
    ]

    assert months_held(entries, ["ITSA4"], TODAY) == {"ITSA4": 2}


def test_without_today_there_is_no_bazin_suggestion() -> None:
    extra = MetricsInput(income_events=(income(date(2026, 3, 1), "30.00"),))

    assert position_metrics(valued(), CLASSES, extra)["ITSA4"].bazin_ceiling is None


def test_day_change_in_money_comes_from_the_percentage() -> None:
    metrics = position_metrics(valued(quote("ITSA4", "10.10", "1")), CLASSES, MetricsInput())

    assert metrics["ITSA4"].day_change == brl("10")  # 1.010 x 1 / 101


def test_suspicious_day_change_has_no_value_in_money() -> None:
    metrics = position_metrics(valued(quote("ITSA4", "10", "-99.5")), CLASSES, MetricsInput())

    assert metrics["ITSA4"].day_change is None


def test_ceiling_in_another_currency_is_ignored() -> None:
    extra = MetricsInput(ceilings={"ITSA4": Money(Decimal(15), Currency.USD)})

    itsa = position_metrics(valued(quote("ITSA4", "12")), CLASSES, extra)["ITSA4"]

    assert (itsa.ceiling, itsa.ceiling_gap_pct) == (None, None)


def test_targets_that_no_longer_add_up_count_in_proportion_like_the_plan() -> None:
    """BBAS3 saiu de Ações com 40%: ITSA4 (60%) passa a valer 100% da classe."""
    extra = MetricsInput(targets={(Currency.BRL, ACOES): {"ITSA4": Decimal(60)}})

    metrics = position_metrics(valued(), CLASSES, extra)

    assert metrics["ITSA4"].target_pct == Decimal(100)
    assert metrics["ITSA4"].target_gap == brl("500")  # 1.500 da classe - 1.000
    assert metrics["BBAS3"].target_pct is None


def test_effective_targets_keep_targets_that_add_up() -> None:
    assert effective_targets({"A": Decimal(60), "B": Decimal(40)}) == {
        "A": Decimal(60),
        "B": Decimal(40),
    }
    assert effective_targets({"A": Decimal(0)}) == {"A": Decimal(0)}
