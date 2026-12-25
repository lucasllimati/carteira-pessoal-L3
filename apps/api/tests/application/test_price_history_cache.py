"""Cache dos fechamentos públicos: série inteira desde uma data fixa (nada de quem
pede), só o que falta depois, nunca hoje, falha não marca e leitura só perto dos pontos."""

from collections.abc import Iterable, Iterator, Mapping
from datetime import date, timedelta
from decimal import Decimal

import pytest

from carteira.application import price_history
from carteira.application.price_history import HISTORY_START, SPARSE_POINTS, closes_for
from carteira.domain.money import Currency

BRL = Currency.BRL
TODAY = date(2026, 3, 10)
YESTERDAY = TODAY - timedelta(days=1)
Key = tuple[str, Currency]


class MemoryStore:
    def __init__(self) -> None:
        self.prices: dict[Key, dict[date, Decimal]] = {}
        self.covered: dict[Key, tuple[date, date]] = {}
        self.read_days: list[date] = []
        self.read_points: list[date] = []

    def coverages(self, keys: Iterable[Key]) -> dict[Key, tuple[date, date]]:
        return {key: self.covered[key] for key in keys if key in self.covered}

    def closes_between(
        self, keys: Iterable[Key], start: date, end: date
    ) -> dict[str, dict[date, Decimal]]:
        self.read_days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        return {
            ticker: {
                d: p for d, p in self.prices.get((ticker, cur), {}).items() if start <= d <= end
            }
            for ticker, cur in keys
        }

    def last_closes_at(
        self, keys: Iterable[Key], points: Iterable[date], max_stale_days: int
    ) -> dict[str, dict[date, Decimal]]:
        self.read_points = sorted(set(points))
        result: dict[str, dict[date, Decimal]] = {}
        for ticker, cur in keys:
            series = self.prices.get((ticker, cur), {})
            found: dict[date, Decimal] = {}
            for point in self.read_points:
                near = [d for d in series if point - timedelta(days=max_stale_days) <= d <= point]
                if near:
                    found[max(near)] = series[max(near)]
            result[ticker] = found
        return result

    def save(
        self,
        ticker: str,
        currency: Currency,
        closes: Mapping[date, Decimal],
        covered: tuple[date, date] | None,
    ) -> None:
        key = (ticker, currency)
        self.prices.setdefault(key, {}).update(closes)
        if covered is None:
            return
        old = self.covered.get(key)
        self.covered[key] = (
            covered if old is None else (min(old[0], covered[0]), max(old[1], covered[1]))
        )


class FakeHistory:
    """Um fechamento de 10 por dia pedido (até `published_until`) e um de hoje, que
    nunca pode ser guardado."""

    def __init__(
        self, fail: bool = False, published_until: date | None = None, empty: bool = False
    ) -> None:
        self.asked: list[dict[str, tuple[Currency, date, date]]] = []
        self.fail = fail
        self.published_until = published_until
        self.empty = empty

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.append(dict(requests))
        if self.fail:
            return dict.fromkeys(requests)
        last = self.published_until
        result: dict[str, dict[date, Decimal] | None] = {}
        for ticker, (_currency, start, end) in requests.items():
            days = (start + timedelta(days=i) for i in range((end - start).days + 1))
            prices = {
                d: Decimal(10) for d in days if not self.empty and (last is None or d <= last)
            }
            prices[TODAY] = Decimal(99)
            result[ticker] = prices
        return result


POINTS = [date(2026, 1, 31), date(2026, 2, 28), TODAY]
OPEN = {"ITSA4": (BRL, None)}


@pytest.fixture(autouse=True)
def _no_empty_answers() -> Iterator[None]:
    price_history.EMPTY_ANSWERS.clear()
    price_history.RECENT_ANSWERS.clear()
    yield
    price_history.EMPTY_ANSWERS.clear()
    price_history.RECENT_ANSWERS.clear()


def test_first_visit_asks_the_whole_series_from_a_fixed_date_until_yesterday() -> None:
    store, provider = MemoryStore(), FakeHistory()

    closes_for(store, provider, OPEN, POINTS, TODAY)

    # A data de início não depende de quem pede (nada da primeira compra da pessoa).
    assert provider.asked == [{"ITSA4": (BRL, HISTORY_START, YESTERDAY)}]
    assert TODAY not in store.prices[("ITSA4", BRL)]


def test_second_visit_on_the_same_day_does_not_ask_again() -> None:
    store, provider = MemoryStore(), FakeHistory()
    closes_for(store, provider, OPEN, POINTS, TODAY)

    closes_for(store, provider, OPEN, POINTS, TODAY)

    assert len(provider.asked) == 1


def test_later_visits_only_ask_the_missing_tail() -> None:
    store, provider = MemoryStore(), FakeHistory()
    closes_for(store, provider, OPEN, POINTS, TODAY)

    later = TODAY + timedelta(days=5)
    closes_for(store, provider, OPEN, POINTS, later)

    assert provider.asked[1] == {"ITSA4": (BRL, TODAY, later - timedelta(days=1))}


def test_failure_is_not_marked_as_fetched() -> None:
    store = MemoryStore()
    closes_for(store, FakeHistory(fail=True), OPEN, POINTS, TODAY)

    working = FakeHistory()
    closes_for(store, working, OPEN, POINTS, TODAY)

    assert store.covered == {("ITSA4", BRL): (HISTORY_START, YESTERDAY)}
    assert len(working.asked) == 1


