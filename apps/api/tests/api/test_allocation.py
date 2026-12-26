"""Classes de ativo, metas por moeda, plano de aporte e evolução (banco real)."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/01/2026;ITSA4;compra;100;10,00;0;BRL",
        "12/01/2026;MXRF11;compra;100;10,00;0;BRL",
        "15/03/2026;ITSA4;venda;50;12,00;0;BRL",
        "20/03/2026;VOO;compra;1;500,00;0;USD",
    ]
).encode()


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 4, 2)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def login_with_portfolio(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert imported.status_code == 201, imported.text


def classes(api: TestClient) -> dict[tuple[str, str], dict[str, object]]:
    data = api.get("/portfolio").json()
    return {(c["currency"], c["asset_class"]): c for c in data["classes"]}


def test_portfolio_suggests_classes_and_sums_them(api: TestClient) -> None:
    login_with_portfolio(api)

    data = api.get("/portfolio").json()

    assert {p["ticker"]: p["asset_class"] for p in data["positions"]} == {
        "ITSA4": "acoes",
        "MXRF11": "fiis",
        "VOO": "etfs_exterior",
    }
    slices = classes(api)
    assert slices[("BRL", "acoes")]["current_value"] == "500.00"
    assert slices[("BRL", "fiis")]["weight_pct"] == "66.67"
    assert slices[("USD", "etfs_exterior")]["weight_pct"] == "100.00"


def test_chosen_class_wins_and_can_be_reset(api: TestClient) -> None:
    login_with_portfolio(api)

    response = api.put("/assets/mxrf11", json={"asset_class": "etfs"}, headers=WEB)

    assert response.json() == {"ticker": "MXRF11", "asset_class": "etfs"}
    assert ("BRL", "etfs") in classes(api)
    assert api.delete("/assets/MXRF11", headers=WEB).status_code == 204
    assert ("BRL", "fiis") in classes(api)


def test_class_must_exist_and_match_the_currency(api: TestClient) -> None:
    login_with_portfolio(api)

    assert api.put("/assets/PETR4", json={"asset_class": "acoes"}, headers=WEB).status_code == 404
    assert api.put("/assets/ITSA4", json={"asset_class": "stocks"}, headers=WEB).status_code == 422
    assert (
        api.put("/assets/ITSA4", json={"asset_class": "invalida"}, headers=WEB).status_code == 422
    )
    # Classes sem código na bolsa também valem para ativos (um ETF de cripto, por exemplo).
    assert api.put("/assets/ITSA4", json={"asset_class": "cripto"}, headers=WEB).status_code == 200


def test_targets_show_next_to_each_class(api: TestClient) -> None:
    login_with_portfolio(api)

    response = api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "60", "fiis": "30", "etfs": "10"}},
        headers=WEB,
    )

    assert response.status_code == 204
    slices = classes(api)
    assert slices[("BRL", "acoes")]["target_pct"] == "60.00"
    assert slices[("BRL", "etfs")]["current_value"] == "0.00"  # meta sem posição aparece
    assert slices[("USD", "etfs_exterior")]["target_pct"] is None


@pytest.mark.parametrize(
    "targets",
    [
        {"acoes": "60", "fiis": "30"},
        {"acoes": "100", "stocks": "0"},
        {"acoes": "100.001"},
        {"acoes": "-10", "fiis": "110"},
    ],
)
def test_invalid_targets_are_rejected(api: TestClient, targets: dict[str, str]) -> None:
    login_with_portfolio(api)

    response = api.put(
        "/allocation/targets", json={"currency": "BRL", "targets": targets}, headers=WEB
    )

    assert response.status_code == 422


def test_empty_targets_clear_the_currency(api: TestClient) -> None:
    login_with_portfolio(api)
    api.put(
        "/allocation/targets", json={"currency": "BRL", "targets": {"acoes": "100"}}, headers=WEB
    )

    api.put("/allocation/targets", json={"currency": "BRL", "targets": {}}, headers=WEB)

    assert all(c["target_pct"] is None for c in classes(api).values())


def test_contribution_plan_goes_to_the_classes_below_target(api: TestClient) -> None:
    login_with_portfolio(api)
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )

    response = api.post(
        "/allocation/plan", json={"currency": "BRL", "amount": "500.00"}, headers=WEB
    )

    assert response.status_code == 200
    plan = {item["asset_class"]: item for item in response.json()["items"]}
    # Hoje: ações 500, FIIs 1.000. Depois de 500: meta 1.000 cada → tudo para ações.
    assert (plan["acoes"]["amount"], plan["fiis"]["amount"]) == ("500.00", "0.00")
    assert plan["acoes"]["after_pct"] == "50.00"
    total = sum(Decimal(item["amount"]) for item in plan.values())
    assert total == Decimal("500.00")


def test_plan_needs_targets_and_a_positive_amount(api: TestClient) -> None:
    login_with_portfolio(api)

    no_targets = api.post(
        "/allocation/plan", json={"currency": "BRL", "amount": "100"}, headers=WEB
    )
    negative = api.post("/allocation/plan", json={"currency": "BRL", "amount": "-1"}, headers=WEB)

    assert no_targets.status_code == 422
    assert negative.status_code == 422


def test_history_has_monthly_flows_until_today(api: TestClient) -> None:
    login_with_portfolio(api)

    history = api.get("/portfolio/history").json()

    brl = [
        (m["month"], m["bought"], m["sold"], m["invested"])
        for m in history
        if m["currency"] == "BRL"
    ]
    assert brl == [
        ("2026-01", "2000.00", "0.00", "2000.00"),
        ("2026-02", "0.00", "0.00", "2000.00"),
        ("2026-03", "0.00", "600.00", "1500.00"),
        ("2026-04", "0.00", "0.00", "1500.00"),
    ]
    usd = [m for m in history if m["currency"] == "USD"]
    assert usd[0]["invested"] == "0.00"  # janeiro: ainda sem dólar
    assert usd[-1]["invested"] == "500.00"


def test_history_of_one_class(api: TestClient) -> None:
    login_with_portfolio(api)

    def bought(query: str) -> dict[str, Decimal]:
        found: dict[str, Decimal] = {}
        for month in api.get(f"/portfolio/history{query}").json():
            currency = month["currency"]
            found[currency] = found.get(currency, Decimal(0)) + Decimal(month["bought"])
        return found

    whole, stocks = bought(""), bought("?asset_class=acoes")
    funds = bought("?asset_class=fiis")

    assert stocks["BRL"] > 0
    assert funds["BRL"] > 0
    assert stocks["BRL"] + funds["BRL"] == whole["BRL"]
    assert "USD" not in stocks
    assert api.get("/portfolio/history?asset_class=nada").status_code == 422


def test_users_never_touch_each_others_allocation(api: TestClient) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.put(
        "/allocation/targets", json={"currency": "BRL", "targets": {"acoes": "100"}}, headers=WEB
    )
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert api.put("/assets/ITSA4", json={"asset_class": "fiis"}, headers=WEB).status_code == 404
    assert api.get("/portfolio").json()["classes"] == []
    assert api.get("/portfolio/history").json() == []
    plan = api.post("/allocation/plan", json={"currency": "BRL", "amount": "10"}, headers=WEB)
    assert plan.status_code == 422  # a Bia não tem metas; as da Ana não vazam


def test_allocation_routes_require_login_and_the_web_header(api: TestClient) -> None:
    assert api.put("/assets/ITSA4", json={"asset_class": "acoes"}, headers=WEB).status_code == 401
    assert api.get("/portfolio/history").status_code == 401
    login_with_portfolio(api)

    assert api.put("/assets/ITSA4", json={"asset_class": "acoes"}).status_code == 403
    assert api.delete("/assets/ITSA4").status_code == 403
    targets = {"currency": "BRL", "targets": {"acoes": "100"}}
    assert api.put("/allocation/targets", json=targets).status_code == 403
    assert api.post("/allocation/plan", json={"currency": "BRL", "amount": "1"}).status_code == 403


def test_another_user_cannot_reset_or_change_my_choices(api: TestClient) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.put("/assets/MXRF11", json={"asset_class": "etfs"}, headers=WEB)
    api.put(
        "/allocation/targets", json={"currency": "BRL", "targets": {"acoes": "100"}}, headers=WEB
    )
    ana_cookie = api.cookies.get("carteira_session")
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert api.delete("/assets/MXRF11", headers=WEB).status_code == 404
    bia_targets = {"currency": "BRL", "targets": {"fiis": "100"}}
    assert api.put("/allocation/targets", json=bia_targets, headers=WEB).status_code == 204

    api.cookies.clear()
    api.cookies.set("carteira_session", str(ana_cookie))
    slices = classes(api)
    assert ("BRL", "etfs") in slices  # a escolha da Ana continua
    assert slices[("BRL", "acoes")]["target_pct"] == "100.00"
    assert slices.get(("BRL", "fiis"), {}).get("target_pct") is None


def test_targets_accept_every_class_of_the_currency_at_once(api: TestClient) -> None:
    """Dez classes preenchidas em reais (antes o limite era 8 e dava 422)."""
    login_with_portfolio(api)
    targets = {
        "acoes": "20",
        "fiis": "40",
        "etfs": "12",
        "bdrs": "1",
        "renda_fixa": "5",
        "tesouro": "5",
        "fundos": "2",
        "cripto": "3",
        "caixa": "10",
        "outros": "2",
    }

    response = api.put(
        "/allocation/targets", json={"currency": "BRL", "targets": targets}, headers=WEB
    )

    assert response.status_code == 204, response.text


def test_concentration_limits_round_trip_and_validate(api: TestClient) -> None:
    login_with_portfolio(api)

    assert api.get("/allocation/limits", headers=WEB).json() == {
        "asset_pct": None,
        "class_pct": None,
    }
    saved = api.put(
        "/allocation/limits", json={"asset_pct": "12.5", "class_pct": "40"}, headers=WEB
    )

    assert saved.json() == {"asset_pct": "12.5", "class_pct": "40"}
    assert api.get("/allocation/limits", headers=WEB).json() == saved.json()
    assert (
        api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
            "concentration_limits"
        ]
        == saved.json()
    )
    for bad in ({"asset_pct": "0"}, {"class_pct": "101"}, {"asset_pct": "abc"}):
        assert api.put("/allocation/limits", json=bad, headers=WEB).status_code == 422
    cleared = api.put("/allocation/limits", json={}, headers=WEB)
    assert cleared.json() == {"asset_pct": None, "class_pct": None}


def test_concentration_limits_are_private_and_need_the_web_header(api: TestClient) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.put("/allocation/limits", json={"class_pct": "30"}, headers=WEB)
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert api.get("/allocation/limits", headers=WEB).json() == {
        "asset_pct": None,
        "class_pct": None,
    }
    assert api.put("/allocation/limits", json={"class_pct": "30"}).status_code == 403
    api.cookies.clear()
    assert api.get("/allocation/limits", headers=WEB).status_code == 401


NO_REMINDER = {"distance_points": None, "every_months": None, "reviewed_on": None, "next_on": None}


def test_the_rebalance_reminder_counts_from_the_last_review(api: TestClient) -> None:
    login_with_portfolio(api)
    assert api.get("/allocation/rebalance", headers=WEB).json() == NO_REMINDER

    saved = api.put(
        "/allocation/rebalance", json={"distance_points": "5", "every_months": 6}, headers=WEB
    ).json()

    # Sem revisão antes, o prazo começa no dia em que a pessoa ligou o aviso.
    assert saved == {
        "distance_points": "5",
        "every_months": 6,
        "reviewed_on": "2026-04-02",
        "next_on": "2026-10-02",
    }
    api.app.dependency_overrides[today] = lambda: date(2026, 8, 31)  # type: ignore[attr-defined]
    # Mudar o intervalo não conta como revisão.
    changed = api.put("/allocation/rebalance", json={"every_months": 3}, headers=WEB).json()
    assert (changed["reviewed_on"], changed["next_on"]) == ("2026-04-02", "2026-07-02")
    assert changed["distance_points"] is None
    reviewed = api.post("/allocation/rebalance/reviewed", headers=WEB).json()
    assert (reviewed["reviewed_on"], reviewed["next_on"]) == ("2026-08-31", "2026-11-30")
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert exported["rebalance_reminder"] == {
        "distance_points": None,
        "every_months": 3,
        "reviewed_on": "2026-08-31",
    }


def test_turning_the_interval_on_starts_counting_that_day(api: TestClient) -> None:
    """Salvar só a distância não é revisão, e desligar e religar recomeça a contagem."""
    login_with_portfolio(api)

    def save(day: date, **body: object) -> tuple[object, object]:
        api.app.dependency_overrides[today] = lambda: day  # type: ignore[attr-defined]
        saved = api.put("/allocation/rebalance", json=body, headers=WEB).json()
        return saved["reviewed_on"], saved["next_on"]

    assert save(date(2026, 1, 10), distance_points="5") == (None, None)
    assert save(date(2026, 8, 1), distance_points="5", every_months=3) == (
        "2026-08-01",
        "2026-11-01",
    )
    assert save(date(2026, 9, 1), distance_points="5")[1] is None
    assert save(date(2027, 2, 1), every_months=6) == ("2027-02-01", "2027-08-01")


@pytest.mark.parametrize(
    "bad",
    [
        {"distance_points": "0"},
        {"distance_points": "51"},
        {"distance_points": "5.123"},
        {"every_months": 0},
        {"every_months": 25},
    ],
)
def test_the_rebalance_reminder_refuses_bad_values(api: TestClient, bad: dict[str, object]) -> None:
    login_with_portfolio(api)

    assert api.put("/allocation/rebalance", json=bad, headers=WEB).status_code == 422


def test_the_rebalance_reminder_is_private_and_needs_the_web_header(api: TestClient) -> None:
    login_with_portfolio(api, "ana@example.com")
    mine = api.put("/allocation/rebalance", json={"every_months": 6}, headers=WEB).json()
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert api.get("/allocation/rebalance", headers=WEB).json() == NO_REMINDER
    api.post("/allocation/rebalance/reviewed", headers=WEB)
    assert api.put("/allocation/rebalance", json={"every_months": 1}).status_code == 403
    assert api.post("/allocation/rebalance/reviewed").status_code == 403
    api.cookies.clear()
    assert api.get("/allocation/rebalance", headers=WEB).status_code == 401
    assert api.post("/allocation/rebalance/reviewed", headers=WEB).status_code == 401
    api.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB)
    assert api.get("/allocation/rebalance", headers=WEB).json() == mine


def test_the_plan_flags_a_class_that_ends_above_the_limit(api: TestClient) -> None:
    login_with_portfolio(api)
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )
    api.put("/allocation/limits", json={"class_pct": "50"}, headers=WEB)

    body = api.post(
        "/allocation/plan", json={"currency": "BRL", "amount": "500.00"}, headers=WEB
    ).json()

    assert body["class_limit_pct"] == "50"
    over = {item["asset_class"]: item["over_class_limit"] for item in body["items"]}
    # Depois do aporte: ações 1.000 de 2.000 = 50% (não passa); FIIs 1.000 = 50%.
    assert over == {"acoes": False, "fiis": False}
    api.put("/allocation/limits", json={"class_pct": "49"}, headers=WEB)
    again = api.post(
        "/allocation/plan", json={"currency": "BRL", "amount": "500.00"}, headers=WEB
    ).json()
    assert {i["asset_class"]: i["over_class_limit"] for i in again["items"]} == {
        "acoes": True,
        "fiis": True,
    }


def test_the_plan_uses_only_my_own_concentration_limit(api: TestClient) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.put("/allocation/limits", json={"class_pct": "1"}, headers=WEB)
    login_with_portfolio(api, "bia@example.com")
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )

    body = api.post(
        "/allocation/plan", json={"currency": "BRL", "amount": "500.00"}, headers=WEB
    ).json()

    assert body["class_limit_pct"] is None
    assert not any(item["over_class_limit"] for item in body["items"])


def test_region_target_round_trip_validate_and_export(api: TestClient) -> None:
    login_with_portfolio(api)

    assert api.get("/allocation/region", headers=WEB).json() == {"exterior_pct": None}
    saved = api.put("/allocation/region", json={"exterior_pct": "30.5"}, headers=WEB)

    assert saved.json() == {"exterior_pct": "30.5"}
    assert api.get("/allocation/region", headers=WEB).json() == saved.json()
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "portfolios"
    ]
    assert [p["exterior_target_pct"] for p in exported] == ["30.5"]
    for bad in ("-1", "101", "1.234", "abc", "NaN", "Infinity"):
        answer = api.put("/allocation/region", json={"exterior_pct": bad}, headers=WEB)
        assert answer.status_code == 422, bad
    # Zero é uma meta (nada no exterior), diferente de não ter meta.
    # Um zero escrito com expoente enorme é zero, e nunca volta como um texto gigante.
    for text in ("0E+999999999", "0"):
        zero = api.put("/allocation/region", json={"exterior_pct": text}, headers=WEB)
        assert zero.json() == {"exterior_pct": "0"}, text
    assert api.get("/allocation/region", headers=WEB).json() == {"exterior_pct": "0"}
    cleared = api.put("/allocation/region", json={}, headers=WEB)
    assert cleared.json() == {"exterior_pct": None}
    assert api.get("/allocation/region", headers=WEB).json() == {"exterior_pct": None}


def test_region_target_belongs_to_one_portfolio(api: TestClient) -> None:
    login_with_portfolio(api)
    created = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB)
    second = {**WEB, "x-carteira-portfolio": created.json()["id"]}

    api.put("/allocation/region", json={"exterior_pct": "40"}, headers=second)

    assert api.get("/allocation/region", headers=second).json() == {"exterior_pct": "40"}
    assert api.get("/allocation/region", headers=WEB).json() == {"exterior_pct": None}


def test_region_target_is_private_and_needs_the_web_header(api: TestClient) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.put("/allocation/region", json={"exterior_pct": "30"}, headers=WEB)
    ana = api.get("/portfolios", headers=WEB).json()[0]["id"]
    login_with_portfolio(api, "bia@example.com")

    assert api.get("/allocation/region", headers=WEB).json() == {"exterior_pct": None}
    # A carteira de outra pessoa no header é 404, para ler e para gravar.
    stolen = {**WEB, "x-carteira-portfolio": ana}
    assert api.get("/allocation/region", headers=stolen).status_code == 404
    denied = api.put("/allocation/region", json={"exterior_pct": "1"}, headers=stolen)
    assert denied.status_code == 404
    assert api.put("/allocation/region", json={"exterior_pct": "1"}).status_code == 403
    api.cookies.clear()
    assert api.get("/allocation/region", headers=WEB).status_code == 401
