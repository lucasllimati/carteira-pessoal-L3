"""Aplicações no exterior (Lei 14.754/2023): apuração anual em dólar e em reais.

Casos em `docs/fiscal/casos/exterior-001-apuracao-anual.md`. Valores sintéticos.
"""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Split, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.tax.foreign import (
    ForeignPayment,
    MissingRateError,
    Rates,
    foreign_year,
)
from carteira.domain.tax.rules import NoRuleInForceError

pytestmark = pytest.mark.fiscal

USD, BRL = Currency.USD, Currency.BRL


def usd(amount: str) -> Money:
    return Money(Decimal(amount), USD)


def trade(
    day: date, side: str, qty: str, price: str, *, fees: str = "0", ticker: str = "AAPL"
) -> Trade:
    return Trade(day, ticker, TradeSide(side), Decimal(qty), usd(price), usd(fees))


def rates(sell: dict[date, str], buy: dict[date, str] | None = None) -> Rates:
    return Rates(
        sell={d: Decimal(v) for d, v in sell.items()},
        buy={d: Decimal(v) for d, v in (buy or sell).items()},
    )


BUY_DAY, SELL_DAY, PAY_DAY = date(2024, 3, 4), date(2025, 6, 2), date(2025, 8, 1)
BASE_RATES = rates(
    {BUY_DAY: "5.00", SELL_DAY: "6.00", PAY_DAY: "6.00"},
    {BUY_DAY: "4.99", SELL_DAY: "5.99", PAY_DAY: "5.99"},
)


def test_a_sale_in_dollars_and_in_reais_with_the_sell_rate_of_each_day() -> None:
    entries = [
        trade(BUY_DAY, "buy", "10", "100", fees="1"),
        trade(SELL_DAY, "sell", "10", "120", fees="1"),
    ]

    year = foreign_year(entries, [], BASE_RATES, 2025)

    (sale,) = year.sales
    assert (sale.cost.usd, sale.proceeds.usd, sale.profit.usd) == (
        usd("1001.00"),
        usd("1199.00"),
        usd("198.00"),
    )
    assert (sale.cost.brl.amount, sale.proceeds.brl.amount, sale.profit.brl.amount) == (
        Decimal("5005.00"),
        Decimal("7194.00"),
        Decimal("2189.00"),
    )
    assert sale.rate_day == SELL_DAY
    assert year.base.amount == Decimal("2189.00")
    assert year.tax_before_credit.amount == Decimal("328.35")  # 15% (art. 2º, § 1º)
    assert year.tax_due.amount == Decimal("328.35")


def test_a_dividend_uses_the_sell_rate_and_the_tax_paid_abroad_the_buy_rate() -> None:
    entries = [trade(BUY_DAY, "buy", "10", "100")]
    paid = ForeignPayment(PAY_DAY, "AAPL", "dividendo", received=usd("70"), gross=usd("100"))

    year = foreign_year(entries, [paid], BASE_RATES, 2025)

    (income,) = year.income
    assert (income.gross.usd, income.withheld.usd) == (usd("100.00"), usd("30.00"))
    assert income.gross.brl.amount == Decimal("600.00")  # venda do dia do pagamento
    assert income.withheld.brl.amount == Decimal("179.70")  # compra do dia (art. 4º, § 2º)
    assert year.tax_before_credit.amount == Decimal("90.00")
    assert year.credit.amount == Decimal("90.00")  # limitado ao IR daqui sobre ele (§ 1º)
    # Lado seguro enquanto a reciprocidade com os EUA está aberta (dúvida 28).
    assert year.tax_due.amount == Decimal("90.00")
    assert year.tax_due_with_credit.amount == Decimal("0.00")


def test_the_credit_is_the_tax_this_income_adds_and_never_more_than_the_tax() -> None:
    entries = [
        trade(BUY_DAY, "buy", "10", "100"),
        trade(SELL_DAY, "sell", "10", "90"),  # 5000 → 5400: lucro de R$ 400
        trade(date(2025, 6, 3), "buy", "5", "200", ticker="MSFT"),
        trade(date(2025, 6, 4), "sell", "5", "100", ticker="MSFT"),  # perde US$ 500
    ]
    day_rates = rates(
        {
            BUY_DAY: "5.00",
            SELL_DAY: "6.00",
            date(2025, 6, 3): "6.00",
            date(2025, 6, 4): "6.00",
            PAY_DAY: "6.00",
        }
    )
    paid = ForeignPayment(PAY_DAY, "AAPL", "dividendo", received=usd("70"), gross=usd("100"))

    year = foreign_year(entries, [paid], day_rates, 2025)

    # 400 - 3000 + 600 = -2000: sem imposto, nada a deduzir, prejuízo para o ano seguinte.
    assert year.base.amount == Decimal("0.00")
    assert year.credit.amount == Decimal("0.00")
    assert year.loss_after.amount == Decimal("2000.00")


def test_a_loss_carries_to_the_next_year_once() -> None:
    entries = [
        trade(BUY_DAY, "buy", "10", "100"),
        trade(date(2024, 9, 2), "sell", "5", "80"),  # 2500 → 2000: -500
        trade(SELL_DAY, "sell", "5", "120"),  # 2500 → 3600: +1100
    ]
    day_rates = rates({BUY_DAY: "5.00", date(2024, 9, 2): "5.00", SELL_DAY: "6.00"})

    first = foreign_year(entries, [], day_rates, 2024)
    second = foreign_year(entries, [], day_rates, 2025)

    assert (first.loss_after.amount, first.tax_due.amount) == (Decimal("500.00"), Decimal(0))
    assert second.loss_before.amount == Decimal("500.00")
    assert second.base.amount == Decimal("600.00")
    assert second.loss_after.amount == Decimal("0.00")
    assert second.tax_due.amount == Decimal("90.00")


