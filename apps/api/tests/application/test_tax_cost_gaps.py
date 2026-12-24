"""Venda aceita sem a compra toda: quanto o imposto muda e onde o app avisa.

Números do caso `docs/fiscal/casos/custos-002-venda-com-custo-incompleto.md`. Fonte: Lei
7.713/1988, art. 16, § 2º (custo pela média ponderada) e § 4º (custo que não dá para
determinar é zero).
"""

from datetime import date
from decimal import Decimal

import pytest

from carteira.application.foreign_tax import foreign_cost_gaps, sold_on_a_day_it_bought
from carteira.application.sale_simulation import simulate_sale
from carteira.application.tax import CostGap, TaxData, TaxReport, tax_report_from
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, LedgerEntry, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.foreign import Rates, foreign_year
from carteira.domain.tax.rules import TaxPool

BRL, USD = Currency.BRL, Currency.USD
CLASSES = {
    "HGLG11": AssetClass.FIIS,
    "XPML11": AssetClass.FIIS,
    "ITSA4": AssetClass.ACOES,
    "VOO": AssetClass.ETFS_EXTERIOR,
}


def trade(  # noqa: PLR0917 - uma linha por lançamento
    day: date,
    ticker: str,
    side: str,
    quantity: str,
    price: str,
    currency: Currency = BRL,
    fees: str = "0",
    *,
    accepted: bool = False,
) -> Trade:
    return Trade(
        trade_date=day,
        ticker=ticker,
        side=TradeSide(side),
        quantity=Decimal(quantity),
        unit_price=Money(Decimal(price), currency),
        fees=Money(Decimal(fees), currency),
        accepts_shortfall=accepted,
    )


def data_of(*entries: LedgerEntry) -> TaxData:
    return TaxData(
        flagged=[(entry, False) for entry in entries],
        classes=CLASSES,
        opening_losses={pool: Money.zero(BRL) for pool in TaxPool},
    )


def report_of(*entries: LedgerEntry) -> TaxReport:
    return tax_report_from(data_of(*entries))


def brl(amount: str) -> Money:
    return Money(Decimal(amount), BRL)


JAN, FEB, MAR, APR = (date(2026, month, 10) for month in (1, 2, 3, 4))


@pytest.mark.fiscal
def test_the_missing_shares_count_as_zero_cost_until_the_buy_enters() -> None:
    """custos-002, FII."""
    buy = trade(JAN, "HGLG11", "buy", "10", "90.00")
    sale = trade(MAR, "HGLG11", "sell", "15", "100.00", accepted=True)

    report = report_of(buy, sale)

    [month] = report.months
    assert month.sales[0].profit == brl("600.00")
    assert month.darf == brl("120.00")
    assert (month.cost_pending, month.uncertain) == (True, True)
    assert report.gaps == [CostGap("HGLG11", MAR, shortfall=True)]

    fixed = report_of(buy, trade(FEB, "HGLG11", "buy", "5", "90.00"), sale)

    [month] = fixed.months
    assert (month.sales[0].profit, month.darf) == (brl("150.00"), brl("30.00"))
    assert (month.cost_pending, month.uncertain) == (False, False)
    assert fixed.gaps == []


@pytest.mark.fiscal
def test_the_loss_that_was_hidden_changes_the_next_months() -> None:
    """custos-002, meses seguintes."""
    entries = [
        trade(JAN, "HGLG11", "buy", "10", "90.00"),
        trade(MAR, "HGLG11", "sell", "15", "85.00", accepted=True),
        trade(JAN, "XPML11", "buy", "20", "100.00"),
        trade(APR, "XPML11", "sell", "20", "150.00"),
    ]

    march, april = report_of(*entries).months

    assert (march.sales[0].profit, april.darf) == (brl("375.00"), brl("200.00"))
    assert (april.cost_pending, april.uncertain) == (False, True)

    march, april = report_of(*entries, trade(FEB, "HGLG11", "buy", "5", "90.00")).months

    assert (march.sales[0].profit, april.darf) == (brl("-75.00"), brl("185.00"))
    assert april.uncertain is False


