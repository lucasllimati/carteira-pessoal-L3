"""Faixa de preço dos ativos da carteira e da lista de acompanhamento: quais ativos entram,
o que vai ao provedor, o cache e o isolamento entre pessoas (repositórios em memória)."""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import pytest

from carteira.application.price_ranges import (
    MAX_RANGE_TICKERS,
    RangeSources,
    TooManyRangeAssetsError,
    load_price_ranges,
)
from carteira.application.price_trends import load_price_trends
from carteira.domain.ledger import LedgerEntry, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.price_range import Unavailable

BRL, USD = Currency.BRL, Currency.USD
TODAY = date(2026, 12, 23)
ANA, BIA = uuid.uuid4(), uuid.uuid4()
Key = tuple[str, Currency]


def trade(ticker: str, side: TradeSide, day: str, currency: Currency = BRL) -> Trade:
    return Trade(
        trade_date=date.fromisoformat(day),
        ticker=ticker,
        side=side,
        quantity=Decimal(10),
        unit_price=Money(Decimal(10), currency),
        fees=Money(Decimal(0), currency),
    )


@dataclass(frozen=True)
class Watched:
    ticker: str
    currency: str


class Ledger:
    def __init__(self, entries: Mapping[uuid.UUID, list[LedgerEntry]]) -> None:
        self.entries = entries

    def list_ledger(self, user_id: uuid.UUID) -> list[LedgerEntry]:
        return list(self.entries.get(user_id, []))


class Watchlist:
    def __init__(self, rows: Mapping[uuid.UUID, list[Watched]]) -> None:
        self.rows = rows

    def list_rows(self, user_id: uuid.UUID) -> Sequence[Watched]:
        return self.rows.get(user_id, [])


class Store:
    def __init__(self) -> None:
        self.prices: dict[Key, dict[date, Decimal]] = {}
        self.covered: dict[Key, tuple[date, date]] = {}

    def coverages(self, keys: Iterable[Key]) -> dict[Key, tuple[date, date]]:
        return {key: self.covered[key] for key in keys if key in self.covered}

    def closes_between(
        self, keys: Iterable[Key], start: date, end: date
    ) -> dict[str, dict[date, Decimal]]:
        return {
            ticker: {
                d: p for d, p in self.prices.get((ticker, cur), {}).items() if start <= d <= end
            }
            for ticker, cur in keys
        }

    def last_closes_at(
        self, keys: Iterable[Key], points: Iterable[date], max_stale_days: int
    ) -> dict[str, dict[date, Decimal]]:
        raise AssertionError("a faixa lê um intervalo diário, não pontos soltos")

    def save(
        self,
        ticker: str,
        currency: Currency,
        closes: Mapping[date, Decimal],
        covered: tuple[date, date] | None,
    ) -> None:
        key = (ticker, currency)
        self.prices.setdefault(key, {}).update(closes)
        if covered is not None:
            self.covered[key] = covered


class History:
    """Fechamento de 11 todo dia para os códigos que conhece; os outros voltam sem resposta."""

    def __init__(self, known: Iterable[str]) -> None:
        self.known = set(known)
        self.asked: list[dict[str, tuple[Currency, date, date]]] = []

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.append(dict(requests))
        return {
            ticker: (
                {start + timedelta(days=i): Decimal(11) for i in range((end - start).days + 1)}
                if ticker in self.known
                else None
            )
            for ticker, (_currency, start, end) in requests.items()
        }


def sources(
    ledger: Mapping[uuid.UUID, list[LedgerEntry]],
    watch: Mapping[uuid.UUID, list[Watched]],
    history: History,
    store: Store | None = None,
) -> RangeSources:
    return RangeSources(Ledger(ledger), Watchlist(watch), store or Store(), history)


def tickers(found: list) -> list[str]:  # type: ignore[type-arg]
    return [asset.ticker for asset in found]


def test_open_positions_and_watched_assets_of_the_currency_come_sorted() -> None:
    ledger = {
        ANA: [
            trade("ITSA4", TradeSide.BUY, "2026-01-10"),
            trade("BBAS3", TradeSide.BUY, "2026-01-10"),
            trade("VOO", TradeSide.BUY, "2026-01-10", USD),
        ]
    }
    watch = {ANA: [Watched("TAEE11", "BRL"), Watched("AAPL", "USD")]}
    history = History(["ITSA4", "BBAS3", "TAEE11", "VOO", "AAPL"])

    found = load_price_ranges(sources(ledger, watch, history), ANA, currency=BRL, today=TODAY)

    assert tickers(found) == ["BBAS3", "ITSA4", "TAEE11"]
    assert tickers(
        load_price_ranges(sources(ledger, watch, history), ANA, currency=USD, today=TODAY)
    ) == [
        "AAPL",
        "VOO",
    ]


