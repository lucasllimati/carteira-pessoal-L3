"""Day trade na apuração mensal: grupo próprio (20%), IRRF de 1% e limite de R$ 20 mil.

Casos em `docs/fiscal/casos/daytrade-*.md` (fontes: IN RFB 1.585/2015, art. 65;
Perguntão 2026, perguntas 705 a 715 e 730).
"""

from datetime import date
from decimal import Decimal

import pytest

from carteira.application.tax import FII_DAY_TRADE, TaxData, tax_report_from
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.monthly import TaxableSale, monthly_tax
from carteira.domain.tax.rules import SaleKind, TaxPool

STOCK, FII = SaleKind.STOCK, SaleKind.FII
COMMON, DAY_TRADE = TaxPool.COMMON, TaxPool.DAY_TRADE


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def sale(
    day: date, *, gross: str, profit: str, day_trade: bool = False, ticker: str = "ITSA4"
) -> TaxableSale:
    return TaxableSale(
        day=day,
        ticker=ticker,
        kind=STOCK,
        gross=brl(gross),
        profit=brl(profit),
        day_trade=day_trade,
    )


@pytest.mark.fiscal
def test_day_trade_pays_20_percent_with_no_exemption_minus_1_percent_withholding() -> None:
    """daytrade-001. IN RFB 1.585/2015, art. 65, caput, §§ 11 e 15."""
    (month,) = monthly_tax(
        [sale(date(2026, 3, 10), gross="10500.00", profit="500.00", day_trade=True)]
    )

    assert month.stock_exempt is True  # vendas abaixo de R$ 20 mil...
    assert month.pools[DAY_TRADE].exempt_gain == brl("0")  # ...mas day trade não é isento
    assert month.pools[DAY_TRADE].rate == Decimal("0.20")
    assert month.pools[DAY_TRADE].tax == brl("100.00")
    assert month.withholding_day_trade == brl("5.00")
    assert month.withholding == brl("5.00")  # sem 0,005% sobre a venda de day trade
    assert month.darf == brl("95.00")
    assert month.darf_code == "6015"
    assert month.day_trade is True


@pytest.mark.fiscal
def test_day_trade_losses_only_offset_day_trade_gains() -> None:
    """daytrade-002. IN RFB 1.585/2015, art. 65, §§ 10 e 11; Perguntão 2026, p. 709."""
    months = monthly_tax(
        [
            sale(date(2026, 4, 7), gross="5000.00", profit="-300.00", day_trade=True),
            sale(date(2026, 4, 8), gross="30000.00", profit="1000.00"),
            sale(date(2026, 5, 6), gross="6000.00", profit="500.00", day_trade=True),
        ]
    )

    april, may = months
    assert april.pools[COMMON].tax == brl("150.00")  # o prejuízo de day trade não abate
    assert april.pools[DAY_TRADE].loss_after == brl("300.00")
    assert april.darf == brl("148.50")  # 150,00 - IRRF de 0,005% sobre 30 mil
    assert may.pools[DAY_TRADE].loss_used == brl("300.00")
    assert may.pools[DAY_TRADE].tax == brl("40.00")
    assert may.withholding_day_trade == brl("5.00")
    assert may.darf == brl("35.00")


@pytest.mark.fiscal
def test_day_trade_withholding_nets_the_losses_of_the_same_day() -> None:
    """daytrade-003. IN RFB 1.585/2015, art. 65, §§ 1º, II e 4º; sem dispensa de R$ 1."""
    (month,) = monthly_tax(
        [
            sale(date(2026, 6, 2), gross="3000.00", profit="200.00", day_trade=True),
            sale(
                date(2026, 6, 2), gross="1000.00", profit="-50.00", day_trade=True, ticker="PETR4"
            ),
            sale(date(2026, 6, 3), gross="2000.00", profit="-100.00", day_trade=True),
        ]
    )

    assert month.withholding_day_trade == brl("1.50")  # 1% de 150,00; o dia 3 não retém
    assert month.pools[DAY_TRADE].tax == brl("10.00")
    assert month.darf == brl("0")  # 8,50 fica abaixo do mínimo
    assert month.carried_out == brl("8.50")


