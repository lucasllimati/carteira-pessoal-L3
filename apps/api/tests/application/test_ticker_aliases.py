"""Troca de código (ADR 0013): `renamed` e `known_flags` (linha do arquivo já gravada
com o código do arquivo ou com outro código do mesmo papel)."""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from carteira.application.dedupe import key_for, trade_fields
from carteira.application.ticker_aliases import known_flags, renamed
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money

ALIASES = {"TRPL4": "ISAE4"}


def buy(ticker: str, day: int = 5, quantity: str = "100") -> Trade:
    price = Money(Decimal("25"), Currency.BRL)
    return Trade(
        trade_date=date(2025, 1, day),
        ticker=ticker,
        side=TradeSide.BUY,
        quantity=Decimal(quantity),
        unit_price=price,
        fees=Money(Decimal(0), Currency.BRL),
    )


def stored(*keys: str) -> "Store":
    return Store(set(keys))


class Store:
    def __init__(self, keys: set[str]) -> None:
        self.keys = keys
        self.asked: list[list[str]] = []

    def __call__(self, wanted: Iterable[str]) -> set[str]:
        batch = list(wanted)
        self.asked.append(batch)
        return self.keys & set(batch)


def key(trade: Trade, occurrence: int = 1) -> str:
    return key_for(trade_fields(trade), occurrence)


def test_renamed_gives_todays_code() -> None:
    assert [t.ticker for t in renamed([buy("TRPL4"), buy("ITSA4")], ALIASES)] == [
        "ISAE4",
        "ITSA4",
    ]


def test_a_row_stored_with_the_same_code_is_known() -> None:
    assert known_flags([buy("TRPL4")], trade_fields, ALIASES, stored(key(buy("TRPL4")))) == [True]


def test_a_row_stored_with_another_code_of_the_same_security_is_known() -> None:
    """O extrato baixado de novo traz ISAE4 na operação gravada como TRPL4 (e vice-versa)."""
    assert known_flags([buy("ISAE4")], trade_fields, ALIASES, stored(key(buy("TRPL4")))) == [True]
    assert known_flags([buy("TRPL4")], trade_fields, ALIASES, stored(key(buy("ISAE4")))) == [True]


def test_a_stored_row_recognizes_only_one_row_of_the_file() -> None:
    """Mesma operação no arquivo com os dois códigos e só uma gravada: a outra entra."""
    file = [buy("TRPL4"), buy("ISAE4")]

    flags = known_flags(file, trade_fields, ALIASES, stored(key(buy("ISAE4"))))

    assert sorted(flags) == [False, True]


def test_identical_rows_keep_their_occurrence_numbers() -> None:
    file = [buy("ISAE4"), buy("ISAE4")]

    flags = known_flags(file, trade_fields, ALIASES, stored(key(buy("TRPL4"), 1)))

    assert flags == [True, False]


def test_codes_without_alias_cost_one_key_per_row() -> None:
    store = stored()

    known_flags([buy("ITSA4", day) for day in range(1, 20)], trade_fields, ALIASES, store)

    assert sum(len(batch) for batch in store.asked) == 19