def test_a_sold_asset_is_not_an_opportunity() -> None:
    ledger = {
        ANA: [
            trade("ITSA4", TradeSide.BUY, "2026-01-10"),
            trade("ITSA4", TradeSide.SELL, "2026-02-10"),
            trade("BBAS3", TradeSide.BUY, "2026-01-10"),
        ]
    }

    found = load_price_ranges(
        sources(ledger, {}, History(["ITSA4", "BBAS3"])), ANA, currency=BRL, today=TODAY
    )

    assert tickers(found) == ["BBAS3"]


def test_an_asset_both_held_and_watched_appears_once() -> None:
    ledger = {ANA: [trade("ITSA4", TradeSide.BUY, "2026-01-10")]}
    watch = {ANA: [Watched("ITSA4", "BRL")]}

    found = load_price_ranges(
        sources(ledger, watch, History(["ITSA4"])), ANA, currency=BRL, today=TODAY
    )

    assert tickers(found) == ["ITSA4"]


def test_the_windows_come_from_the_cached_closes() -> None:
    ledger = {ANA: [trade("ITSA4", TradeSide.BUY, "2026-01-10")]}

    found = load_price_ranges(
        sources(ledger, {}, History(["ITSA4"])), ANA, currency=BRL, today=TODAY
    )

    windows = found[0].windows
    assert [w.days for w in windows] == [30, 60, 90, 120, 180, 365]
    for window in windows:
        assert window.unavailable is None
        assert window.average == Decimal("11.00")
        assert window.low == window.high == Decimal(11)
    assert windows[0].sessions == 30
    assert windows[5].sessions == 365


def test_only_the_codes_go_to_the_provider_and_never_today() -> None:
    ledger = {ANA: [trade("ITSA4", TradeSide.BUY, "2026-01-10")]}
    watch = {ANA: [Watched("TAEE11", "BRL")]}
    history = History(["ITSA4", "TAEE11"])

    load_price_ranges(sources(ledger, watch, history), ANA, currency=BRL, today=TODAY)

    asked = history.asked[0]
    assert set(asked) == {"ITSA4", "TAEE11"}
    for currency, start, end in asked.values():
        assert currency is BRL
        assert end < TODAY  # o fechamento de hoje ainda não existe
        assert start == date(2000, 1, 1)  # a série inteira, igual para todos (ADR 0006)


def test_an_asset_the_provider_knows_nothing_about_is_left_out() -> None:
    ledger = {
        ANA: [
            trade("ITSA4", TradeSide.BUY, "2026-01-10"),
            trade("XXXX3", TradeSide.BUY, "2026-01-10"),
        ]
    }

    found = load_price_ranges(
        sources(ledger, {}, History(["ITSA4"])), ANA, currency=BRL, today=TODAY
    )

    assert tickers(found) == ["ITSA4"]


def test_a_recent_asset_keeps_the_short_windows_and_refuses_the_long_ones() -> None:
    ledger = {ANA: [trade("NEW3", TradeSide.BUY, "2026-12-01")]}
    store = Store()
    store.prices[("NEW3", BRL)] = {TODAY - timedelta(days=n): Decimal(10) for n in range(1, 41)}
    store.covered[("NEW3", BRL)] = (date(2000, 1, 1), TODAY - timedelta(days=1))

    found = load_price_ranges(
        sources(ledger, {}, History([]), store), ANA, currency=BRL, today=TODAY
    )

    by_days = {w.days: w for w in found[0].windows}
    assert by_days[30].unavailable is None
    assert by_days[60].unavailable is Unavailable.SHORT_HISTORY
    assert by_days[120].unavailable is Unavailable.SHORT_HISTORY


def _stale_store(ticker: str, last_close: date) -> Store:
    """Fechamentos de outra pessoa, guardados até `last_close` e já cobertos até ali."""
    store = Store()
    store.prices[(ticker, BRL)] = {last_close - timedelta(days=n): Decimal(10) for n in range(130)}
    store.covered[(ticker, BRL)] = (date(2000, 1, 1), last_close)
    return store


def test_cached_closes_the_provider_could_not_refresh_are_not_shown() -> None:
    # Provedor sem resposta e cache parado há semanas (ou de outra pessoa): sem faixa, em vez
    # de uma "média dos últimos 90 dias" feita de fechamentos antigos.
    ledger = {ANA: [trade("ITSA4", TradeSide.BUY, "2026-01-10")]}
    store = _stale_store("ITSA4", TODAY - timedelta(days=40))

    found = load_price_ranges(
        sources(ledger, {}, History([]), store), ANA, currency=BRL, today=TODAY
    )

    assert found == []


def test_a_cache_without_coverage_is_not_shown_either() -> None:
    ledger = {ANA: [trade("ITSA4", TradeSide.BUY, "2026-01-10")]}
    store = _stale_store("ITSA4", TODAY - timedelta(days=1))
    store.covered.clear()  # há fechamentos, mas ninguém registrou o que foi pedido

    found = load_price_ranges(
        sources(ledger, {}, History([]), store), ANA, currency=BRL, today=TODAY
    )

    assert found == []


