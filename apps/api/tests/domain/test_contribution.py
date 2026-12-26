"""De onde veio o resultado: ganho de cada ativo num período, do ledger e dos fechamentos."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.contribution import contributions, gain_above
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


def test_gain_above_an_index_moves_the_same_money_on_the_same_days() -> None:
    """O índice dobra depois de abril de 2025: 100 aplicados antes valeriam 200."""

    def doubles(days: Sequence[date]) -> list[Decimal | None]:
        return [Decimal(100) if day < date(2025, 4, 1) else Decimal(200) for day in days]

    rows = contributions(ENTRIES, CLOSES, start=None, end=END, currency=BRL, income=INCOME)
    above = gain_above(rows, doubles, start=None, end=END)
    itsa4 = next(r for r in rows if r.ticker == "ITSA4")

    # 1.000 de março viram 2.000; 1.200 de 2026 ficam iguais, como os proventos.
    assert above["ITSA4"] == itsa4.end.amount - (2000 + 1200 - itsa4.income.amount)


def test_gain_above_starts_from_the_value_at_the_beginning_and_needs_the_index() -> None:
    rows = contributions(ENTRIES, CLOSES, start=START, end=END, currency=BRL, income=INCOME)
    flat = gain_above(rows, lambda days: [Decimal(100)] * len(days), start=START, end=END)

    assert flat == {r.ticker: r.gain.amount for r in rows}  # índice parado: é o próprio ganho
    missing = gain_above(rows, lambda days: [None] * len(days), start=START, end=END)
    assert set(missing.values()) == {None}
