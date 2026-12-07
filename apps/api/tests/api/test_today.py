"""`today`: a data de hoje no fuso do app, não em UTC (virada de dia às 21h em São Paulo)."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from carteira.api import deps

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
# 22h em São Paulo (UTC-3) de 31/12/2026 = 01h de 1º/1/2027 em UTC: o dia já virou em UTC.
TEN_PM_IN_SAO_PAULO = datetime(2027, 1, 1, 1, 0, tzinfo=UTC)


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


def test_ten_pm_in_sao_paulo_is_still_the_same_day(monkeypatch: pytest.MonkeyPatch) -> None:
    _freeze(monkeypatch, TEN_PM_IN_SAO_PAULO)

    assert TEN_PM_IN_SAO_PAULO.date() == date(2027, 1, 1)  # em UTC já é o dia seguinte
    assert deps.today(_request("America/Sao_Paulo")) == date(2026, 12, 31)


class _AskedPtax:
    def __init__(self) -> None:
        self.asked: list[tuple[date, date]] = []

    def usd_sell(self, start: date, end: date) -> dict[date, Decimal]:
        self.asked.append((start, end))
        return {date(2026, 12, 30): Decimal("5.40")}


@pytest.fixture
def asked_ptax(api: TestClient) -> Iterator[_AskedPtax]:
    """Provedor falso da PTAX que anota o período pedido. `today` não é substituído: a
    rota usa a dependência de verdade com o relógio congelado."""
    fake = _AskedPtax()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[deps.get_ptax_provider] = lambda: fake
    yield fake
    overrides.pop(deps.get_ptax_provider, None)


@pytest.mark.integration
def test_a_route_at_ten_pm_uses_the_sao_paulo_business_date(
    api: TestClient, asked_ptax: _AskedPtax, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201
    _freeze(monkeypatch, TEN_PM_IN_SAO_PAULO)

    response = api.get("/market/ptax", headers=WEB)

    assert response.status_code == 200
    # O fim do período é o dia de São Paulo (31/12), não o de UTC (1º/1).
    assert asked_ptax.asked[-1][1] == date(2026, 12, 31)
