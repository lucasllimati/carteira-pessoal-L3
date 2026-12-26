"""Classes criadas pela pessoa: rotas, metas, apagar, isolamento e exportação (banco real)."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/01/2026;ITSA4;compra;100;10,00;0;BRL",
        "20/03/2026;VOO;compra;1;500,00;0;USD",
        "20/03/2026;SGOV;compra;5;100,00;0;USD",
    ]
).encode()


def login(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert imported.status_code == 201, imported.text


def create(
    api: TestClient,
    name: str = "Renda fixa EUA",
    currency: str = "USD",
    base: str = "etfs_exterior",
) -> str:
    response = api.post(
        "/allocation/classes",
        json={"name": name, "currency": currency, "base_class": base},
        headers=WEB,
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def assign(api: TestClient, class_id: str) -> None:
    response = api.put(
        "/assets/SGOV",
        json={"asset_class": "etfs_exterior", "custom_class_id": class_id},
        headers=WEB,
    )
    assert response.status_code == 200, response.text


def targets(api: TestClient, fixed: dict[str, str], custom: dict[str, str]) -> int:
    return api.put(
        "/allocation/targets",
        json={"currency": "USD", "targets": fixed, "custom_targets": custom},
        headers=WEB,
    ).status_code


def slices(api: TestClient) -> dict[str, dict[str, Any]]:
    """As classes em dólares, pelo nome da criada ou pela fixa."""
    data = api.get("/portfolio").json()
    return {
        (c["custom_class"] or {}).get("name", c["asset_class"]): c
        for c in data["classes"]
        if c["currency"] == "USD"
    }


def test_the_custom_class_splits_weights_targets_and_the_plan(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    assign(api, class_id)

    assert targets(api, {"etfs_exterior": "60"}, {class_id: "40"}) == 204

    found = slices(api)
    assert found["etfs_exterior"]["weight_pct"] == "50.00"
    assert found["Renda fixa EUA"]["asset_class"] == "etfs_exterior"  # a base manda no imposto
    assert found["Renda fixa EUA"]["target_pct"] == "40.00"
    position = next(p for p in api.get("/portfolio").json()["positions"] if p["ticker"] == "SGOV")
    assert position["custom_class"] == {"id": class_id, "name": "Renda fixa EUA"}
    assert position["class_weight_pct"] == "100.00"
    listed = api.get("/portfolio").json()["custom_classes"]
    assert [(c["name"], c["base_class"]) for c in listed] == [("Renda fixa EUA", "etfs_exterior")]
    plan = api.post("/allocation/plan", json={"currency": "USD", "amount": "100"}, headers=WEB)
    amounts = {
        i["custom_class"] and i["custom_class"]["name"]: i["amount"] for i in plan.json()["items"]
    }
    assert amounts == {None: "100.00", "Renda fixa EUA": "0.00"}


def test_targets_must_add_up_with_the_custom_ones(api: TestClient) -> None:
    login(api)
    class_id = create(api)

    assert targets(api, {"etfs_exterior": "60"}, {class_id: "50"}) == 422
    assert targets(api, {}, {class_id: "100"}) == 204
    assert targets(api, {"etfs_exterior": "100"}, {str(uuid.uuid4()): "0"}) == 404
    # Pedido sem as criadas (aba antiga) troca tudo: as fixas já somam 100%.
    assert targets(api, {"etfs_exterior": "100"}, {}) == 204
    assert "Renda fixa EUA" not in slices(api)


def test_ticker_targets_live_in_the_custom_class(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    assign(api, class_id)
    body = {"currency": "USD", "asset_class": "etfs_exterior", "targets": {"SGOV": "100"}}

    assert api.put("/allocation/tickers", json=body, headers=WEB).status_code == 422
    mine = {**body, "custom_class_id": class_id}
    assert api.put("/allocation/tickers", json=mine, headers=WEB).status_code == 204
    voo = {**body, "targets": {"VOO": "100"}}
    assert api.put("/allocation/tickers", json=voo, headers=WEB).status_code == 204

    found = api.get("/portfolio").json()["ticker_targets"]
    assert [(t["ticker"], (t["custom_class"] or {}).get("id")) for t in found] == [
        ("VOO", None),
        ("SGOV", class_id),
    ]


def test_choosing_a_fixed_class_leaves_the_custom_one(api: TestClient) -> None:
    login(api)
    assign(api, create(api))

    api.put("/assets/SGOV", json={"asset_class": "stocks"}, headers=WEB)

    assert set(slices(api)) == {"etfs_exterior", "stocks"}


def test_the_class_must_match_the_currency_and_the_base(api: TestClient) -> None:
    login(api)
    class_id = create(api)

    wrong_base = {"asset_class": "stocks", "custom_class_id": class_id}
    assert api.put("/assets/SGOV", json=wrong_base, headers=WEB).status_code == 422
    wrong_currency = {"asset_class": "acoes", "custom_class_id": class_id}
    assert api.put("/assets/ITSA4", json=wrong_currency, headers=WEB).status_code == 422
    refused = {"name": "Ações EUA", "currency": "USD", "base_class": "acoes"}
    assert api.post("/allocation/classes", json=refused, headers=WEB).status_code == 422


def test_rename_and_repeated_names(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    create(api, "Ouro")

    def rename(name: str) -> int:
        return api.put(
            f"/allocation/classes/{class_id}", json={"name": name}, headers=WEB
        ).status_code

    assert rename("ouro") == 422
    assert rename("REITs") == 422
    assert rename("Títulos dos EUA") == 204
    assert {c["name"] for c in api.get("/allocation/classes", headers=WEB).json()} == {
        "Ouro",
        "Títulos dos EUA",
    }


def test_there_is_a_limit_of_classes(api: TestClient) -> None:
    login(api)
    for number in range(20):
        create(api, f"Classe {number}")

    extra = {"name": "Mais uma", "currency": "BRL", "base_class": "outros"}
    assert api.post("/allocation/classes", json=extra, headers=WEB).status_code == 422


def test_deleting_gives_assets_and_targets_back_to_the_base(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    assign(api, class_id)
    targets(api, {"etfs_exterior": "60"}, {class_id: "40"})
    ceiling = {"price": "120"}
    api.put("/assets/SGOV/ceiling", json=ceiling, headers=WEB)
    api.put(
        "/allocation/tickers",
        json={
            "currency": "USD",
            "asset_class": "etfs_exterior",
            "custom_class_id": class_id,
            "targets": {"SGOV": "100"},
        },
        headers=WEB,
    )

    assert api.delete(f"/allocation/classes/{class_id}", headers=WEB).status_code == 204

    found = slices(api)
    assert set(found) == {"etfs_exterior"}
    assert found["etfs_exterior"]["target_pct"] == "100.00"
    data = api.get("/portfolio").json()
    assert data["ticker_targets"] == []
    sgov = next(p for p in data["positions"] if p["ticker"] == "SGOV")
    assert (sgov["ceiling_price"], sgov["custom_class"]) == ("120", None)
    assert api.delete(f"/allocation/classes/{class_id}", headers=WEB).status_code == 404


def test_holdings_can_be_in_a_custom_class(api: TestClient) -> None:
    login(api)
    pension = create(api, "Previdência", "BRL", "outros")
    body = {
        "name": "Plano sintético",
        "asset_class": "outros",
        "custom_class_id": pension,
        "first_entry": {"entry_date": "2026-01-10", "amount": "1000.00"},
    }
    created = api.post("/holdings", json=body, headers=WEB)
    assert created.status_code == 201, created.text
    url = f"/holdings/{created.json()['id']}"

    def current() -> object:
        return api.get(url).json()["holding"]["custom_class"]

    assert current() == {"id": pension, "name": "Previdência"}
    # Edição de uma aba antiga, sem o campo: mantém. Trocar a base ou mandar nulo: sai.
    edited = {"name": "Plano sintético 2", "asset_class": "outros"}
    assert api.put(url, json=edited, headers=WEB).status_code == 204
    assert current() == {"id": pension, "name": "Previdência"}
    assert api.put(url, json={**edited, "asset_class": "fundos"}, headers=WEB).status_code == 204
    assert current() is None
    foreign = {**edited, "custom_class_id": str(uuid.uuid4())}
    assert api.put(url, json=foreign, headers=WEB).status_code == 404


def test_nobody_reaches_the_classes_of_another_person(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    assign(api, class_id)
    targets(api, {"etfs_exterior": "60"}, {class_id: "40"})

    login(api, "bia@example.com")

    assert api.get("/allocation/classes", headers=WEB).json() == []
    url = f"/allocation/classes/{class_id}"
    assert api.put(url, json={"name": "Minha"}, headers=WEB).status_code == 404
    assert api.delete(url, headers=WEB).status_code == 404
    stolen = {"asset_class": "etfs_exterior", "custom_class_id": class_id}
    assert api.put("/assets/SGOV", json=stolen, headers=WEB).status_code == 404
    assert targets(api, {"etfs_exterior": "60"}, {class_id: "40"}) == 404
    tickers = {"currency": "USD", **stolen, "targets": {"SGOV": "100"}}
    assert api.put("/allocation/tickers", json=tickers, headers=WEB).status_code == 404
    holding = {
        "name": "Fundo",
        "currency": "USD",
        "asset_class": "outros",
        "custom_class_id": class_id,
    }
    assert api.post("/holdings", json=holding, headers=WEB).status_code == 404
    own = api.post("/holdings", json={**holding, "custom_class_id": None}, headers=WEB)
    assert own.status_code == 201, own.text
    edited = api.put(f"/holdings/{own.json()['id']}", json=holding, headers=WEB)
    assert edited.status_code == 404

    api.cookies.clear()
    api.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB)
    assert slices(api)["Renda fixa EUA"]["target_pct"] == "40.00"


def test_the_routes_need_login_and_the_web_header(api: TestClient) -> None:
    body = {"name": "Ouro", "currency": "BRL", "base_class": "etfs"}
    assert api.get("/allocation/classes", headers=WEB).status_code == 401
    assert api.post("/allocation/classes", json=body, headers=WEB).status_code == 401
    login(api)
    assert api.post("/allocation/classes", json=body).status_code == 403


def test_the_export_carries_the_classes_and_their_targets(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    assign(api, class_id)
    targets(api, {"etfs_exterior": "60"}, {class_id: "40"})

    data = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert data["custom_classes"] == [
        {
            "id": class_id,
            "name": "Renda fixa EUA",
            "currency": "USD",
            "base_class": "etfs_exterior",
        }
    ]
    assert [t["target_pct"] for t in data["custom_class_targets"]] == ["40.00"]
    assert {c["ticker"]: c["custom_class_id"] for c in data["asset_classes"]} == {"SGOV": class_id}
    assert "Renda fixa EUA" not in str(data["activity"])  # a auditoria não guarda o nome


def test_deleting_the_class_keeps_every_portfolio_at_100(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    second = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB)
    assert second.status_code == 201, second.text
    other = {**WEB, "x-carteira-portfolio": str(second.json()["id"])}
    for headers, base, mine in ((WEB, "60", "40"), (other, "25", "75")):
        body = {
            "currency": "USD",
            "targets": {"etfs_exterior": base},
            "custom_targets": {class_id: mine},
        }
        assert api.put("/allocation/targets", json=body, headers=headers).status_code == 204

    assert api.delete(f"/allocation/classes/{class_id}", headers=WEB).status_code == 204

    for headers in (WEB, other):
        classes = api.get("/portfolio", headers=headers).json()["classes"]
        assert [c["target_pct"] for c in classes if c["target_pct"]] == ["100.00"]


def test_the_shared_link_shows_only_the_base_class(api: TestClient) -> None:
    login(api, "bia@example.com")
    login(api)
    class_id = create(api)
    assign(api, class_id)
    targets(api, {"etfs_exterior": "60"}, {class_id: "40"})
    main = next(p["id"] for p in api.get("/portfolios", headers=WEB).json() if p["is_main"])
    granted = api.post(
        "/shares",
        json={"portfolio_id": main, "email": "bia@example.com", "password": PASSWORD},
        headers=WEB,
    )
    assert granted.status_code == 201, granted.text

    api.cookies.clear()
    api.post("/auth/login", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)
    seen = api.get(f"/shared/{granted.json()['id']}", headers=WEB)

    assert seen.status_code == 200, seen.text
    assert "SGOV" in seen.text
    assert "Renda fixa EUA" not in seen.text
    assert class_id not in seen.text


def test_the_account_can_be_deleted_with_classes_in_use(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    assign(api, class_id)
    targets(api, {"etfs_exterior": "60"}, {class_id: "40"})

    body = {"password": PASSWORD, "confirmation": "APAGAR"}
    gone = api.post("/account/delete", json=body, headers=WEB)

    assert gone.status_code == 204, gone.text


def test_reports_split_the_custom_class_from_its_base(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    assign(api, class_id)

    def invested(query: str) -> str:
        body = api.get(f"/portfolio/value-history?currency=USD{query}", headers=WEB).json()
        return str(body["points"][-1]["invested"])

    base = "&asset_class=etfs_exterior"
    assert invested("") == "1000.00"
    assert invested(base) == "500.00"  # só VOO: SGOV foi para a classe criada
    assert invested(f"{base}&custom_class={class_id}") == "500.00"
    rows = api.get("/portfolio/snapshot?currency=USD&date=2026-04-01", headers=WEB).json()["assets"]
    names = {r["ticker"]: (r["custom_class"] or {}).get("name") for r in rows}
    assert names == {"SGOV": "Renda fixa EUA", "VOO": None}


def test_value_history_checks_the_custom_class(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    url = "/portfolio/value-history?currency=USD"
    base = "&asset_class=etfs_exterior"

    assert api.get(f"{url}&custom_class={class_id}", headers=WEB).status_code == 422
    unknown = api.get(f"{url}{base}&custom_class={uuid.uuid4()}", headers=WEB)
    assert unknown.status_code == 404
    login(api, "bia@example.com")
    assert api.get(f"{url}{base}&custom_class={class_id}", headers=WEB).status_code == 404


def test_income_analysis_groups_and_filters_by_the_custom_class(api: TestClient) -> None:
    login(api)
    class_id = create(api)
    assign(api, class_id)
    for ticker in ("SGOV", "VOO"):
        paid = api.post(
            "/income",
            json={
                "ticker": ticker,
                "kind": "dividendo",
                "pay_date": "2026-05-10",
                "amount": "10.00",
                "currency": "USD",
            },
            headers=WEB,
        )
        assert paid.status_code == 201, paid.text

    url = "/income/analysis?start=2026-05&end=2026-05"
    everything = api.get(url, headers=WEB).json()
    assert {g["key"] for g in everything["by_class"]} == {"etfs_exterior", class_id}
    assert class_id in everything["available_classes"]
    mine = api.get(f"{url}&custom_class={class_id}", headers=WEB).json()
    assert [g["key"] for g in mine["by_ticker"]] == ["SGOV"]
