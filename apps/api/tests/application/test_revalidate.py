"""Conferir só os ativos tocados dá o mesmo resultado que reler o ledger inteiro.

`revalidate` e `ledger_of_tickers` trocaram a leitura do ledger inteiro (`list_ledger`) por
uma leitura só dos ativos tocados. Estes testes provam, com um repositório falso, que a
validação continua igual (mesmo erro, mesma mensagem) e contam as leituras.
"""

import uuid
from collections.abc import Callable, Collection, Sequence
from datetime import date
from decimal import Decimal
from typing import cast

import pytest

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.application.revalidate import ledger_of_tickers, revalidate
from carteira.domain.errors import DomainError
from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Trade,
    TradeSide,
)
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import apply_candidates, build_portfolio

USER = uuid.uuid4()


def trade(ticker: str, day: int, side: TradeSide, quantity: str = "100") -> Trade:
    return Trade(
        trade_date=date(2026, 2, day),
        ticker=ticker,
        side=side,
        quantity=Decimal(quantity),
        unit_price=Money(Decimal("10"), Currency.BRL),
        fees=Money(Decimal(0), Currency.BRL),
    )


def buy(ticker: str, day: int, quantity: str = "100") -> Trade:
    return trade(ticker, day, TradeSide.BUY, quantity)


def sell(ticker: str, day: int, quantity: str = "100") -> Trade:
    return trade(ticker, day, TradeSide.SELL, quantity)


def split(ticker: str, day: int) -> CorporateEvent:
    return CorporateEvent(
        event_date=date(2026, 2, day),
        ticker=ticker,
        kind=CorporateEventKind.SPLIT,
        quantity=Decimal(100),
        currency=Currency.BRL,
    )


class FakeIncome:
    """Proventos por cota: nenhum; guarda de quais ativos foram pedidos (ADR 0023)."""

    def __init__(self) -> None:
        self.asked: list[set[str]] = []

    def per_share_rows(self, user_id: uuid.UUID, tickers: Collection[str]) -> list[object]:
        assert user_id == USER
        self.asked.append(set(tickers))
        return []


class FakeLedger:
    """O ledger salvo, na ordem de `list_ledger` (negociações, depois eventos)."""

    def __init__(self, entries: Sequence[LedgerEntry], aliases: dict[str, str] | None = None):
        self.entries = list(entries)
        self.aliases = aliases or {}
        self.reads: list[set[str]] = []
        self.proventos = FakeIncome()

    def income(self) -> FakeIncome:
        return self.proventos

    def ticker_aliases(self, user_id: uuid.UUID) -> dict[str, str]:
        assert user_id == USER
        return self.aliases

    def list_ledger(self, user_id: uuid.UUID) -> list[LedgerEntry]:
        raise AssertionError("não deve reler o ledger inteiro")

    def list_ledger_of_tickers(
        self, user_id: uuid.UUID, tickers: Collection[str]
    ) -> list[LedgerEntry]:
        assert user_id == USER
        self.reads.append(set(tickers))
        return [entry for entry in self.entries if entry.ticker in tickers]


def repo(fake: FakeLedger) -> LedgerRepository:
    return cast(LedgerRepository, fake)


def outcome(fn: Callable[[], object]) -> tuple[type[DomainError], str] | None:
    try:
        fn()
    except DomainError as exc:
        return (type(exc), str(exc))
    return None


# Outros ativos que já fecham: ficam fora da leitura e não mudam o resultado.
OTHERS: list[LedgerEntry] = [buy("WEGE3", 2), sell("WEGE3", 3, "50"), buy("BBAS3", 4)]

SCENARIOS: dict[str, list[LedgerEntry]] = {
    "fecha": [buy("ITSA4", 2), sell("ITSA4", 5, "40")],
    "venda acima da posição": [buy("ITSA4", 2), sell("ITSA4", 5, "150")],
    "venda sem compra": [sell("ITSA4", 5)],
    "day trade": [buy("ITSA4", 5), sell("ITSA4", 5, "10")],
    "evento sem posição": [split("ITSA4", 3)],
    "dois ativos quebrados (vale o mais antigo)": [
        sell("PETR4", 9),
        buy("ITSA4", 2),
        sell("ITSA4", 6, "500"),
    ],
}


@pytest.mark.parametrize("touched", SCENARIOS.values(), ids=SCENARIOS.keys())
def test_revalidate_gives_the_same_error_as_the_whole_ledger(touched: list[LedgerEntry]) -> None:
    whole = [*OTHERS, *touched]
    trades = [e for e in whole if isinstance(e, Trade)]
    events = [e for e in whole if not isinstance(e, Trade)]
    fake = FakeLedger([*trades, *events])
    codes = {entry.ticker for entry in touched}

    expected = outcome(lambda: build_portfolio(fake.entries))
    got = outcome(lambda: revalidate(repo(fake), USER, codes))

    assert got == expected


def test_revalidate_reads_the_touched_tickers_once_whatever_their_number() -> None:
    fake = FakeLedger([*OTHERS, buy("ITSA4", 2), buy("PETR4", 3)])

    revalidate(repo(fake), USER, ["ITSA4", "PETR4", "ITSA4"])

    assert fake.reads == [{"ITSA4", "PETR4"}]
    # Os proventos por cota refeitos são só os dos ativos tocados, numa consulta.
    assert fake.proventos.asked == [{"ITSA4", "PETR4"}]


def test_old_codes_are_read_with_todays_code() -> None:
    fake = FakeLedger([buy("ISAE4", 2)], aliases={"TRPL4": "ISAE4"})

    entries = ledger_of_tickers(repo(fake), USER, ["TRPL4"])

    assert fake.reads == [{"ISAE4"}]
    assert entries == [buy("ISAE4", 2)]


def test_nothing_touched_reads_nothing() -> None:
    fake = FakeLedger(OTHERS)

    revalidate(repo(fake), USER, [])

    assert fake.reads == []


CANDIDATES: list[LedgerEntry] = [
    sell("ITSA4", 6, "150"),  # acima da posição salva
    buy("ITSA4", 7),
    sell("ITSA4", 7, "10"),  # day trade com o candidato acima (entra)
    split("PETR4", 3),  # sem posição
    sell("WEGE3", 2, "10"),  # day trade com a compra salva de WEGE3 (entra)
    buy("VALE3", 8),
]


def test_candidates_checked_against_the_touched_tickers_match_the_whole_ledger() -> None:
    """O extrato da B3 só confere o ledger salvo dos ativos dos candidatos."""
    saved: list[LedgerEntry] = [*OTHERS, buy("ITSA4", 2)]
    touched = {entry.ticker for entry in CANDIDATES}

    whole = apply_candidates(saved, CANDIDATES)
    restricted = apply_candidates([entry for entry in saved if entry.ticker in touched], CANDIDATES)

    assert restricted == whole
    assert whole.rejected  # o cenário tem recusas de verdade