@pytest.mark.fiscal
def test_day_trade_sales_count_in_the_stock_exemption_limit() -> None:
    """daytrade-004. Decisão conservadora (dúvida 25): entram no limite de R$ 20 mil."""
    (month,) = monthly_tax(
        [
            sale(date(2026, 7, 6), gross="15000.00", profit="1000.00"),
            sale(date(2026, 7, 7), gross="6000.00", profit="100.00", day_trade=True),
        ]
    )

    assert month.stock_sales == brl("21000.00")
    assert month.stock_exempt is False
    assert month.pools[COMMON].tax == brl("150.00")
    assert month.pools[DAY_TRADE].tax == brl("20.00")
    assert month.withholding == brl("1.00")  # 0,005% de 15 mil (0,75) dispensado
    assert month.darf == brl("169.00")


@pytest.mark.fiscal
def test_fii_day_trade_cannot_enter_the_monthly_tax() -> None:
    with pytest.raises(InvalidTransactionError):
        TaxableSale(
            day=date(2026, 3, 2),
            ticker="HGLG11",
            kind=FII,
            gross=brl("100"),
            profit=brl("1"),
            day_trade=True,
        )


def trade(day: date, ticker: str, side: TradeSide, quantity: str, price: str) -> Trade:
    return Trade(
        trade_date=day,
        ticker=ticker,
        side=side,
        quantity=Decimal(quantity),
        unit_price=brl(price),
        fees=brl("0"),
    )


@pytest.mark.fiscal
def test_ledger_day_trade_reaches_the_monthly_tax_and_fii_stays_outside() -> None:
    """daytrade-001 a partir do ledger: a venda casada vira day trade; FII fica de fora."""
    day = date(2026, 3, 10)
    entries = [
        trade(day, "ITSA4", TradeSide.BUY, "1000", "10.00"),
        trade(day, "ITSA4", TradeSide.SELL, "1000", "10.50"),
        trade(date(2026, 3, 2), "HGLG11", TradeSide.BUY, "10", "100.00"),
        trade(day, "HGLG11", TradeSide.BUY, "5", "100.00"),
        trade(day, "HGLG11", TradeSide.SELL, "5", "101.00"),
    ]
    data = TaxData(
        flagged=[(entry, False) for entry in entries],
        classes={"ITSA4": AssetClass.ACOES, "HGLG11": AssetClass.FIIS},
        opening_losses={pool: brl("0") for pool in TaxPool},
    )

    report = tax_report_from(data)

    (month,) = report.months
    (taxable,) = month.sales
    assert taxable.day_trade is True
    assert taxable.gross == brl("10500.00")
    assert month.darf == brl("95.00")
    (outside,) = report.outside
    assert outside.ticker == "HGLG11"
    assert outside.day_trade is True
    assert outside.reason == FII_DAY_TRADE


@pytest.mark.fiscal
def test_day_trade_withholding_left_offsets_the_next_months_of_the_year() -> None:
    """daytrade-005. IN RFB 1.585/2015, art. 65, §§ 8º e 9º; Perguntão 2026, p. 714."""
    months = monthly_tax(
        [
            sale(date(2026, 1, 5), gross="2000.00", profit="100.00", day_trade=True),
            sale(date(2026, 1, 6), gross="2000.00", profit="-200.00", day_trade=True),
            sale(date(2026, 2, 10), gross="30000.00", profit="1000.00"),
        ]
    )

    january, february = months
    assert january.withholding_day_trade == brl("1.00")
    assert january.withholding_left == brl("1.00")
    assert february.withholding_used == brl("2.50")  # 1,50 do mês + 1,00 de janeiro
    assert february.darf == brl("147.50")
