"""Plano de aporte em dois níveis (sem banco): classe, depois os ativos com meta."""

from datetime import UTC, datetime
from decimal import Decimal

from carteira.application.allocation import ClassValue, PlanItem, TickerSplit, contribution_plan
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.position import Position
from carteira.domain.portfolio.valuation import value_positions

ACOES, FIIS = AssetClass.ACOES, AssetClass.FIIS


def money(amount: str, currency: Currency = Currency.BRL) -> Money:
    return Money(Decimal(amount), currency)


def quote(ticker: str, price: str, currency: Currency = Currency.BRL) -> Quote:
    return Quote(
        ticker=ticker,
        price=money(price, currency),
        day_change_pct=None,
        as_of=datetime(2026, 4, 1, 18, tzinfo=UTC),
    )


POSITIONS = [
    Position(ticker="ITSA4", quantity=Decimal(100), total_cost=money("1000")),
    Position(ticker="BBAS3", quantity=Decimal(20), total_cost=money("500")),
    Position(ticker="TAEE11", quantity=Decimal(10), total_cost=money("500")),
]
CLASSES = {"ITSA4": ACOES, "BBAS3": ACOES, "TAEE11": ACOES}
ONLY_ACOES = {ACOES: Decimal(100)}


def acoes_plan(
    split: TickerSplit, quotes: dict[str, Quote] | None = None, amount: str = "500"
) -> PlanItem:
    valued = value_positions(POSITIONS, quotes or {})
    (item,) = contribution_plan(valued, CLASSES, ONLY_ACOES, money(amount), split=split)
    return item


def test_ticker_without_target_counts_as_zero_in_the_class() -> None:
    """TAEE11 (500) não tem meta: ITSA4 60% e BBAS3 40% de 2.500 → faltam 500 e 500."""
    split = TickerSplit(
        targets={ACOES: {"ITSA4": Decimal(60), "BBAS3": Decimal(40)}}, ceilings={}, quotes={}
    )

    item = acoes_plan(split)

    assert {t.ticker: t.amount for t in item.tickers} == {
        "ITSA4": money("250.00"),
        "BBAS3": money("250.00"),
    }
    assert item.has_ticker_targets is True


def test_all_tickers_above_the_ceiling_leave_the_class_amount_undivided() -> None:
    quotes = {"ITSA4": quote("ITSA4", "12"), "BBAS3": quote("BBAS3", "30")}
    split = TickerSplit(
        targets={ACOES: {"ITSA4": Decimal(50), "BBAS3": Decimal(50)}},
        ceilings={"ITSA4": money("11"), "BBAS3": money("28")},
        quotes=quotes,
        quotes_requested=True,
    )

    item = acoes_plan(split, quotes)

    assert item.tickers == ()
    assert item.above_ceiling == ("BBAS3", "ITSA4")


def test_ticker_with_ceiling_and_no_quote_is_left_out_when_quotes_were_asked() -> None:
    quotes = {"ITSA4": quote("ITSA4", "12")}
    split = TickerSplit(
        targets={ACOES: {"ITSA4": Decimal(50), "BBAS3": Decimal(50)}},
        ceilings={"BBAS3": money("28")},
        quotes=quotes,
        quotes_requested=True,
    )

    item = acoes_plan(split, quotes)

    assert [t.ticker for t in item.tickers] == ["ITSA4"]
    assert item.unpriced == ("BBAS3",)
    assert (item.tickers[0].price, item.tickers[0].quantity) == (money("12"), Decimal(41))


def test_without_quotes_the_ceiling_is_not_considered() -> None:
    split = TickerSplit(
        targets={ACOES: {"ITSA4": Decimal(50), "BBAS3": Decimal(50)}},
        ceilings={"BBAS3": money("28")},
        quotes={},
    )

    item = acoes_plan(split)

    assert {t.ticker for t in item.tickers} == {"ITSA4", "BBAS3"}
    assert item.unpriced == ()
    assert all(t.quantity is None for t in item.tickers)


def test_suspiciously_tiny_price_is_treated_as_no_quote() -> None:
    quotes = {"ITSA4": quote("ITSA4", "0.000000001")}
    split = TickerSplit(targets={ACOES: {"ITSA4": Decimal(100)}}, ceilings={}, quotes=quotes)

    (ticker,) = acoes_plan(split, quotes).tickers

    assert (ticker.price, ticker.quantity) == (None, None)


def test_targets_all_at_zero_split_nothing() -> None:
    split = TickerSplit(targets={ACOES: {"ITSA4": Decimal(0)}}, ceilings={}, quotes={})

    item = acoes_plan(split)

    assert (item.tickers, item.above_ceiling, item.unpriced) == ((), (), ())


def test_dollar_plan_has_no_whole_share_suggestion() -> None:
    voo = Position(ticker="VOO", quantity=Decimal(1), total_cost=money("500", Currency.USD))
    quotes = {"VOO": quote("VOO", "600", Currency.USD)}
    valued = value_positions([voo], quotes)
    etfs = AssetClass.ETFS_EXTERIOR
    split = TickerSplit(targets={etfs: {"VOO": Decimal(100)}}, ceilings={}, quotes=quotes)

    (item,) = contribution_plan(
        valued, {"VOO": etfs}, {etfs: Decimal(100)}, money("100", Currency.USD), split=split
    )

    assert (item.tickers[0].amount, item.tickers[0].quantity) == (
        money("100.00", Currency.USD),
        None,
    )


def test_holdings_tracked_by_value_count_only_at_the_class_level() -> None:
    """Fundo acompanhado pelo valor na classe de FIIs: entra no 1º nível, não nos ativos."""
    fii = Position(ticker="MXRF11", quantity=Decimal(100), total_cost=money("1000"))
    fund = ClassValue(Currency.BRL, FIIS, money("1000"), money("1000"))
    split = TickerSplit(targets={FIIS: {"MXRF11": Decimal(100)}}, ceilings={}, quotes={})

    (item,) = contribution_plan(
        value_positions([fii], {}),
        {"MXRF11": FIIS},
        {FIIS: Decimal(100)},
        money("300"),
        [fund],
        split,
    )

    assert item.current_value == money("2000")
    assert [(t.ticker, t.amount, t.current_value) for t in item.tickers] == [
        ("MXRF11", money("300.00"), money("1000"))
    ]
