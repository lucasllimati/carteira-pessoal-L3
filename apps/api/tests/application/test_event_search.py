"""Busca de eventos (ADR 0031): junta as fontes, só manda códigos e avisa o que falhou."""

from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import date
from decimal import Decimal
from fractions import Fraction

from carteira.application.event_search import EventSearch, SearchInput, search
from carteira.application.income_auto import Wanted
from carteira.domain.income_auto import AnnouncementFetch
from carteira.domain.ledger import CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.event_search import PublicEvent

BRL, USD = Currency.BRL, Currency.USD
TODAY = date(2026, 12, 24)
OFFICIAL = PublicEvent(
    "ITSA4", date(2025, 12, 19), Fraction("1.02"), CorporateEventKind.BONUS, sure=True
)


class FakeB3:
    def __init__(self, fetched: AnnouncementFetch) -> None:
        self.fetched = fetched
        self.asked: list[str] = []

    def announcements(self, *, companies: Iterable[str], funds: Iterable[str]) -> AnnouncementFetch:
        self.asked = [*sorted(companies), *sorted(funds)]
        return self.fetched


class FakeHistory:
    def __init__(self, found: dict[str, list[tuple[date, Fraction]] | None]) -> None:
        self.found = found
        self.asked: Mapping[str, Currency] = {}

    def splits(
        self, assets: Mapping[str, Currency]
    ) -> dict[str, list[tuple[date, Fraction]] | None]:
        self.asked = assets
        return self.found


def data(*tickers: tuple[str, Currency]) -> SearchInput:
    day = date(2023, 1, 2)
    return SearchInput(
        {
            t: [Trade(day, t, TradeSide.BUY, Decimal(73), Money(Decimal(10), c), Money.zero(c))]
            for t, c in tickers
        },
        dict(tickers),
        Wanted(companies=frozenset(t[:4] for t, c in tickers if c is BRL), funds=frozenset()),
    )


def run(
    source: SearchInput, history: FakeHistory, b3: AnnouncementFetch | None = None
) -> tuple[EventSearch, FakeB3]:
    announced = FakeB3(b3 or AnnouncementFetch(events=[OFFICIAL]))
    return search(source, announced, history, today=TODAY), announced


def test_history_and_official_together_give_both_years() -> None:
    history = FakeHistory(
        {
            "ITSA4": [
                (date(2024, 12, 3), Fraction("1.05")),
                (date(2025, 12, 19), Fraction("1.02")),
            ]
        }
    )
    result, announced = run(data(("ITSA4", BRL)), history)
    assert [(i.event.ex_date, i.quantity, i.event.sure) for i in result.items] == [
        (date(2024, 12, 3), Decimal(3), False),
        (date(2025, 12, 19), Decimal(1), True),
    ]
    assert (result.failed, result.skipped, result.official) == ([], [], True)
    assert announced.asked == ["ITSA"]
    assert history.asked == {"ITSA4": BRL}  # nem a data da primeira compra


def test_one_source_down_does_not_hide_the_other() -> None:
    result, _ = run(data(("ITSA4", BRL)), FakeHistory({"ITSA4": None}))
    assert [i.event for i in result.items] == [OFFICIAL]
    assert result.failed == ["ITSA4"]
    history = FakeHistory({"ITSA4": [(date(2024, 12, 3), Fraction("1.05"))]})
    for down in (AnnouncementFetch(failed=["ITSA"]), AnnouncementFetch(events_failed=["ITSA"])):
        result, _ = run(data(("ITSA4", BRL)), history, down)
        assert (len(result.items), result.official) == (1, False)


def test_foreign_assets_only_ask_the_history() -> None:
    history = FakeHistory({"AAPL": [(date(2024, 8, 30), Fraction(4))]})
    result, announced = run(data(("AAPL", USD)), history, AnnouncementFetch())
    assert announced.asked == []
    assert [(i.quantity, i.currency) for i in result.items] == [(Decimal(219), USD)]


def test_an_empty_portfolio_asks_nobody() -> None:
    history = FakeHistory({})
    result, announced = run(data(), history)
    assert (result.items, announced.asked, history.asked) == ([], [], {})


def test_an_asset_that_does_not_close_does_not_hide_the_others() -> None:
    source = data(("ITSA4", BRL), ("KLBN4", BRL))
    day = date(2023, 6, 1)
    zero = Money.zero(BRL)
    sale = Trade(day, "KLBN4", TradeSide.SELL, Decimal(100), Money(Decimal(10), BRL), zero)
    entries = {**source.entries, "KLBN4": [*source.entries["KLBN4"], sale]}
    history = FakeHistory({t: [(date(2024, 12, 3), Fraction("1.05"))] for t in entries})
    result, _ = run(replace(source, entries=entries), history, AnnouncementFetch())
    assert [(i.event.ticker, i.quantity) for i in result.items] == [("ITSA4", Decimal(3))]
    assert result.failed == ["KLBN4"]
