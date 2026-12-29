"""Dividir uma caixinha: o dinheiro muda de lugar sem virar rendimento, e tudo ou nada."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_holdings_routes import WEB, create, entry, login_as

from carteira.api.deps import today

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 11, 16)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def box(api: TestClient) -> str:
    """Entrou 900 em janeiro."""
    return create(
        api,
        {
            "name": "Geral",
            "asset_class": "renda_fixa",
            "currency": "BRL",
            "institution": "Nubank",
            "indexer": {"kind": "cdi", "rate": "115"},
            "tax_regime": "regressive",
            "is_box": True,
            "first_entry": {"entry_date": "2026-01-05", "kind": "deposit", "amount": "900.00"},
        },
    )


def split(api: TestClient, box_id: str, total: str, **parts: str) -> Any:
    body = {"total": total, "parts": [{"name": n, "amount": a} for n, a in parts.items()]}
    return api.post(f"/holdings/{box_id}/split", json=body, headers=WEB)


def listed(api: TestClient) -> dict[str, dict[str, Any]]:
    body = api.get("/holdings", headers=WEB).json()
    return {item["name"]: item for item in (body["holdings"] if isinstance(body, dict) else body)}


@pytest.mark.parametrize("updated_today", [False, True])
@pytest.mark.parametrize(
    ("trip", "rest"), [("300.00", "700.00"), ("950.00", "50.00"), ("1000.00", "0.00")]
)
def test_the_money_moves_and_only_the_real_yield_counts(
    api: TestClient, trip: str, rest: str, updated_today: bool
) -> None:
    login_as(api, "ana@example.com")
    original = box(api)
    if updated_today:
        entry(api, original, "2026-11-16", "balance", "1000.00")

    assert split(api, original, "1000.00", Viagem=trip).status_code == 204

    found = listed(api)
    old, new = found["Geral"], found["Viagem"]
    assert (old["current_value"], old["yield_amount"], old["closed"]) == (
        rest,
        "100.00",
        rest == "0.00",
    )
    assert (new["current_value"], new["yield_amount"], new["is_box"]) == (trip, "0.00", True)
    assert (new["institution"], new["indexer"]) == (old["institution"], old["indexer"])


def test_a_bad_split_changes_nothing(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    original = box(api)

    assert split(api, original, "1000.00", Viagem="600.00", IPVA="500.00").status_code == 422
    assert split(api, original, "1000.00", Viagem="0").status_code == 422
    assert split(api, original, "1000.00", geral="10.00").status_code == 422
    assert (
        split(api, original, "1000.00", Viagem="10.00", Conta="1.00", viagem="1").status_code == 422
    )
    assert list(listed(api)) == ["Geral"]
    assert listed(api)["Geral"]["current_value"] == "900.00"

    assert split(api, original, "1000.00", Viagem="600.00").status_code == 204
    # Segundo clique: não divide de novo.
    assert split(api, original, "1000.00", Viagem="600.00").status_code == 422
    assert listed(api)["Geral"]["current_value"] == "400.00"


def test_only_an_open_box_of_mine(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    original = box(api)
    plain = create(
        api, {"name": "CDB", "asset_class": "renda_fixa", "currency": "BRL", "is_box": False}
    )
    assert split(api, plain, "10.00", A="1.00").status_code == 422
    login_as(api, "bia@example.com")
    assert split(api, original, "1000.00", A="1.00").status_code == 404
