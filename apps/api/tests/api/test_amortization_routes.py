"""Amortização de fundo pela API: lançar, corrigir, excluir e recusar o que não fecha."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = (
    b"data;ticker;operacao;quantidade;preco;custos;moeda\n12/01/2026;HGLG11;compra;10;100,00;0;BRL"
)
EVENT = {
    "event_date": "2026-03-13",
    "ticker": "HGLG11",
    "kind": "amortization",
    "quantity": "10",
    "unit_cost": "8.50",
}


@pytest.fixture
def ana(api: TestClient) -> TestClient:
    body = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201
    sent = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert sent.status_code in {200, 201}, sent.text
    return api


def cost(api: TestClient) -> tuple[str, str]:
    position = api.get("/portfolio", headers=WEB).json()["positions"][0]
    return position["quantity"], position["total_cost"]


def test_it_lowers_the_cost_and_editing_or_deleting_redoes_it(ana: TestClient) -> None:
    created = ana.post("/corporate-events", json=EVENT, headers=WEB)
    assert created.status_code == 201, created.text
    path = f"/corporate-events/{created.json()['id']}"
    assert cost(ana) == ("10", "915.00")
    given = ana.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert given["corporate_events"][0]["kind"] == "amortization"

    assert ana.put(path, json=EVENT | {"unit_cost": "10"}, headers=WEB).status_code == 200
    assert cost(ana) == ("10", "900.00")

    assert ana.delete(path, headers=WEB).status_code == 204
    assert cost(ana) == ("10", "1000.00")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"unit_cost": None}, "devolução de capital"),
        ({"unit_cost": "0"}, "devolução de capital"),
        ({"unit_cost": "100.01"}, "passa do custo"),
        ({"quantity": "11"}, "mais cotas"),
        ({"currency": "USD"}, "reais"),
        ({"event_date": "2026-01-05"}, "HGLG11"),
    ],
)
def test_what_does_not_add_up_is_refused(
    ana: TestClient, change: dict[str, str | None], message: str
) -> None:
    refused = ana.post("/corporate-events", json=EVENT | change, headers=WEB)

    assert refused.status_code == 422
    assert message in refused.json()["detail"]
    assert cost(ana) == ("10", "1000.00")


def test_a_purchase_the_event_needs_cannot_be_deleted(ana: TestClient) -> None:
    assert ana.post("/corporate-events", json=EVENT, headers=WEB).status_code == 201
    trade = ana.get("/trades", headers=WEB).json()[0]

    assert ana.delete(f"/trades/{trade['id']}", headers=WEB).status_code in {409, 422}
    assert cost(ana) == ("10", "915.00")
