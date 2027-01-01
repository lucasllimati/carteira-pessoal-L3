"""Inflação dos preços: peso dos gastos, cesta fixa e isolamento (banco real, IBGE falso)."""

from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import get_price_group_provider
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.price_inflation import GroupPrices, OfficialPrices, PriceGroup

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
LAST = YearMonth.from_date(TODAY).previous()


class FakeIbge:
    def latest(self) -> OfficialPrices:
        year = {PriceGroup.FOOD: "8", PriceGroup.TRANSPORT: "2"}
        return OfficialPrices(
            LAST,
            {
                group: GroupPrices(Decimal("0.5"), Decimal(year.get(group, "4")), Decimal(10))
                for group in PriceGroup
            },
        )


@pytest.fixture(autouse=True)
def ibge(api: TestClient) -> Iterator[dict[Any, Any]]:
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_price_group_provider] = FakeIbge
    yield overrides
    overrides.pop(get_price_group_provider, None)


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def spend(api: TestClient, account: str, amount: str, category: str) -> None:
    body = {
        "account_id": account,
        "posted_on": str(LAST.first_day()),
        "amount": amount,
        "description": "LOJA",
    }
    created = api.post("/finance/transactions", json=body, headers=WEB)
    assert created.status_code == 201, created.text
    url = f"/finance/transactions/{created.json()['id']}"
    assert api.patch(url, json={"category_id": category}, headers=WEB).status_code == 204


def save(api: TestClient, **changes: str) -> int:
    body = {"item": "Arroz 5 kg", "on_date": str(TODAY), "price": "20.00", "quantity": "2"}
    return api.put("/finance/basket", json={**body, **changes}, headers=WEB).status_code


def basket(api: TestClient) -> dict[str, Any]:
    return api.get("/finance/basket", headers=WEB).json()  # type: ignore[no-any-return]


def test_the_persons_spending_gives_the_weights(api: TestClient) -> None:
    sign_up(api)
    opened = {"name": "Conta", "institution": "inter", "opening_date": str(LAST.first_day())}
    account = api.post("/finance/accounts", json=opened, headers=WEB).json()["id"]
    names = {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}
    spend(api, account, "-300.00", names["Mercado"])
    spend(api, account, "-100.00", names["Transporte"])

    found = api.get("/finance/prices", headers=WEB).json()

    assert (found["month"], found["year_pct"], found["own_pct"]) == (str(LAST), "4.00", "6.50")
    assert found["own_months"] == 1
    food = next(group for group in found["groups"] if group["group"] == "food")
    assert (food["own_share"], food["categories"]) == ("75.0", ["Mercado"])


def test_without_spending_only_the_official_and_without_source_nothing(
    api: TestClient, ibge: dict[Any, Any]
) -> None:
    sign_up(api)
    found = api.get("/finance/prices", headers=WEB).json()
    assert (found["own_pct"], found["own_months"]) == (None, 0)
    ibge[get_price_group_provider] = lambda: None
    assert api.get("/finance/prices", headers=WEB).json() is None


def test_the_same_product_and_day_replaces_the_price(api: TestClient) -> None:
    sign_up(api)
    assert save(api) == 204
    assert save(api, item="ARROZ 5 KG", price="25.50", quantity="1.5") == 204

    [item] = basket(api)["items"]

    assert (item["name"], item["quantity"]) == ("Arroz 5 kg", "1.5")
    assert [price["price"] for price in item["prices"]] == ["25.50"]
    assert basket(api)["points"][-1]["cost"] == "38.25"
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert exported["basket_prices"][0]["item"] == "Arroz 5 kg"


@pytest.mark.parametrize(
    "changes",
    [
        {"price": "0"},
        {"price": "1.001"},
        {"quantity": "0"},
        {"item": "  "},
        {"item": "Conta 12345-6"},
        {"on_date": "2999-01-01"},
        {"on_date": "1990-01-01"},
    ],
)
def test_invalid_prices_are_refused(api: TestClient, changes: dict[str, str]) -> None:
    sign_up(api)
    assert save(api, **changes) == 422


def test_the_basket_is_private(api: TestClient) -> None:
    sign_up(api)
    assert save(api) == 204
    key = basket(api)["items"][0]["prices"][0]["id"]

    sign_up(api, "bia@example.com")
    assert basket(api) == {"items": [], "points": []}
    assert api.delete(f"/finance/basket/{key}", headers=WEB).status_code == 404

    assert save(api) == 204
    own = basket(api)["items"][0]["prices"][0]["id"]
    assert api.delete(f"/finance/basket/{own}", headers=WEB).status_code == 204
    assert basket(api)["items"] == []


@pytest.mark.parametrize("path", ["prices", "basket"])
def test_login_and_the_web_header_are_required(api: TestClient, path: str) -> None:
    api.cookies.clear()
    assert api.get(f"/finance/{path}", headers=WEB).status_code == 401
    sign_up(api)
    assert api.get(f"/finance/{path}").status_code == 403
