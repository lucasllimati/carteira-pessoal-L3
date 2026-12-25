"""Proventos refeitos com as cotas de hoje (D12): aporte, venda, corretoras, desdobro."""

from datetime import date
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_shares import at_today_shares
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money

BRL = Currency.BRL
PAID = date(2026, 3, 10)


def brl(value: str) -> Money:
    return Money(Decimal(value), BRL)


def buy(day: date, quantity: str) -> Trade:
    return Trade(
        trade_date=day,
        ticker="ITSA4",
        side=TradeSide.BUY,
        quantity=Decimal(quantity),
        unit_price=brl("10"),
        fees=brl("0"),
    )


def paid(
    amount: str, quantity: str | None = "100", kind: IncomeKind = IncomeKind.DIVIDEND
) -> IncomeEvent:
    return IncomeEvent(
        pay_date=PAID,
        ticker="ITSA4",
        kind=kind,
        amount=brl(amount),
        quantity=None if quantity is None else Decimal(quantity),
    )


def amounts(events: list[IncomeEvent], entries: list[object], now: str) -> list[str]:
    found = at_today_shares(events, entries, {"ITSA4": Decimal(now)})  # type: ignore[arg-type]
    return [str(e.amount.amount) for e in found]


def test_buying_more_or_selling_part_rescales_what_was_paid() -> None:
    assert amounts([paid("50")], [], "300") == ["150.00"]
    assert amounts([paid("50")], [], "40") == ["20.00"]


def test_one_payment_in_two_brokers_is_not_doubled() -> None:
    assert amounts([paid("50", "100"), paid("25", "50")], [], "150") == ["75.00"]


def test_without_the_quantity_the_ledger_says_how_many_shares_were_paid() -> None:
    entries = [buy(date(2026, 1, 5), "100"), buy(date(2026, 6, 1), "100")]

    assert amounts([paid("50", None)], entries, "200") == ["100.00"]
    assert amounts([paid("50", None)], [], "200") == ["50"]  # sem como saber: fica o recebido


def split(kind: CorporateEventKind, quantity: str) -> CorporateEvent:
    return CorporateEvent(
        event_date=date(2026, 5, 4),
        ticker="ITSA4",
        kind=kind,
        quantity=Decimal(quantity),
        currency=BRL,
    )


def test_a_split_or_reverse_split_after_the_payment_does_not_change_the_income() -> None:
    bought = buy(date(2026, 1, 5), "100")

    assert amounts([paid("50")], [bought, split(CorporateEventKind.SPLIT, "100")], "200") == [
        "50.00"
    ]
    assert amounts([paid("50")], [bought, split(CorporateEventKind.REVERSE_SPLIT, "10")], "10") == [
        "50.00"
    ]


def test_only_recurring_income_counts_and_a_sold_asset_stays_as_received() -> None:
    assert amounts([paid("50", kind=IncomeKind.OTHER)], [], "100") == []
    assert at_today_shares([paid("50")], [], {}) == [paid("50")]


@given(st.decimals(min_value="0.01", max_value=10000, places=2), st.integers(1, 10_000))
def test_with_the_same_shares_nothing_changes(amount: Decimal, quantity: int) -> None:
    events = [paid(str(amount), str(quantity))]

    assert amounts(events, [], str(quantity)) == [f"{amount:.2f}"]
