"""Simulação de venda: o efeito no resultado e no imposto, sem gravar nada."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.application.sale_simulation import NOT_MAIN, SaleSimulation, simulate_sale
from carteira.application.tax import FII_DAY_TRADE, FOREIGN, TaxData
from carteira.domain.errors import InsufficientPositionError
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.rules import TaxPool

TODAY = date(2026, 12, 15)
CLASSES = {
    "ITSA4": AssetClass.ACOES,
    "PETR4": AssetClass.ACOES,
    "HGLG11": AssetClass.FIIS,
    "VOO": AssetClass.ETFS,
    "BOVA11": AssetClass.ETFS,
    "AAPL34": AssetClass.BDRS,
    "TAEE11": AssetClass.ACOES,
}


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def trade(  # noqa: PLR0917 - uma linha por lançamento
    day: date, ticker: str, side: str, quantity: str, price: str, currency: str = "BRL"
) -> Trade:
    money = Currency(currency)
    return Trade(
        trade_date=day,
        ticker=ticker,
        side=TradeSide(side),
        quantity=Decimal(quantity),
        unit_price=Money(Decimal(price), money),
        fees=Money.zero(money),
    )


def simulate(
    entries: list[Trade], sale: Trade, *, main: bool = True, losses: str = "0"
) -> SaleSimulation:
    data = TaxData(
        flagged=[(entry, False) for entry in entries],
        classes=CLASSES,
        opening_losses={pool: brl(losses if pool is TaxPool.COMMON else "0") for pool in TaxPool},
    )
    return simulate_sale(data, sale, main=main)


BUY = trade(date(2026, 1, 5), "ITSA4", "buy", "3000", "10.00")


@pytest.mark.fiscal
def test_sale_that_crosses_the_limit_taxes_the_earlier_sales_too() -> None:
    """acoes-007. Lei 11.033/2004, art. 3º, I: o limite olha as vendas do mês todo."""
    entries = [
        BUY,
        trade(date(2026, 1, 5), "PETR4", "buy", "500", "28.00"),
        trade(date(2026, 12, 2), "PETR4", "sell", "500", "30.00"),  # 15 mil, lucro 1.000
    ]

    result = simulate(entries, trade(TODAY, "ITSA4", "sell", "1000", "10.50"))

    assert result.profit == brl("500.00")
    assert result.cost_basis == brl("10000.00")
    assert result.quantity_left == Decimal(2000)
    assert result.tax is not None
    assert result.tax.stock_sales_before == brl("15000.00")
    assert result.tax.after.stock_sales == brl("25500.00")
    assert result.tax.loses_exemption is True
    assert result.tax.extra_tax == brl("225.00")  # 15% de 1.500, não de 500
    assert result.tax.after.darf == brl("223.73")  # menos o IRRF de 1,27
    assert result.net_after_tax == brl("10275.00")


@pytest.mark.fiscal
def test_sale_within_the_limit_has_no_tax() -> None:
    result = simulate([BUY], trade(TODAY, "ITSA4", "sell", "1000", "12.00"))

    assert result.tax is not None
    assert result.tax.before is None
    assert result.tax.after.stock_exempt is True
    assert result.tax.loses_exemption is False
    assert result.tax.extra_tax == brl("0")
    assert result.net_after_tax == brl("12000.00")


@pytest.mark.fiscal
def test_sale_uses_the_saved_loss() -> None:
    result = simulate([BUY], trade(TODAY, "ITSA4", "sell", "3000", "11.00"), losses="1000")

    assert result.tax is not None
    assert result.tax.loss_changes == {TaxPool.COMMON: brl("-1000.00")}
    assert result.tax.extra_tax == brl("300.00")  # 15% de (3.000 - 1.000)
    assert result.quantity_left == Decimal(0)


@pytest.mark.fiscal
def test_sale_at_a_loss_lowers_the_tax_of_the_month() -> None:
    entries = [
        BUY,
        trade(date(2026, 1, 5), "PETR4", "buy", "1000", "28.00"),
        trade(date(2026, 12, 2), "PETR4", "sell", "1000", "30.00"),
    ]

    result = simulate(entries, trade(TODAY, "ITSA4", "sell", "1000", "9.00"))

    assert result.profit == brl("-1000.00")
    assert result.tax is not None
    assert result.tax.extra_tax == brl("-150.00")
    assert result.net_after_tax == brl("9150.00")


@pytest.mark.fiscal
def test_fii_pays_with_no_exemption() -> None:
    bought = trade(date(2026, 1, 5), "HGLG11", "buy", "10", "100.00")

    result = simulate([bought], trade(TODAY, "HGLG11", "sell", "10", "110.00"))

    assert result.tax is not None
    assert result.tax.is_stock is False
    assert result.tax.extra_tax == brl("20.00")


@pytest.mark.fiscal
def test_selling_what_was_bought_today_is_day_trade() -> None:
    entries = [BUY, trade(TODAY, "ITSA4", "buy", "100", "11.00")]

    result = simulate(entries, trade(TODAY, "ITSA4", "sell", "100", "12.00"))

    assert result.day_trade is True
    assert result.profit == brl("100.00")  # contra a compra de hoje, não o preço médio
    assert result.tax is not None
    assert result.tax.extra_tax == brl("20.00")


@pytest.mark.fiscal
def test_fii_day_trade_part_stays_outside_with_the_reason() -> None:
    entries = [
        trade(date(2026, 1, 5), "HGLG11", "buy", "10", "100.00"),
        trade(TODAY, "HGLG11", "buy", "5", "100.00"),
    ]

    result = simulate(entries, trade(TODAY, "HGLG11", "sell", "10", "110.00"))

    assert result.tax is not None  # as 5 cotas que saem da posição
    assert result.tax.extra_tax == brl("10.00")
    assert result.tax_note == FII_DAY_TRADE


def test_foreign_asset_shows_the_result_and_the_reason() -> None:
    bought = trade(date(2026, 1, 5), "VOO", "buy", "2", "500.00", "USD")

    result = simulate([bought], trade(TODAY, "VOO", "sell", "1", "600.00", "USD"))

    assert result.profit == Money(Decimal(100), Currency.USD)
    assert result.tax is None
    assert result.net_after_tax is None
    assert result.tax_note == FOREIGN


def test_other_portfolios_show_only_the_result() -> None:
    result = simulate([BUY], trade(TODAY, "ITSA4", "sell", "3000", "12.00"), main=False)

    assert result.profit == brl("6000.00")
    assert result.tax is None
    assert result.tax_note == NOT_MAIN


def test_second_sale_of_the_day_counts_only_its_own_effect() -> None:
    entries = [BUY, trade(TODAY, "ITSA4", "sell", "1000", "11.00")]

    result = simulate(entries, trade(TODAY, "ITSA4", "sell", "1000", "12.00"))

    assert result.profit == brl("2000.00")


@pytest.mark.parametrize(
    "sale",
    [
        trade(TODAY, "ITSA4", "sell", "3001", "10.00"),
        trade(TODAY, "PETR4", "sell", "1", "10.00"),
    ],
)
def test_cannot_sell_more_than_the_position(sale: Trade) -> None:
    with pytest.raises(InsufficientPositionError):
        simulate([BUY], sale)


def test_a_foreign_sale_on_the_day_of_the_purchase_uses_its_cost() -> None:
    """No exterior não há day trade: a venda do dia sai da compra do dia (caso exterior-003)."""
    entries = [trade(TODAY, "VOO", "buy", "2", "500.00", "USD")]

    result = simulate(entries, trade(TODAY, "VOO", "sell", "1", "600.00", "USD"))

    assert result.profit == Money(Decimal(100), Currency.USD)
    assert (result.day_trade, result.quantity_left) == (False, Decimal(1))


@pytest.mark.fiscal
@pytest.mark.parametrize(
    ("bought_at", "day"), [("32.00", date(2026, 1, 5)), ("28.00", date(2026, 12, 2))]
)
def test_no_exemption_is_lost_when_there_was_no_exempt_profit(bought_at: str, day: date) -> None:
    """Vendas anteriores com prejuízo, ou só de day trade (nunca isento, art. 65, § 15)."""
    entries = [
        BUY,
        trade(day, "PETR4", "buy", "500", bought_at),
        trade(date(2026, 12, 2), "PETR4", "sell", "500", "30.00"),
    ]

    result = simulate(entries, trade(TODAY, "ITSA4", "sell", "1000", "10.50"))

    assert result.tax is not None
    assert result.tax.after.stock_exempt is False
    assert result.tax.loses_exemption is False


@pytest.mark.fiscal
def test_losses_of_different_groups_are_never_added() -> None:
    entries = [
        trade(date(2026, 1, 5), "ITSA4", "buy", "1000", "15.00"),
        trade(TODAY, "ITSA4", "buy", "100", "10.00"),
    ]
    data = TaxData(
        flagged=[(entry, False) for entry in entries],
        classes=CLASSES,
        opening_losses={pool: brl("500" if pool is TaxPool.DAY_TRADE else "0") for pool in TaxPool},
    )

    result = simulate_sale(data, trade(TODAY, "ITSA4", "sell", "200", "14.00"), main=True)

    assert result.tax is not None
    assert result.tax.loss_changes == {
        TaxPool.COMMON: brl("100.00"),
        TaxPool.DAY_TRADE: brl("-400.00"),
    }


@pytest.mark.fiscal
def test_second_sale_on_a_day_trade_day_follows_the_day_averages() -> None:
    """Dúvida 5: o app casa pelas médias do dia, então a 2ª venda muda o day trade da 1ª."""
    entries = [
        trade(date(2026, 1, 5), "ITSA4", "buy", "1000", "5.00"),
        trade(TODAY, "ITSA4", "buy", "100", "10.00"),
        trade(TODAY, "ITSA4", "sell", "100", "20.00"),
    ]

    result = simulate(entries, trade(TODAY, "ITSA4", "sell", "100", "12.00"))

    assert result.profit == brl("700.00")
    assert result.day_trade is True
    assert result.tax is not None
    assert result.tax.extra_tax == brl("-80.00")


@pytest.mark.fiscal
def test_statement_dates_mark_the_simulation_as_estimated() -> None:
    bought = trade(TODAY, "ITSA4", "buy", "100", "11.00")
    sale = trade(TODAY, "ITSA4", "sell", "100", "12.00")
    losses = {pool: brl("0") for pool in TaxPool}

    exact = simulate_sale(TaxData([(bought, False)], CLASSES, losses), sale, main=True)
    settled = simulate_sale(TaxData([(bought, True)], CLASSES, losses), sale, main=True)

    assert exact.tax is not None
    assert exact.tax.estimated is False
    assert settled.tax is not None
    assert settled.tax.estimated is True


@pytest.mark.fiscal
@pytest.mark.parametrize("ticker", ["BOVA11", "AAPL34"])
def test_etf_and_bdr_pay_15_percent_and_stay_out_of_the_stock_limit(ticker: str) -> None:
    bought = trade(date(2026, 1, 5), ticker, "buy", "10", "100.00")

    result = simulate([bought], trade(TODAY, ticker, "sell", "10", "110.00"))

    assert result.tax is not None
    assert result.tax.extra_tax == brl("15.00")
    assert result.tax.after.stock_sales == brl("0")
    assert result.tax.exempt is False


@pytest.mark.fiscal
def test_unit_warning_is_only_for_the_unit_being_sold() -> None:
    entries = [
        trade(date(2026, 1, 5), "TAEE11", "buy", "20", "30.00"),
        trade(date(2026, 12, 2), "TAEE11", "sell", "10", "35.00"),
        BUY,
    ]

    unit = simulate(entries, trade(TODAY, "TAEE11", "sell", "10", "35.00"))
    stock = simulate(entries, trade(TODAY, "ITSA4", "sell", "10", "11.00"))

    assert unit.tax is not None
    assert unit.tax.unit_exempt is True
    assert stock.tax is not None
    assert stock.tax.unit_exempt is False


@pytest.mark.fiscal
def test_darf_below_the_minimum_is_carried() -> None:
    bought = trade(date(2026, 1, 5), "HGLG11", "buy", "10", "100.00")

    result = simulate([bought], trade(TODAY, "HGLG11", "sell", "10", "104.00"))

    assert result.tax is not None
    assert result.tax.extra_tax == brl("8.00")
    assert result.tax.after.darf == brl("0")
    assert result.tax.after.carried_out == brl("8.00")
