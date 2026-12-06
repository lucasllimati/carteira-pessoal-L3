"""`today`: a data de hoje no fuso do app, não em UTC (virada de dia às 21h em São Paulo)."""

from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest

from carteira.api import deps


def _request(timezone_name: str) -> Any:
    settings = SimpleNamespace(app_timezone=timezone_name)
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=settings)))


def _freeze(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    class Frozen(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> "Frozen":
            return cast("Frozen", moment.astimezone(tz) if tz else moment)

    monkeypatch.setattr(deps, "datetime", Frozen)


def test_late_evening_in_sao_paulo_is_still_the_same_day(monkeypatch: pytest.MonkeyPatch) -> None:
    # 2026-01-01 02:30 UTC = 31/12/2025 23:30 em São Paulo.
    _freeze(monkeypatch, datetime(2026, 1, 1, 2, 30, tzinfo=UTC))

    assert deps.today(_request("America/Sao_Paulo")) == date(2025, 12, 31)


def test_after_midnight_in_sao_paulo_is_the_next_day(monkeypatch: pytest.MonkeyPatch) -> None:
    _freeze(monkeypatch, datetime(2026, 1, 1, 3, 30, tzinfo=UTC))

    assert deps.today(_request("America/Sao_Paulo")) == date(2026, 1, 1)


def test_an_unknown_zone_falls_back_to_brasilia_time(monkeypatch: pytest.MonkeyPatch) -> None:
    _freeze(monkeypatch, datetime(2026, 1, 1, 2, 30, tzinfo=UTC))

    assert deps.today(_request("Mars/Olympus")) == date(2025, 12, 31)
