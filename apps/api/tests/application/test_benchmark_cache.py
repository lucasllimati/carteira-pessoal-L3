"""Cache das taxas do CDI: busca só o que falta e guarda só dias publicados."""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal

from carteira.application.benchmark import CDI, cdi_rates


class MemoryRepo:
    def __init__(self, stored: Mapping[date, Decimal] | None = None) -> None:
        self.stored = dict(stored or {})

    def rates(self, series: str, start: date, end: date) -> dict[date, Decimal]:
        assert series == CDI
        return {d: r for d, r in self.stored.items() if start <= d <= end}

    def save(self, series: str, rates: Mapping[date, Decimal]) -> None:
        assert series == CDI
        for day, rate in rates.items():
            self.stored.setdefault(day, rate)


class FakeProvider:
    def __init__(self) -> None:
        self.asked: list[tuple[date, date]] = []

    def daily_cdi(self, start: date, end: date) -> dict[date, Decimal]:
        self.asked.append((start, end))
        days = (end - start).days + 1
        return {date.fromordinal(start.toordinal() + i): Decimal("0.05") for i in range(days)}


TODAY = date(2026, 1, 20)


def test_fetches_everything_once_and_then_only_the_tail() -> None:
    repo, provider = MemoryRepo(), FakeProvider()

    first = cdi_rates(repo, provider, date(2026, 1, 5), date(2026, 1, 10), TODAY)  # type: ignore[arg-type]
    cdi_rates(repo, provider, date(2026, 1, 5), date(2026, 1, 15), TODAY)  # type: ignore[arg-type]

    assert len(first) == 6
    assert provider.asked == [
        (date(2026, 1, 5), date(2026, 1, 10)),
        (date(2026, 1, 11), date(2026, 1, 15)),
    ]


def test_never_asks_for_today_or_later() -> None:
    repo, provider = MemoryRepo(), FakeProvider()

    cdi_rates(repo, provider, date(2026, 1, 15), date(2026, 3, 1), TODAY)  # type: ignore[arg-type]

    assert provider.asked == [(date(2026, 1, 15), date(2026, 1, 19))]
    assert max(repo.stored) == date(2026, 1, 19)


def test_without_provider_uses_only_what_is_stored() -> None:
    repo = MemoryRepo({date(2026, 1, 6): Decimal("0.04")})

    rates = cdi_rates(repo, None, date(2026, 1, 1), date(2026, 1, 10), TODAY)  # type: ignore[arg-type]

    assert rates == {date(2026, 1, 6): Decimal("0.04")}


def test_a_hole_in_the_middle_of_the_cache_is_fetched_too() -> None:
    stored = {date(2025, 1, d): Decimal("0.05") for d in range(2, 11)}
    stored |= {date(2026, 1, d): Decimal("0.05") for d in range(5, 16)}
    repo, provider = MemoryRepo(stored), FakeProvider()

    cdi_rates(repo, provider, date(2025, 1, 2), date(2026, 1, 15), TODAY)  # type: ignore[arg-type]

    assert provider.asked == [(date(2025, 1, 11), date(2026, 1, 4))]
