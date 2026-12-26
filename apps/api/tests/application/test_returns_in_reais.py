"""Rentabilidade da carteira inteira em reais, com o dólar pela PTAX de cada dia (ADR 0019),
montada com repositórios em memória (sem banco)."""

import uuid
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, cast

from carteira.application import returns as returns_cases
from carteira.application.value_history import Sources
from carteira.domain.ledger import LedgerEntry, Trade, TradeSide
from carteira.domain.money import Currency, Money

BRL, USD = Currency.BRL, Currency.USD
TODAY = date(2026, 4, 2)
RISE = date(2026, 2, 2)  # preços e PTAX sobem 10% a partir daqui
USER = uuid.uuid4()
Key = tuple[str, Currency]


def weekdays(start: date, end: date) -> list[date]:
    days = (start + timedelta(days=i) for i in range((end - start).days + 1))
    return [d for d in days if d.weekday() < 5]


class Ledger:
    def __init__(self, entries: list[LedgerEntry]) -> None:
        self.entries = entries

    def list_ledger(self, user_id: uuid.UUID) -> list[LedgerEntry]:
        return self.entries if user_id == USER else []


class Assets:
    def classes(self, user_id: uuid.UUID) -> dict[str, str]:
        return {}

    def custom_rows(self, user_id: uuid.UUID) -> list[object]:
        return []

    def assigned_custom(self, user_id: uuid.UUID) -> dict[str, uuid.UUID]:
        return {}


class Income:
    def list_events(self, user_id: uuid.UUID) -> list[object]:
        return []


class Store:
    """Cache de fechamentos em memória (o da rentabilidade lê pelo ponto)."""

    def __init__(self) -> None:
        self.prices: dict[Key, dict[date, Decimal]] = {}
        self.covered: dict[Key, tuple[date, date]] = {}

    def coverages(self, keys: Iterable[Key]) -> dict[Key, tuple[date, date]]:
        return {key: self.covered[key] for key in keys if key in self.covered}

    def closes_between(
        self, keys: Iterable[Key], start: date, end: date
    ) -> dict[str, dict[date, Decimal]]:
        return {
            t: {d: p for d, p in self.prices.get((t, c), {}).items() if start <= d <= end}
            for t, c in keys
        }

    def last_closes_at(
        self, keys: Iterable[Key], points: Iterable[date], max_stale_days: int
    ) -> dict[str, dict[date, Decimal]]:
        wanted = set(points)
        return {
            t: {d: p for d, p in self.prices.get((t, c), {}).items() if d in wanted}
            for t, c in keys
        }

    def save(
        self,
        ticker: str,
        currency: Currency,
        closes: Mapping[date, Decimal],
        covered: tuple[date, date] | None,
    ) -> None:
        self.prices.setdefault((ticker, currency), {}).update(closes)
        if covered is not None:
            self.covered[(ticker, currency)] = covered


class History:
    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        base = {"ITSA4": Decimal(10), "VOO": Decimal(500)}
        return {
            t: {
                d: base.get(t, Decimal(1)) * (Decimal("1.1") if d >= RISE else 1)
                for d in weekdays(start, end)
            }
            for t, (_c, start, end) in requests.items()
        }


class Ptax:
    def __init__(self, rates: dict[date, Decimal]) -> None:
        self.rates = rates
        self.asked: list[tuple[date, date]] = []

    def usd_sell(self, start: date, end: date) -> dict[date, Decimal]:
        self.asked.append((start, end))
        return {d: r for d, r in self.rates.items() if start <= d <= end}


class Rates:
    def rates(self, series: str, start: date, end: date) -> dict[date, Decimal]:
        return {}

    def save(self, series: str, rates: Mapping[date, Decimal]) -> None:
        return None


def buy(day: date, ticker: str, quantity: str, price: str, currency: Currency) -> Trade:
    return Trade(
        day,
        ticker,
        TradeSide.BUY,
        Decimal(quantity),
        Money(Decimal(price), currency),
        Money(Decimal(0), currency),
    )


def load(entries: list[LedgerEntry], ptax: Ptax, **kwargs: Any) -> returns_cases.Returns:
    sources = Sources(
        ledger=cast(Any, Ledger(entries)),
        assets=cast(Any, Assets()),
        income=cast(Any, Income()),
        prices=Store(),
        history=History(),
    )
    benchmarks = returns_cases.Benchmarks(rates=cast(Any, Rates()), cdi=None, ipca=None, ptax=ptax)
    return returns_cases.load_returns(
        sources, benchmarks, USER, currency=BRL, today=TODAY, **kwargs
    )


PTAX = {d: Decimal("5.5") if d >= RISE else Decimal(5) for d in weekdays(date(2025, 1, 1), TODAY)}
BOTH: list[LedgerEntry] = [
    buy(date(2026, 1, 12), "ITSA4", "100", "10.00", BRL),  # R$ 1.000 → R$ 1.100
    buy(date(2026, 1, 12), "VOO", "1", "500.00", USD),  # R$ 2.500 → R$ 3.025
]


def total(result: returns_cases.Returns) -> str:
    value = result.totals["portfolio"]
    assert value is not None
    return f"{value:.2f}"


def test_the_whole_portfolio_counts_the_dollar_by_the_ptax_of_each_day() -> None:
    result = load(BOTH, Ptax(PTAX), combined=True)

    # (1.100 + 3.025) ÷ (1.000 + 2.500): a alta do dólar conta em reais
    assert total(result) == "17.86"
    assert (result.combined, result.fx_missing) == (True, False)


def test_without_combined_only_the_reais_count_and_the_ptax_is_not_asked() -> None:
    ptax = Ptax(PTAX)

    result = load(BOTH, ptax)

    assert total(result) == "10.00"
    assert ptax.asked == []


def test_the_ptax_is_asked_in_a_fixed_window() -> None:
    ptax = Ptax(PTAX)

    load(BOTH, ptax, combined=True)

    assert ptax.asked == [(date(2001, 4, 1), TODAY)]


def test_without_ptax_the_total_is_not_made_up() -> None:
    result = load(BOTH, Ptax({}), combined=True)

    assert result.fx_missing is True
    assert (result.points, result.totals) == ([], {})


def test_without_dollars_the_ptax_is_not_asked() -> None:
    ptax = Ptax(PTAX)

    result = load(BOTH[:1], ptax, combined=True)

    assert total(result) == "10.00"
    assert result.combined is False
    assert ptax.asked == []
