from datetime import date
from decimal import Decimal

import pytest

from carteira.application.dedupe import Occurrences, TooManyDuplicatesError, key_for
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


def test_ledger_file_names_hide_cpf_and_long_numbers_but_keep_dates() -> None:
    from carteira.application.imports import ledger_file_name  # noqa: PLC0415

    # Dado de exemplo: CPF e conta sintéticos.
    assert ledger_file_name("extrato 123.456.789-09.xlsx") == "extrato ****.xlsx"
    assert ledger_file_name("mov_12345678901.xlsx") == "mov_****.xlsx"
    assert ledger_file_name("conta-87654321.csv") == "conta-****.csv"
    assert ledger_file_name("negociacao-2026-12-14-10-30-15.xlsx") == (
        "negociacao-2026-12-14-10-30-15.xlsx"
    )
    assert ledger_file_name("carteira\x00.csv") == "carteira.csv"


def test_trade_key_formula_never_changes() -> None:
    """Chaves já gravadas precisam continuar casando: mudar a fórmula duplicaria tudo."""
    import hashlib  # noqa: PLC0415

    payload = "2026-01-10|ITSA4|buy|100|10|0|BRL|1"

    assert dedupe_keys([trade()]) == [hashlib.sha256(payload.encode()).hexdigest()]


def test_the_occurrence_comes_back_from_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    fields, other = ("holding", "a"), ("holding", "b")
    occurrences = Occurrences()

    assert occurrences.of(fields, key_for(fields, 3)) == 3
    assert occurrences.of(fields, key_for(fields, 1)) == 1
    assert occurrences.of(other, key_for(other, 2)) == 2
    beyond = key_for(fields, 1_500)  # o arquivo pode repetir mais do que se digita à mão
    assert occurrences.of(fields, beyond) == 1_500

    monkeypatch.setattr("carteira.application.dedupe.MAX_FILE_OCCURRENCES", 5)
    with pytest.raises(TooManyDuplicatesError):
        occurrences.of(other, "chave de outra regra")