def test_without_permission_only_the_stored_closes_are_used() -> None:
    store = MemoryStore()
    store.save("ITSA4", BRL, {date(2026, 1, 30): Decimal(11)}, None)

    result = closes_for(store, None, OPEN, POINTS, TODAY)

    assert result == {"ITSA4": {date(2026, 1, 30): Decimal(11)}}


def test_sold_asset_only_needs_closes_until_the_sale() -> None:
    provider = FakeHistory()

    closes_for(MemoryStore(), provider, {"ITSA4": (BRL, date(2025, 6, 30))}, POINTS, TODAY)

    assert provider.asked == [{"ITSA4": (BRL, HISTORY_START, date(2025, 6, 30))}]


def test_recent_days_without_a_published_close_are_asked_again() -> None:
    store = MemoryStore()
    late = FakeHistory(published_until=TODAY - timedelta(days=5))

    closes_for(store, late, OPEN, POINTS, TODAY)

    # Até 3 dias atrás vale como publicado; depois, só até o último fechamento que veio.
    assert store.covered[("ITSA4", BRL)] == (HISTORY_START, TODAY - timedelta(days=3))


def test_coverage_that_starts_late_is_completed_without_asking_the_middle() -> None:
    store, provider = MemoryStore(), FakeHistory()
    store.covered[("ITSA4", BRL)] = (date(2020, 1, 1), YESTERDAY)

    closes_for(store, provider, OPEN, POINTS, TODAY)

    assert provider.asked == [{"ITSA4": (BRL, HISTORY_START, date(2019, 12, 31))}]


def test_the_daily_part_is_read_as_one_range_ending_yesterday() -> None:
    """Muitos pontos dos últimos 5 anos (a série): um intervalo do primeiro ponto (10 dias
    antes) até o último."""
    store = MemoryStore()
    days = [date(2025, 11, 1) + timedelta(days=i) for i in range(SPARSE_POINTS + 1)]

    closes_for(store, None, OPEN, days, TODAY)

    assert store.read_days[0] == days[0] - timedelta(days=10)
    assert store.read_days[-1] == days[-1]
    assert store.read_points == []


def test_a_few_recent_points_read_only_the_close_at_each_one() -> None:
    """Poucos pontos espalhados (datas das negociações, DE-3): o fechamento de cada um, sem
    ler o intervalo diário inteiro entre o primeiro e o último."""
    store = MemoryStore()
    store.save("ITSA4", BRL, {date(2022, 3, 3): Decimal(9), date(2026, 1, 30): Decimal(11)}, None)
    points = [date(2022, 3, 3), date(2026, 1, 30)]

    result = closes_for(store, None, OPEN, points, TODAY)

    assert store.read_days == []
    assert store.read_points == points
    assert result["ITSA4"] == {date(2022, 3, 3): Decimal(9), date(2026, 1, 30): Decimal(11)}


def test_the_weekly_part_reads_only_the_last_close_at_each_point() -> None:
    """Pontos antigos (semanais): só o último fechamento até cada um, nunca o histórico."""
    store = MemoryStore()
    old = [date(2015, 1, 9), date(2015, 1, 16)]

    closes_for(store, None, OPEN, old, TODAY)

    assert store.read_points == old
    assert store.read_days == []


def test_an_empty_answer_is_not_asked_again_on_the_same_day() -> None:
    # Ativo deslistado: o provedor responde, mas sem nenhum fechamento (DE-5).
    store, provider = MemoryStore(), FakeHistory(empty=True)
    closes_for(store, provider, OPEN, POINTS, TODAY)

    closes_for(store, provider, OPEN, POINTS, TODAY)

    assert len(provider.asked) == 1
    assert store.covered == {}  # nada vira "sem dados" para sempre


def test_an_empty_answer_is_asked_again_the_next_day() -> None:
    store, provider = MemoryStore(), FakeHistory(empty=True)
    closes_for(store, provider, OPEN, POINTS, TODAY)

    closes_for(store, provider, OPEN, POINTS, TODAY + timedelta(days=1))

    assert len(provider.asked) == 2


def test_an_empty_recent_tail_is_asked_again_only_after_a_while(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Fim de semana, feriado ou atraso do provedor: o vazio não é deslistagem, mas também
    # não vale perguntar por todos os ativos a cada tela aberta.
    clock = [1000.0]
    monkeypatch.setattr(price_history.time, "monotonic", lambda: clock[0])
    store, provider = MemoryStore(), FakeHistory(empty=True)
    store.covered[("ITSA4", BRL)] = (HISTORY_START, TODAY - timedelta(days=2))
    closes_for(store, provider, OPEN, POINTS, TODAY)

    closes_for(store, provider, OPEN, POINTS, TODAY)
    assert len(provider.asked) == 1

    clock[0] += price_history.RETRY_SECONDS
    closes_for(store, provider, OPEN, POINTS, TODAY)
    assert len(provider.asked) == 2


def test_a_new_day_is_asked_even_right_after_an_empty_tail() -> None:
    store, provider = MemoryStore(), FakeHistory(empty=True)
    store.covered[("ITSA4", BRL)] = (HISTORY_START, TODAY - timedelta(days=2))
    closes_for(store, provider, OPEN, POINTS, TODAY)

    closes_for(store, provider, OPEN, POINTS, TODAY + timedelta(days=1))

    assert len(provider.asked) == 2


def test_the_form_lookup_neither_uses_nor_records_empty_answers() -> None:
    store, provider = MemoryStore(), FakeHistory(empty=True)

    for _ in range(2):
        closes_for(store, provider, OPEN, POINTS, TODAY, remember_empty=False)

    assert len(provider.asked) == 2
    assert price_history.EMPTY_ANSWERS == {}
