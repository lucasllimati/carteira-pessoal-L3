"""Cache dos fechamentos públicos: busca só o que falta, nunca hoje, e falha não marca."""

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from decimal import Decimal

from carteira.application.price_history import closes_for
from carteira.domain.money import Currency

BRL = Currency.BRL
TODAY = date(2026, 3, 10)
YESTERDAY = TODAY - timedelta(days=1)
Key = tuple[str, Currency]


class MemoryStore:
    def __init__(self) -> None:
        self.prices: dict[Key, dict[date, Decimal]] = {}
        self.covered: dict[Key, tuple[date, date]] = {}

    def coverages(self, keys: Iterable[Key]) -> dict[Key, tuple[date, date]]:
        return {key: self.covered[key] for key in keys if key in self.covered}

    def closes(self, keys: Iterable[Key], start: date, end: date) -> dict[str, dict[date, Decimal]]:
        return {
            ticker: {
                d: p for d, p in self.prices.get((ticker, cur), {}).items() if start <= d <= end
            }
            for ticker, cur in keys
        }

    def save(
        self,
        ticker: str,
        currency: Currency,
        closes: Mapping[date, Decimal],
        covered: tuple[date, date],
    ) -> None:
        key = (ticker, currency)
        self.prices.setdefault(key, {}).update(closes)
        old = self.covered.get(key)
        self.covered[key] = (
            covered if old is None else (min(old[0], covered[0]), max(old[1], covered[1]))
        )


class FakeHistory:
    def __init__(self, fail: bool = False) -> None:
        self.asked: list[dict[str, tuple[Currency, date, date]]] = []
        self.fail = fail

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.append(dict(requests))
        if self.fail:
            return dict.fromkeys(requests)
        # Um preço por dia pedido, e também um de hoje (que nunca pode ser guardado).
        return {
            ticker: {start + timedelta(days=i): Decimal(10) for i in range((end - start).days + 1)}
            | {TODAY: Decimal(99)}
            for ticker, (_currency, start, end) in requests.items()
        }


def test_first_visit_fetches_from_ten_days_before_the_first_trade_until_yesterday() -> None:
    store, provider = MemoryStore(), FakeHistory()

    result = closes_for(store, provider, {"ITSA4": (BRL, date(2026, 3, 1))}, TODAY)

    assert provider.asked == [{"ITSA4": (BRL, date(2026, 2, 19), YESTERDAY)}]
    assert max(result["ITSA4"]) == YESTERDAY
    assert TODAY not in store.prices[("ITSA4", BRL)]


def test_second_visit_on_the_same_day_does_not_ask_again() -> None:
    store, provider = MemoryStore(), FakeHistory()
    closes_for(store, provider, {"ITSA4": (BRL, date(2026, 3, 1))}, TODAY)

    closes_for(store, provider, {"ITSA4": (BRL, date(2026, 3, 1))}, TODAY)

    assert len(provider.asked) == 1


def test_only_the_missing_head_or_tail_is_asked() -> None:
    store, provider = MemoryStore(), FakeHistory()
    closes_for(store, provider, {"ITSA4": (BRL, date(2026, 3, 1))}, TODAY)

    closes_for(store, provider, {"ITSA4": (BRL, date(2026, 2, 1))}, TODAY)  # compra antiga lançada
    closes_for(store, provider, {"ITSA4": (BRL, date(2026, 2, 1))}, TODAY + timedelta(days=2))

    assert provider.asked[1:] == [
        {"ITSA4": (BRL, date(2026, 1, 22), date(2026, 2, 18))},
        {"ITSA4": (BRL, TODAY, TODAY + timedelta(days=1))},
    ]


def test_failure_is_not_marked_as_fetched() -> None:
    store, failing = MemoryStore(), FakeHistory(fail=True)
    closes_for(store, failing, {"ITSA4": (BRL, date(2026, 3, 1))}, TODAY)

    working = FakeHistory()
    closes_for(store, working, {"ITSA4": (BRL, date(2026, 3, 1))}, TODAY)

    assert store.covered == {("ITSA4", BRL): (date(2026, 2, 19), YESTERDAY)}
    assert len(working.asked) == 1


def test_without_permission_only_the_stored_closes_are_used() -> None:
    store = MemoryStore()
    store.save("ITSA4", BRL, {date(2026, 3, 2): Decimal(11)}, (date(2026, 3, 2), date(2026, 3, 2)))

    result = closes_for(store, None, {"ITSA4": (BRL, date(2026, 3, 1))}, TODAY)

    assert result == {"ITSA4": {date(2026, 3, 2): Decimal(11)}}


def test_asset_bought_today_needs_no_history_yet() -> None:
    provider = FakeHistory()

    closes_for(MemoryStore(), provider, {"ITSA4": (BRL, TODAY + timedelta(days=10))}, TODAY)

    assert provider.asked == []