@pytest.mark.fiscal
def test_an_earlier_partial_sale_changes_too() -> None:
    """custos-002, venda parcial anterior: a compra que falta pode ser de antes dela."""
    entries = [
        trade(JAN, "HGLG11", "buy", "10", "100.00"),
        trade(MAR, "HGLG11", "sell", "5", "120.00"),
        trade(APR, "HGLG11", "sell", "10", "120.00", accepted=True),
    ]

    march, _ = report_of(*entries).months

    assert march.darf == brl("20.00")
    assert (march.cost_pending, march.uncertain) == (False, True)

    march, _ = report_of(*entries, trade(FEB, "HGLG11", "buy", "5", "40.00")).months

    assert (march.darf, march.uncertain) == (brl("40.00"), False)


def test_a_sale_after_the_missing_buy_or_of_another_asset_is_not_uncertain() -> None:
    """Depois da venda que zerou a posição, a compra que falta não muda mais nada."""
    report = report_of(
        trade(JAN, "HGLG11", "buy", "10", "100.00"),
        trade(FEB, "HGLG11", "sell", "15", "120.00", accepted=True),
        trade(MAR, "HGLG11", "buy", "5", "100.00"),
        trade(APR, "HGLG11", "sell", "5", "120.00"),
        trade(JAN, "ITSA4", "buy", "10", "10.00"),
        trade(FEB, "ITSA4", "sell", "10", "11.00"),
    )

    marks = {
        (s.ticker, s.day): (s.cost_pending, s.cost_may_change)
        for m in report.months
        for s in m.sales
    }
    assert marks == {
        ("ITSA4", FEB): (False, False),
        ("HGLG11", FEB): (True, False),
        ("HGLG11", APR): (False, False),
    }
    assert report.short_until == {"HGLG11": FEB}


@pytest.mark.fiscal
def test_the_exempt_gain_that_goes_to_the_return_is_too_big() -> None:
    """custos-002, lucro isento das ações."""
    buy = trade(JAN, "ITSA4", "buy", "10", "10.00")
    sale = trade(MAR, "ITSA4", "sell", "15", "20.00", fees="1.00", accepted=True)

    [month] = report_of(buy, sale).months
    assert month.pools[TaxPool.COMMON].exempt_gain == brl("199.00")

    [month] = report_of(buy, trade(FEB, "ITSA4", "buy", "5", "12.00"), sale).months
    assert month.pools[TaxPool.COMMON].exempt_gain == brl("139.00")


@pytest.mark.fiscal
def test_with_a_missing_buy_of_the_same_day_the_tax_is_smaller_than_the_real_one() -> None:
    """custos-002, day trade: o erro nem sempre é para mais."""
    buy = trade(MAR, "ITSA4", "buy", "1000", "10.00")
    sale = trade(MAR, "ITSA4", "sell", "1500", "11.00", accepted=True)

    [month] = report_of(buy, sale).months
    assert (month.darf, month.uncertain) == (brl("190.00"), True)

    [month] = report_of(buy, trade(MAR, "ITSA4", "buy", "500", "10.00"), sale).months
    assert (month.darf, month.uncertain) == (brl("285.00"), False)


def test_a_bonus_without_cost_is_another_kind_of_gap() -> None:
    bonus = CorporateEvent(
        event_date=FEB,
        ticker="ITSA4",
        kind=CorporateEventKind.BONUS,
        quantity=Decimal(1),
        currency=BRL,
        unit_cost=None,
    )
    sales = [trade(MAR, "ITSA4", "sell", "2", "12.00"), trade(MAR, "ITSA4", "sell", "3", "12.00")]

    report = report_of(trade(JAN, "ITSA4", "buy", "10", "10.00"), bonus, *sales)

    assert report.gaps == [CostGap("ITSA4", MAR, shortfall=False)]  # uma vez por dia


