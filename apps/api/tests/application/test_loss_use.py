"""Prejuízo que pode ser usado (caso acoes-008): cada posição no negativo, sozinha."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.application.loss_use import losing_positions, pool_of
from carteira.application.tax import TaxData
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.rules import TaxPool

TODAY = date(2026, 12, 15)
BOUGHT = date(2026, 1, 5)
CLASSES = {
    "ITSA4": AssetClass.ACOES,
    "PETR4": AssetClass.ACOES,
    "HGLG11": AssetClass.FIIS,
    "VOO": AssetClass.ETFS,
    "BTC": AssetClass.CRIPTO,
}


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def trade(ticker: str, side: str, quantity: str, price: str, day: date = BOUGHT) -> Trade:
    currency = Currency.USD if ticker == "VOO" else Currency.BRL
    return Trade(
        trade_date=day,
        ticker=ticker,
        side=TradeSide(side),
        quantity=Decimal(quantity),
        unit_price=Money(Decimal(price), currency),
        fees=Money.zero(currency),
    )


def data(*entries: Trade) -> TaxData:
    return TaxData(
        flagged=[(entry, False) for entry in entries],
        classes=CLASSES,
        opening_losses={pool: brl("0") for pool in TaxPool},
    )


@pytest.mark.fiscal
def test_the_loss_lowers_the_tax_of_the_month() -> None:
    """acoes-008, conta 1: o mês já paga imposto, e o prejuízo abate do lucro."""
    mine = data(
        trade("ITSA4", "buy", "1000", "10.00"),
        trade("PETR4", "buy", "1000", "28.00"),
        trade("PETR4", "sell", "1000", "30.00", date(2026, 12, 2)),
    )

    [found] = losing_positions(mine, {"ITSA4": brl("9.50")}, TODAY)

    assert found.profit == brl("-500.00")
    assert found.tax is not None
    assert found.tax.extra_tax == brl("-75.00")  # 15% de 500
    assert found.tax.loss_changes == {}


@pytest.mark.fiscal
def test_selling_at_a_loss_can_raise_the_tax() -> None:
    """acoes-008, conta 2: a venda passa do limite, e o lucro isento passa a pagar."""
    mine = data(
        trade("ITSA4", "buy", "1000", "10.00"),
        trade("PETR4", "buy", "500", "28.00"),
        trade("PETR4", "sell", "500", "30.00", date(2026, 12, 2)),
    )

    [found] = losing_positions(mine, {"ITSA4": brl("9.50")}, TODAY)

    assert found.tax is not None
    assert found.tax.loses_exemption is True
    assert found.tax.extra_tax == brl("75.00")  # 15% de (1.000 - 500)


@pytest.mark.fiscal
def test_without_gains_the_loss_is_carried_in_its_own_group() -> None:
    """acoes-008, conta 3: sem lucro no mês, o prejuízo fica para depois, no grupo dele."""
    mine = data(trade("HGLG11", "buy", "10", "100.00"), trade("ITSA4", "buy", "100", "10.00"))

    fii, stock = losing_positions(mine, {"ITSA4": brl("9.00"), "HGLG11": brl("80.00")}, TODAY)

    assert [fii.trade.ticker, stock.trade.ticker] == ["HGLG11", "ITSA4"]  # a maior perda antes
    assert fii.tax is not None
    assert stock.tax is not None
    assert fii.tax.loss_changes == {TaxPool.FII: brl("200.00")}
    assert stock.tax.loss_changes == {TaxPool.COMMON: brl("100.00")}
    assert pool_of(mine, "HGLG11") is TaxPool.FII


def test_leaves_out_what_is_not_a_loss_or_has_no_monthly_tax() -> None:
    mine = data(
        trade("ITSA4", "buy", "100", "10.00"),
        trade("VOO", "buy", "1", "500.00"),
        trade("BTC", "buy", "1", "500.00"),
    )
    prices = {name: brl("10.00") for name in ("ITSA4", "VOO", "BTC", "VALE3")}

    assert losing_positions(mine, prices, TODAY) == []
