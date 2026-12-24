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


# Sem cotação o valor é o custo: ITSA4 1.000 (50%), BBAS3 500 (25%), TAEE11 500 (25%) de 2.000.
def limited(limit: str | None) -> TickerSplit:
    return TickerSplit(
        targets={ACOES: {"ITSA4": Decimal(50), "BBAS3": Decimal(50)}},
        ceilings={},
        quotes={},
        asset_limit=None if limit is None else Decimal(limit),
    )


def test_ticker_over_the_asset_limit_is_left_out_and_reported() -> None:
    item = acoes_plan(limited("40"))

    assert [t.ticker for t in item.tickers] == ["BBAS3"]
    assert item.tickers[0].amount == money("500.00")  # a classe toda cai no único elegível
    assert item.over_asset_limit == ("ITSA4",)


def test_without_an_asset_limit_nothing_is_left_out() -> None:
    item = acoes_plan(limited(None))

    assert {t.ticker for t in item.tickers} == {"ITSA4", "BBAS3"}
    assert item.over_asset_limit == ()


def test_weight_exactly_at_the_asset_limit_is_not_over() -> None:
    """Passou = peso maior que o limite (a mesma regra da tela, que usa `>`)."""
    item = acoes_plan(limited("50"))

    assert item.over_asset_limit == ()
    assert {t.ticker for t in item.tickers} == {"ITSA4", "BBAS3"}


def test_all_tickers_over_the_asset_limit_leave_the_class_amount_undivided() -> None:
    item = acoes_plan(limited("20"))

    assert item.tickers == ()
    assert item.over_asset_limit == ("BBAS3", "ITSA4")


def test_ticker_without_a_position_has_weight_zero_and_is_never_over() -> None:
    split = TickerSplit(
        targets={ACOES: {"ITSA4": Decimal(50), "NEWW3": Decimal(50)}},
        ceilings={},
        quotes={},
        asset_limit=Decimal(1),
    )

    item = acoes_plan(split)

    assert item.over_asset_limit == ("ITSA4",)
    assert [t.ticker for t in item.tickers] == ["NEWW3"]


def test_asset_limit_weights_use_the_market_value_not_the_cost() -> None:
    """BBAS3 vale 3.000 no mercado (67% de 4.500): passa de 40%, ainda que custe só 500."""
    quotes = {"BBAS3": quote("BBAS3", "150")}  # 20 cotas a 150 = 3.000; ITSA4 e TAEE11 a custo
    split = TickerSplit(
        targets={ACOES: {"ITSA4": Decimal(50), "BBAS3": Decimal(50)}},
        ceilings={},
        quotes=quotes,
        asset_limit=Decimal(40),
    )

    item = acoes_plan(split, quotes)

    assert item.over_asset_limit == ("BBAS3",)
    assert [t.ticker for t in item.tickers] == ["ITSA4"]


def test_weights_do_not_mix_currencies() -> None:
    """Um ativo em dólar não muda o peso dos ativos em reais (cada moeda soma 100%)."""
    voo = Position(ticker="VOO", quantity=Decimal(100), total_cost=money("90000", Currency.USD))
    valued = value_positions([*POSITIONS, voo], {})
    classes = {**CLASSES, "VOO": AssetClass.ETFS_EXTERIOR}
    split = limited("40")

    (item,) = contribution_plan(valued, classes, ONLY_ACOES, money("500"), split=split)

    assert item.over_asset_limit == ("ITSA4",)


def test_a_ticker_can_be_over_the_ceiling_and_over_the_limit_at_once() -> None:
    quotes = {"ITSA4": quote("ITSA4", "12")}
    split = TickerSplit(
        targets={ACOES: {"ITSA4": Decimal(50), "BBAS3": Decimal(50)}},
        ceilings={"ITSA4": money("11")},
        quotes=quotes,
        quotes_requested=True,
        asset_limit=Decimal(40),
    )

    item = acoes_plan(split, quotes)

    assert item.above_ceiling == ("ITSA4",)
    assert item.over_asset_limit == ("ITSA4",)
    assert [t.ticker for t in item.tickers] == ["BBAS3"]


def test_the_asset_limit_looks_at_the_whole_portfolio_with_fixed_income() -> None:
    """Sozinha na bolsa ITSA4 passa de 40%; com 5.000 em renda fixa, não passa mais."""
    fixed = ClassValue(Currency.BRL, AssetClass.RENDA_FIXA, money("5000"), money("5000"))
    valued = value_positions(POSITIONS, {})

    (item,) = contribution_plan(
        valued, CLASSES, ONLY_ACOES, money("500"), extra=[fixed], split=limited("40")
    )

    assert item.over_asset_limit == ()
