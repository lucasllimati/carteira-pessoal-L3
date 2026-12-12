"""De onde veio o resultado: ganho de cada ativo num período, do ledger e dos fechamentos."""

from datetime import date
from decimal import Decimal

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.contribution import contributions
from carteira.domain.portfolio.value_history import value_series

BRL, USD = Currency.BRL, Currency.USD
START, END = date(2025, 12, 31), date(2026, 12, 31)


def money(amount: str, currency: Currency = BRL) -> Money:
    return Money(Decimal(amount), currency)


def trade(day: date, ticker: str, side: TradeSide, quantity: str, price: str) -> Trade:
    currency = USD if ticker == "VOO" else BRL
    return Trade(
        trade_date=day,
        ticker=ticker,
        side=side,
        quantity=Decimal(quantity),
        unit_price=money(price, currency),
        fees=money("0", currency),
    )


ENTRIES = [
    trade(date(2025, 3, 10), "ITSA4", TradeSide.BUY, "100", "10"),
    trade(date(2025, 4, 10), "MXRF11", TradeSide.BUY, "100", "10"),
    trade(date(2025, 5, 12), "VOO", TradeSide.BUY, "1", "500"),
    trade(date(2026, 2, 10), "ITSA4", TradeSide.BUY, "100", "12"),
    trade(date(2026, 3, 10), "MXRF11", TradeSide.SELL, "100", "10"),
]
CLOSES = {
    "ITSA4": {date(2025, 12, 30): Decimal(11), date(2026, 12, 30): Decimal(13)},
    "MXRF11": {date(2025, 12, 30): Decimal(9), date(2026, 3, 10): Decimal(10)},
}
INCOME = [
    IncomeEvent(
        pay_date=date(2026, 5, 15), ticker="ITSA4", kind=IncomeKind.DIVIDEND, amount=money("20")
    ),
    IncomeEvent(
        pay_date=date(2025, 6, 16), ticker="ITSA4", kind=IncomeKind.DIVIDEND, amount=money("7")
    ),
]


def by_ticker(start: date | None) -> dict[str, tuple[Money, Money, Money, Money, Money]]:
    rows = contributions(ENTRIES, CLOSES, start=start, end=END, currency=BRL, income=INCOME)
    return {r.ticker: (r.start, r.end, r.money_in, r.income, r.gain) for r in rows}


def test_gain_of_each_asset_in_the_period() -> None:
    """Ganho = fim - início - dinheiro novo + proventos, por ativo."""
    rows = by_ticker(START)

    # ITSA4: 1.100 em 31/12; comprou 1.200; vale 2.600; recebeu 20 no ano.
    assert rows["ITSA4"] == (money("1100"), money("2600"), money("1200"), money("20"), money("320"))
    # MXRF11: 900 em 31/12; vendeu por 1.000 (dinheiro novo -1.000); ganho 100.
    assert rows["MXRF11"] == (money("900"), money("0"), money("-1000"), money("0"), money("100"))


def test_other_currency_stays_out() -> None:
    assert "VOO" not in by_ticker(START)


def test_without_start_the_period_begins_at_zero() -> None:
    rows = by_ticker(None)

    assert rows["ITSA4"] == (money("0"), money("2600"), money("2200"), money("27"), money("427"))


def test_include_filters_the_assets() -> None:
    rows = contributions(
        ENTRIES,
        CLOSES,
        start=START,
        end=END,
        currency=BRL,
        income=INCOME,
        include=lambda ticker: ticker == "MXRF11",
    )

    assert [r.ticker for r in rows] == ["MXRF11"]


def test_asset_without_movement_in_the_period_stays_out() -> None:
    rows = contributions(
        ENTRIES, CLOSES, start=date(2027, 1, 1), end=date(2027, 6, 30), currency=BRL
    )

    # ITSA4 segue aberta (entra); MXRF11 já tinha sido vendida antes (fica de fora).
    assert [r.ticker for r in rows] == ["ITSA4"]


def test_the_gains_add_up_to_the_series_bridge() -> None:
    """A soma por ativo bate com a série de valor: fim - início - dinheiro novo + proventos."""
    first, last = value_series(ENTRIES, CLOSES, [START, END], currency=BRL, income=INCOME)
    assert first.contributed is not None
    assert last.contributed is not None
    bridge = (
        last.market_value
        - first.market_value
        - (last.contributed - first.contributed)
        + (last.income - first.income)
    )

    rows = contributions(ENTRIES, CLOSES, start=START, end=END, currency=BRL, income=INCOME)

    assert sum((r.gain for r in rows), money("0")) == bridge
