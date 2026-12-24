from datetime import UTC, datetime
from decimal import Decimal

from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import Position
from carteira.domain.portfolio.valuation import value_positions

AS_OF = datetime(2026, 11, 13, 18, 0, tzinfo=UTC)


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def quote(ticker: str, price: Money, change: str | None = "1.5") -> Quote:
    return Quote(
        ticker=ticker,
        price=price,
        day_change_pct=None if change is None else Decimal(change),
        as_of=AS_OF,
    )


def test_quoted_position_gets_market_value_and_unrealized_result() -> None:
    position = Position("ITSA4", Decimal("100"), brl("1000.00"))

    (valued,) = value_positions([position], {"ITSA4": quote("ITSA4", brl("12.50"))})

    assert valued.market_value == brl("1250.00")
    assert valued.unrealized_profit == brl("250.00")
    assert valued.unrealized_pct == Decimal("25")
    assert valued.quote is not None
    assert valued.quote.day_change_pct == Decimal("1.5")


def test_loss_is_negative() -> None:
    position = Position("MGLU3", Decimal("10"), brl("100.00"))

    (valued,) = value_positions([position], {"MGLU3": quote("MGLU3", brl("8.00"))})

    assert valued.unrealized_profit == brl("-20.00")
    assert valued.unrealized_pct == Decimal("-20")


def test_position_without_quote_has_no_market_data() -> None:
    position = Position("XPTO3", Decimal("1"), brl("10.00"))

    (valued,) = value_positions([position], {})

    assert valued.quote is None
    assert valued.market_value is None
    assert valued.unrealized_profit is None
    assert valued.unrealized_pct is None


def test_quote_in_another_currency_is_ignored() -> None:
    position = Position("ITSA4", Decimal("1"), brl("10.00"))
    usd_quote = quote("ITSA4", Money(Decimal("2"), Currency.USD))

    (valued,) = value_positions([position], {"ITSA4": usd_quote})

    assert valued.quote is None


def test_zero_cost_position_has_no_percentage() -> None:
    position = Position("BONUS3", Decimal("10"), brl("0"))

    (valued,) = value_positions([position], {"BONUS3": quote("BONUS3", brl("5.00"))})

    assert valued.unrealized_profit == brl("50.00")
    assert valued.unrealized_pct is None


def test_allocation_is_per_currency_and_uses_market_value_when_quoted() -> None:
    from carteira.domain.portfolio.valuation import allocation_weights  # noqa: PLC0415

    valued = value_positions(
        [
            Position("ITSA4", Decimal("100"), brl("1000.00")),
            Position("XPTO3", Decimal("10"), brl("50.00")),
            Position("VOO", Decimal("1"), Money(Decimal("500"), Currency.USD)),
        ],
        {"ITSA4": quote("ITSA4", brl("12.00"))},
    )

    weights = allocation_weights(valued)

    assert valued[1].current_value == brl("50.00")
    assert weights == {"ITSA4": Decimal("96"), "XPTO3": Decimal("4"), "VOO": Decimal("100")}


def test_the_weight_counts_what_is_outside_the_exchange_in_the_same_currency() -> None:
    from carteira.domain.portfolio.valuation import allocation_weights  # noqa: PLC0415

    valued = value_positions([Position("ITSA4", Decimal("100"), brl("1000.00"))], {})
    dollars = Money(Decimal("9000"), Currency.USD)

    assert allocation_weights(valued, [brl("3000.00"), dollars]) == {"ITSA4": Decimal("25")}