def test_the_sales_outside_the_monthly_tax_say_it_too() -> None:
    report = report_of(
        trade(JAN, "VOO", "buy", "2", "100.00", USD),
        trade(MAR, "VOO", "sell", "3", "120.00", USD, accepted=True),
    )

    [outside] = report.outside
    assert outside.cost_pending is True
    assert report.gaps == []  # o exterior tem a própria lista


@pytest.mark.fiscal
def test_the_foreign_year_with_a_missing_buy() -> None:
    """custos-002, exterior (PTAX 5,00 em todos os dias)."""
    rates = Rates(sell={day: Decimal("5.00") for day in (JAN, FEB, MAR)}, buy={})
    buy = trade(JAN, "VOO", "buy", "2", "100.00", USD)
    sale = trade(MAR, "VOO", "sell", "3", "120.00", USD, accepted=True)
    entries: list[LedgerEntry] = [buy, sale]

    year = foreign_year(entries, [], rates, 2026)

    assert (year.result.brl, year.tax_due) == (brl("800.00"), brl("120.00"))
    assert foreign_cost_gaps(entries, 2026) == [CostGap("VOO", MAR, shortfall=True)]

    entries.append(trade(FEB, "VOO", "buy", "1", "110.00", USD))
    year = foreign_year(entries, [], rates, 2026)

    assert (year.result.brl, year.tax_due) == (brl("250.00"), brl("37.50"))
    assert foreign_cost_gaps(entries, 2026) == []


def test_which_foreign_gaps_matter_to_a_year() -> None:
    """A venda sem a compra de um ano seguinte diz que a posição de 31/12 está menor; a de
    antes de 2024 (Lei 14.754/2023) não muda nada."""
    old, late = date(2023, 5, 10), date(2026, 5, 11)
    entries: list[LedgerEntry] = [
        trade(date(2023, 1, 10), "VOO", "buy", "1", "100.00", USD),
        trade(old, "VOO", "sell", "2", "100.00", USD, accepted=True),
        trade(date(2024, 1, 10), "VOO", "buy", "1", "100.00", USD),
        trade(late, "VOO", "sell", "2", "100.00", USD, accepted=True),
    ]

    assert foreign_cost_gaps(entries, 2024) == [CostGap("VOO", late, shortfall=True)]
    assert foreign_cost_gaps(entries, 2026) == [CostGap("VOO", late, shortfall=True)]


def test_buying_and_selling_on_the_same_day_is_noticed_up_to_the_year() -> None:
    bought = trade(MAR, "VOO", "buy", "2", "100.00", USD)
    entries = [bought, trade(MAR, "VOO", "sell", "1", "120.00", USD)]

    assert sold_on_a_day_it_bought(entries, 2026) is True
    assert sold_on_a_day_it_bought(entries, 2025) is False
    assert sold_on_a_day_it_bought([bought], 2026) is False


def test_the_simulation_says_when_its_tax_comes_from_an_uncertain_loss() -> None:
    entries = [
        trade(JAN, "HGLG11", "buy", "10", "90.00"),
        trade(MAR, "HGLG11", "sell", "15", "85.00", accepted=True),
        trade(JAN, "XPML11", "buy", "20", "100.00"),
    ]
    sale = trade(APR, "XPML11", "sell", "20", "150.00")

    doubtful = simulate_sale(data_of(*entries), sale, main=True)
    fixed = simulate_sale(
        data_of(*entries, trade(FEB, "HGLG11", "buy", "5", "90.00")), sale, main=True
    )

    assert doubtful.tax is not None
    assert doubtful.tax.after.uncertain is True
    assert doubtful.cost_pending is False
    assert fixed.tax is not None
    assert fixed.tax.after.uncertain is False
