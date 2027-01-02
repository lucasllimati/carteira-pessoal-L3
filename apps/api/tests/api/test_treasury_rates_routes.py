"""Taxas do Tesouro para quem compra (arquivo falso do conftest, sem rede)."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
URL = "/market/treasury-rates"


def sign_up(api: TestClient) -> None:
    api.cookies.clear()
    body = {"email": "ana@example.com", "password": "cavalo bateria grampo correto"}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def test_only_bonds_on_sale_with_the_rate_of_then_and_now(api: TestClient) -> None:
    sign_up(api)
    found = api.get(f"{URL}?quotes=true", headers=WEB).json()

    assert found["on_date"] == "2026-11-13"
    assert found["reference"] == {"name": "Tesouro IPCA+ 2035", "rate": "7.21"}
    [item] = found["items"]  # o prefixado do teste não está à venda
    assert (item["rate"], item["last_month"], item["last_year"]) == ("7.21", "7.40", "6.90")
    assert item["price"] == "2420.00"
    assert len(item["history"]) == 3


def test_without_quotes_nothing_is_downloaded(api: TestClient) -> None:
    sign_up(api)
    found = api.get(URL, headers=WEB).json()
    assert found == {"on_date": None, "reference": None, "items": []}


def test_login_and_the_web_header_are_required(api: TestClient) -> None:
    api.cookies.clear()
    assert api.get(URL, headers=WEB).status_code == 401
    sign_up(api)
    assert api.get(URL).status_code == 403