@pytest.mark.parametrize(("days_ago", "shown"), [(1, True), (4, True), (7, True), (8, False)])
def test_the_cache_may_lag_by_a_long_holiday(days_ago: int, shown: bool) -> None:
    ledger = {ANA: [trade("ITSA4", TradeSide.BUY, "2026-01-10")]}
    store = _stale_store("ITSA4", TODAY - timedelta(days=days_ago))

    found = load_price_ranges(
        sources(ledger, {}, History([]), store), ANA, currency=BRL, today=TODAY
    )

    assert (tickers(found) == ["ITSA4"]) is shown


def test_no_assets_means_no_provider_call() -> None:
    history = History(["ITSA4"])

    assert load_price_ranges(sources({}, {}, history), ANA, currency=BRL, today=TODAY) == []
    assert history.asked == []


def test_one_person_never_sees_the_assets_of_another() -> None:
    ledger = {ANA: [trade("ITSA4", TradeSide.BUY, "2026-01-10")]}
    watch = {ANA: [Watched("TAEE11", "BRL")]}
    history = History(["ITSA4", "TAEE11", "BBAS3"])
    shared = sources(ledger | {BIA: [trade("BBAS3", TradeSide.BUY, "2026-01-10")]}, watch, history)

    assert tickers(load_price_ranges(shared, BIA, currency=BRL, today=TODAY)) == ["BBAS3"]
    assert tickers(load_price_ranges(shared, ANA, currency=BRL, today=TODAY)) == ["ITSA4", "TAEE11"]
    assert "BBAS3" not in history.asked[1]  # nem o código dela foi ao provedor no pedido da Ana


def test_too_many_assets_are_refused_before_asking_the_provider() -> None:
    codes = [f"AB{n:03d}" for n in range(MAX_RANGE_TICKERS + 1)]
    watch = {ANA: [Watched(code, "BRL") for code in codes]}
    history = History(codes)

    with pytest.raises(TooManyRangeAssetsError):
        load_price_ranges(sources({}, watch, history), ANA, currency=BRL, today=TODAY)

    assert history.asked == []


def trends(
    ledger: Ledger, history: History, user: uuid.UUID, currency: Currency = BRL
) -> list[str]:
    found = load_price_trends(
        ledger, Store(), history, user, currency=currency, chart=30, today=TODAY
    )
    return list(found)


def test_trends_only_open_assets_of_the_currency_and_only_their_codes_go_out() -> None:
    ledger = Ledger(
        {
            ANA: [
                trade("ITSA4", TradeSide.BUY, "2026-01-10"),
                trade("BBAS3", TradeSide.BUY, "2026-01-10"),
                trade("BBAS3", TradeSide.SELL, "2026-02-10"),
                trade("VOO", TradeSide.BUY, "2026-01-10", USD),
            ]
        }
    )
    history = History(["ITSA4", "BBAS3", "VOO"])

    assert trends(ledger, history, ANA) == ["ITSA4"]
    assert set(history.asked[0]) == {"ITSA4"}
    assert history.asked[0]["ITSA4"][2] == TODAY - timedelta(days=1)  # nunca o dia de hoje
    assert trends(ledger, history, ANA, USD) == ["VOO"]


def test_trends_another_person_gets_nothing_and_nothing_is_asked() -> None:
    ledger = Ledger({ANA: [trade("ITSA4", TradeSide.BUY, "2026-01-10")]})
    history = History(["ITSA4"])

    assert trends(ledger, history, BIA) == []
    assert history.asked == []


def test_trends_an_asset_the_provider_does_not_know_is_left_out() -> None:
    ledger = Ledger(
        {
            ANA: [
                trade("ITSA4", TradeSide.BUY, "2026-01-10"),
                trade("XPTO3", TradeSide.BUY, "2026-01-10"),
            ]
        }
    )

    assert trends(ledger, History(["ITSA4"]), ANA) == ["ITSA4"]


def test_trends_the_trend_uses_the_closes_of_the_asset() -> None:
    ledger = Ledger({ANA: [trade("ITSA4", TradeSide.BUY, "2026-01-10")]})

    found = load_price_trends(
        ledger, Store(), History(["ITSA4"]), ANA, currency=BRL, chart=30, today=TODAY
    )

    assert found["ITSA4"].last[1] == Decimal(11)
    assert {c.change_pct for c in found["ITSA4"].changes} == {Decimal("0.00")}


def test_trends_too_many_assets_are_refused() -> None:
    entries = [trade(f"AB{n}", TradeSide.BUY, "2026-01-10") for n in range(MAX_RANGE_TICKERS + 1)]

    with pytest.raises(TooManyRangeAssetsError):
        trends(Ledger({ANA: list(entries)}), History([]), ANA)
