"""Cofrinho dos gastos do ano e inflação pessoal: valores, avisos e isolamento."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from carteira.domain.calendar import YearMonth

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
NOW = YearMonth.from_date(datetime.now(ZoneInfo("America/Sao_Paulo")).date())


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient) -> str:
    opened = str(NOW.shift(-30).first_day())
    body = {"name": "Conta", "institution": "inter", "opening_date": opened}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def spend(api: TestClient, account_id: str, month: YearMonth, amount: str, category: str) -> None:
    body = {
        "account_id": account_id,
        "posted_on": str(month.first_day()),
        "amount": amount,
        "description": "LOJA",
    }
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    url = f"/finance/transactions/{response.json()['id']}"
    assert api.patch(url, json={"category_id": category}, headers=WEB).status_code == 204


def forecast(api: TestClient, name: str, category: str, **body: object) -> str:
    sent = {"name": name, "category_id": category, "amount": "1200.00", **body}
    response = api.post("/finance/forecasts", json=sent, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def banks(api: TestClient) -> dict[str, object]:
    response = api.get("/finance/piggy-banks", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_yearly_and_single_expenses_ask_for_a_monthly_amount(api: TestClient) -> None:
    sign_up(api)
    home = categories(api)["Moradia"]
    forecast(api, "Viagem", home, start=str(NOW.shift(6)))
    forecast(api, "IPVA", home, start=str(NOW.shift(3)), every_months=12)
    forecast(api, "Aluguel", home, start=str(NOW), every_months=1)
    forecast(api, "Já foi", home, start=str(NOW.shift(-2)))

    found = banks(api)

    items = found["items"]
    assert isinstance(items, list)
    assert [(i["name"], i["due"], i["per_month"]) for i in items] == [
        ("IPVA", str(NOW.shift(3)), "400.00"),
        ("Viagem", str(NOW.shift(6)), "200.00"),
    ]
    assert (found["per_month"], found["saved"]) == ("600.00", "0.00")


def test_what_is_saved_lowers_the_monthly_amount_and_goes_in_the_export(api: TestClient) -> None:
    sign_up(api)
    due = str(NOW.shift(3))
    key = forecast(api, "IPVA", categories(api)["Moradia"], start=due, every_months=12)

    response = api.put(
        f"/finance/piggy-banks/{key}", json={"saved": "900.00", "due": due}, headers=WEB
    )

    assert response.status_code == 204, response.text
    [item] = banks(api)["items"]  # type: ignore[misc]
    assert (item["saved"], item["missing"], item["per_month"]) == ("900.00", "300.00", "100.00")
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    [row] = exported["finance"]["forecasts"]
    assert (row["saved"], row["saved_for"]) == ("900.00", due)


def test_once_paid_this_month_the_next_piggy_bank_starts_empty(api: TestClient) -> None:
    sign_up(api)
    home = categories(api)["Moradia"]
    key = forecast(api, "IPVA", home, start=str(NOW), every_months=12)
    url = f"/finance/piggy-banks/{key}"
    assert api.put(url, json={"saved": "1200.00", "due": str(NOW)}, headers=WEB).status_code == 204
    assert banks(api)["items"][0]["due"] == str(NOW)  # type: ignore[index]

    spend(api, account(api), NOW, "-1190.00", home)

    [item] = banks(api)["items"]  # type: ignore[misc]
    assert (item["due"], item["saved"], item["per_month"]) == (str(NOW.shift(12)), "0.00", "100.00")


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"saved": "-1", "due": str(NOW.shift(3))}, 422),
        ({"saved": "1.001", "due": str(NOW.shift(3))}, 422),
        ({"saved": "1.00", "due": str(NOW.shift(4))}, 422),  # não acontece nesse mês
        ({"saved": "1.00", "due": str(NOW.shift(-9))}, 422),  # já passou
    ],
)
def test_an_invalid_saved_amount_is_refused(
    api: TestClient, body: dict[str, str], status: int
) -> None:
    sign_up(api)
    start = str(NOW.shift(-9))
    key = forecast(api, "IPVA", categories(api)["Moradia"], start=start, every_months=12)

    assert api.put(f"/finance/piggy-banks/{key}", json=body, headers=WEB).status_code == status


def test_the_piggy_bank_of_someone_else_does_not_exist(api: TestClient) -> None:
    sign_up(api)
    due = str(NOW.shift(3))
    key = forecast(api, "IPVA", categories(api)["Moradia"], start=due, every_months=12)
    sign_up(api, "bia@example.com")

    body = {"saved": "1.00", "due": due}

    assert banks(api)["items"] == []
    assert api.put(f"/finance/piggy-banks/{key}", json=body, headers=WEB).status_code == 404
    assert api.put("/finance/piggy-banks/x", json=body, headers=WEB).status_code == 404


def test_personal_inflation_compares_two_years_with_the_official_one(api: TestClient) -> None:
    sign_up(api)
    main, names = account(api), categories(api)
    for back in range(1, 25):
        amount = "-110.00" if back <= 12 else "-100.00"
        spend(api, main, NOW.shift(-back), amount, names["Mercado"])

    found = api.get("/finance/personal-inflation", headers=WEB).json()

    assert (found["first"], found["last"]) == (str(NOW.shift(-12)), str(NOW.shift(-1)))
    assert (found["before"], found["now"], found["pct"]) == ("1200.00", "1320.00", "10.0")
    assert found["ipca_pct"] == "4.9"  # 0,4% ao mês, do provedor falso
    assert [c["pct"] for c in found["categories"]] == ["10.0"]


def test_a_month_without_spending_gives_no_personal_inflation(api: TestClient) -> None:
    sign_up(api)
    main, names = account(api), categories(api)
    for back in [*range(1, 12), *range(13, 25)]:
        spend(api, main, NOW.shift(-back), "-100.00", names["Mercado"])

    assert api.get("/finance/personal-inflation", headers=WEB).json() is None


@pytest.mark.parametrize("path", ["piggy-banks", "personal-inflation"])
def test_the_planning_routes_need_the_web_header(api: TestClient, path: str) -> None:
    sign_up(api)

    assert api.get(f"/finance/{path}").status_code == 403
