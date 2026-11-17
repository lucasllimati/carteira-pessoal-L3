from datetime import date
from decimal import Decimal

from carteira.application.imports import dedupe_keys
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money


def trade(quantity: str = "100", price: str = "10.00", ticker: str = "ITSA4") -> Trade:
    return Trade(
        trade_date=date(2026, 1, 10),
        ticker=ticker,
        side=TradeSide.BUY,
        quantity=Decimal(quantity),
        unit_price=Money(Decimal(price), Currency.BRL),
        fees=Money(Decimal("0"), Currency.BRL),
    )


def test_keys_are_deterministic_and_hex() -> None:
    first = dedupe_keys([trade(), trade(ticker="PETR4")])
    second = dedupe_keys([trade(), trade(ticker="PETR4")])

    assert first == second
    assert all(len(key) == 64 for key in first)


def test_identical_trades_in_one_file_get_distinct_keys() -> None:
    keys = dedupe_keys([trade(), trade()])

    assert keys[0] != keys[1]


def test_equivalent_decimals_produce_the_same_key() -> None:
    assert dedupe_keys([trade(quantity="100")]) == dedupe_keys([trade(quantity="100.000")])


def test_keys_do_not_depend_on_other_trades_order() -> None:
    a, b = trade(ticker="AAAA3"), trade(ticker="BBBB3")

    assert set(dedupe_keys([a, b])) == set(dedupe_keys([b, a]))


def test_file_names_lose_control_characters_and_are_capped() -> None:
    from carteira.application.imports import clean_file_name  # noqa: PLC0415

    assert clean_file_name("minha\x00carteira\u202e.csv") == "minhacarteira.csv"
    assert clean_file_name("\x00\x01") == "arquivo"
    assert len(clean_file_name("a" * 400 + ".csv")) == 255


def test_trade_key_formula_never_changes() -> None:
    """Chaves já gravadas precisam continuar casando: mudar a fórmula duplicaria tudo."""
    import hashlib  # noqa: PLC0415

    payload = "2026-01-10|ITSA4|buy|100|10|0|BRL|1"

    assert dedupe_keys([trade()]) == [hashlib.sha256(payload.encode()).hexdigest()]