def test_before_2024_sales_do_not_count_but_the_cost_does() -> None:
    old = date(2023, 5, 2)
    entries = [
        trade(old, "buy", "10", "50"),
        trade(date(2023, 8, 1), "sell", "5", "60"),
        trade(SELL_DAY, "sell", "5", "70"),
    ]
    day_rates = rates({old: "5.00", date(2023, 8, 1): "5.00", SELL_DAY: "6.00"})

    year = foreign_year(entries, [], day_rates, 2025)

    assert [s.day for s in year.sales] == [SELL_DAY]
    assert year.sales[0].cost.brl.amount == Decimal("1250.00")
    assert year.loss_before.amount == Decimal(0)
    with pytest.raises(NoRuleInForceError):
        foreign_year(entries, [], day_rates, 2023)


def test_a_day_without_ptax_uses_the_last_one_published_and_says_which() -> None:
    saturday = date(2025, 6, 7)
    entries = [trade(BUY_DAY, "buy", "1", "100")]
    paid = ForeignPayment(saturday, "AAPL", "dividendo", received=usd("10"), gross=None)

    year = foreign_year(entries, [paid], rates({BUY_DAY: "5.00", date(2025, 6, 6): "5.50"}), 2025)

    (income,) = year.income
    assert income.rate_day == date(2025, 6, 6)
    assert income.gross.brl.amount == Decimal("55.00")
    assert income.withheld_known is False  # sem o bruto, nada a deduzir


def test_without_a_recent_ptax_the_year_is_not_computed() -> None:
    entries = [trade(BUY_DAY, "buy", "1", "100"), trade(SELL_DAY, "sell", "1", "110")]

    with pytest.raises(MissingRateError) as error:
        foreign_year(entries, [], rates({BUY_DAY: "5.00"}), 2025)

    assert error.value.days == [SELL_DAY]


def test_splits_and_bonus_keep_both_currencies_in_step() -> None:
    entries = [
        trade(BUY_DAY, "buy", "10", "100"),
        Split(date(2024, 6, 3), "AAPL", 1, 4),
        CorporateEvent(
            date(2024, 7, 1), "AAPL", CorporateEventKind.BONUS, Decimal(10), USD, usd("5")
        ),
        trade(SELL_DAY, "sell", "50", "30"),
    ]
    day_rates = rates({BUY_DAY: "5.00", date(2024, 7, 1): "5.50", SELL_DAY: "6.00"})

    (sale,) = foreign_year(entries, [], day_rates, 2025).sales

    assert sale.cost.usd == usd("1050.00")
    assert sale.cost.brl.amount == Decimal("5275.00")  # 5000 + 10 x 5 x 5,50
    assert sale.proceeds.brl.amount == Decimal("9000.00")


LOSS_DAY = date(2024, 9, 2)
PAY_2 = date(2025, 9, 1)


def _loss_of(amount: str) -> list[Trade]:
    """Compra e venda em 2024 com rate 5,00 que deixam `amount` de perda em reais."""
    sale_price = str(100 - Decimal(amount) / 50)
    return [trade(BUY_DAY, "buy", "10", "100"), trade(LOSS_DAY, "sell", "10", sale_price)]


def test_after_a_loss_the_credit_is_only_what_the_income_still_adds() -> None:
    paid = ForeignPayment(PAY_DAY, "AAPL", "dividendo", received=usd("70"), gross=usd("100"))
    day_rates = rates({BUY_DAY: "5.00", LOSS_DAY: "5.00", PAY_DAY: "6.00"}, {PAY_DAY: "5.99"})

    year = foreign_year(_loss_of("500"), [paid], day_rates, 2025)

    assert (year.loss_before.amount, year.base.amount) == (Decimal("500.00"), Decimal("100.00"))
    assert year.tax_before_credit.amount == Decimal("15.00")
    assert year.credit.amount == Decimal("15.00")
    assert year.tax_due_with_credit.amount == Decimal("0.00")


def test_the_credit_never_passes_the_tax_and_goes_by_payment_date() -> None:
    first = ForeignPayment(PAY_DAY, "AAPL", "dividendo", received=usd("70"), gross=usd("100"))
    second = ForeignPayment(PAY_2, "AAPL", "dividendo", received=usd("70"), gross=usd("100"))
    day_rates = rates(
        {BUY_DAY: "5.00", LOSS_DAY: "5.00", PAY_DAY: "6.00", PAY_2: "6.00"},
        {PAY_DAY: "5.99", PAY_2: "5.99"},
    )

    year = foreign_year(_loss_of("1000"), [second, first], day_rates, 2025)

    assert year.base.amount == Decimal("200.00")
    assert year.tax_before_credit.amount == Decimal("30.00")
    assert [i.credit.amount for i in year.income] == [Decimal("30.00"), Decimal("0.00")]
    assert year.credit.amount == Decimal("30.00")


def test_a_sale_of_shares_bought_before_2024_is_flagged() -> None:
    old = date(2023, 5, 2)
    entries = [trade(old, "buy", "1", "50"), trade(SELL_DAY, "sell", "1", "70")]

    year = foreign_year(entries, [], rates({old: "5.00", SELL_DAY: "6.00"}), 2025)

    assert year.cost_before_rules is True
    assert (
        foreign_year(
            [trade(BUY_DAY, "buy", "1", "50"), trade(SELL_DAY, "sell", "1", "70")],
            [],
            BASE_RATES,
            2025,
        ).cost_before_rules
        is False
    )
