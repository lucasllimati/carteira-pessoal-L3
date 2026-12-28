"""Renda fixa e outros, reserva de emergência e o patrimônio com eles (dados sintéticos)."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import get_fund_quota_provider, today
from carteira.domain.portfolio.fund_quota import FundQuota

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 11, 16)
CDB = {
    "name": "CDB Banco Exemplo 110% CDI",
    "asset_class": "renda_fixa",
    "currency": "BRL",
    "institution": "Banco Exemplo",
    "first_entry": {"entry_date": "2026-01-05", "kind": "deposit", "amount": "1000.00"},
}
RESERVA = {
    "name": "Conta remunerada",
    "asset_class": "caixa",
    "currency": "BRL",
    "is_emergency_reserve": True,
    "first_entry": {"entry_date": "2026-09-01", "kind": "deposit", "amount": "10000.00"},
}
TRADES = "\n".join(
    ["data;ticker;operacao;quantidade;preco;custos", "10/01/2026;ITSA4;compra;100;10,00;0"]
).encode()


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def create(api: TestClient, payload: dict[str, object]) -> str:
    response = api.post("/holdings", json=payload, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def entry(api: TestClient, holding_id: str, day: str, kind: str, amount: str) -> str:
    response = api.post(
        f"/holdings/{holding_id}/entries",
        json={"entry_date": day, "kind": kind, "amount": amount},
        headers=WEB,
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_holding_value_and_yield_come_from_the_informed_balance(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, CDB)
    entry(api, holding_id, "2026-10-31", "balance", "1085.40")

    detail = api.get(f"/holdings/{holding_id}").json()

    holding = detail["holding"]
    assert (holding["current_value"], holding["yield_amount"], holding["as_of"]) == (
        "1085.40",
        "85.40",
        "2026-10-31",
    )
    assert holding["yield_pct"] == "8.54"
    assert [e["kind"] for e in detail["entries"]] == ["balance", "deposit"]
    assert detail["monthly"][-1]["month"] == "2026-11"
    october = next(m for m in detail["monthly"] if m["month"] == "2026-10")
    assert (october["amount"], october["known"]) == ("85.40", True)


def test_net_worth_includes_holdings_but_not_the_reserve(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    api.post("/imports", files={"file": ("c.csv", TRADES, "text/csv")}, headers=WEB)
    create(api, CDB)
    create(api, RESERVA)

    body = api.get("/portfolio").json()

    [summary] = body["summary"]
    assert (summary["current_value"], summary["holdings_value"], summary["net_worth"]) == (
        "1000.00",
        "1000.00",
        "2000.00",
    )
    slices = {s["asset_class"]: s for s in body["classes"]}
    assert slices["renda_fixa"]["current_value"] == "1000.00"
    assert slices["renda_fixa"]["weight_pct"] == "50.00"
    assert "caixa" not in slices  # a reserva fica fora das classes
    assert {h["name"] for h in body["holdings"]} == {CDB["name"], RESERVA["name"]}


def test_contribution_plan_counts_fixed_income(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    api.post("/imports", files={"file": ("c.csv", TRADES, "text/csv")}, headers=WEB)
    create(api, CDB)
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "renda_fixa": "50"}},
        headers=WEB,
    )

    plan = api.post(
        "/allocation/plan", json={"currency": "BRL", "amount": "100.00"}, headers=WEB
    ).json()

    assert {item["asset_class"]: item["amount"] for item in plan["items"]} == {
        "acoes": "50.00",
        "renda_fixa": "50.00",
    }


def test_reserve_overview_goal_and_coverage(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, RESERVA)
    entry(api, holding_id, "2026-10-31", "balance", "10090.00")
    response = api.put(
        "/reserve/goal/BRL", json={"monthly_cost": "4000.00", "months": 6}, headers=WEB
    )
    assert response.status_code == 204

    [reserve] = api.get("/reserve").json()

    assert reserve["current_value"] == "10090.00"
    assert reserve["yield_total"] == "90.00"
    assert reserve["last_known"]["month"] == "2026-10"
    assert reserve["goal"] == {"monthly_cost": "4000.00", "months": 6, "target": "24000.00"}
    assert reserve["months_covered"] == "2.52"
    assert len(reserve["monthly"]) == 3  # set a nov
    assert api.delete("/reserve/goal/BRL", headers=WEB).status_code == 204
    assert api.delete("/reserve/goal/BRL", headers=WEB).status_code == 404


def test_holding_can_be_edited_but_not_change_currency(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, CDB)

    renamed = {**CDB, "name": "CDB 2028", "is_emergency_reserve": True}
    assert api.put(f"/holdings/{holding_id}", json=renamed, headers=WEB).status_code == 204
    usd = {**CDB, "currency": "USD"}
    assert api.put(f"/holdings/{holding_id}", json=usd, headers=WEB).status_code == 422

    holding = api.get(f"/holdings/{holding_id}").json()["holding"]
    assert (holding["name"], holding["is_emergency_reserve"]) == ("CDB 2028", True)


@pytest.mark.parametrize(
    "payload",
    [
        {**CDB, "name": "   "},
        {**CDB, "name": "x" * 81},
        {**CDB, "asset_class": "stocks"},  # classe de outra moeda
        {**CDB, "asset_class": "invalida"},
        {**CDB, "currency": "EUR"},
        {**CDB, "first_entry": {"entry_date": "2026-01-05", "kind": "deposit", "amount": "0"}},
        {**CDB, "first_entry": {"entry_date": "2026-01-05", "kind": "deposit", "amount": "1.001"}},
        {**CDB, "first_entry": {"entry_date": "0026-01-05", "kind": "deposit", "amount": "1"}},
        {**CDB, "name": "Conta corrente ag 0001 cc 12345-6"},
        {**CDB, "institution": "Banco X conta 98765"},
        {**CDB, "name": "Reserva CPF 123.456.789-00"},
    ],
)
def test_invalid_holdings_are_rejected(api: TestClient, payload: dict[str, object]) -> None:
    login_as(api, "ana@example.com")

    assert api.post("/holdings", json=payload, headers=WEB).status_code == 422
    assert api.get("/holdings").json() == []


def test_entries_can_be_deleted_and_changes_are_audited(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, CDB)
    entry_id = entry(api, holding_id, "2026-02-01", "withdrawal", "100.00")

    assert api.delete(f"/holdings/{holding_id}/entries/{entry_id}", headers=WEB).status_code == 204
    assert api.delete(f"/holdings/{holding_id}", headers=WEB).status_code == 204

    assert api.get("/holdings").json() == []
    actions = [item["action"] for item in api.get("/account/activity", headers=WEB).json()]
    assert actions[:4] == [
        "holding.deleted",
        "holding.entry_deleted",
        "holding.entry_added",
        "holding.created",
    ]
    details = " ".join(item["detail"] for item in api.get("/account/activity", headers=WEB).json())
    assert "100" not in details  # auditoria sem valores


def test_users_never_see_or_touch_each_others_holdings(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, CDB)
    entry_id = entry(api, holding_id, "2026-02-01", "deposit", "50.00")
    api.put("/reserve/goal/BRL", json={"monthly_cost": "4000.00", "months": 6}, headers=WEB)
    login_as(api, "bia@example.com")

    assert api.get("/holdings").json() == []
    assert api.get("/reserve").json() == []
    assert api.get(f"/holdings/{holding_id}").status_code == 404
    assert api.put(f"/holdings/{holding_id}", json=CDB, headers=WEB).status_code == 404
    assert api.delete(f"/holdings/{holding_id}", headers=WEB).status_code == 404
    new_entry = {"entry_date": "2026-03-01", "kind": "deposit", "amount": "1.00"}
    assert (
        api.post(f"/holdings/{holding_id}/entries", json=new_entry, headers=WEB).status_code == 404
    )
    assert api.delete(f"/holdings/{holding_id}/entries/{entry_id}", headers=WEB).status_code == 404
    assert api.get("/holdings/123").status_code == 404
    assert api.get("/portfolio").json()["holdings"] == []


def test_holding_routes_require_login_and_the_web_header(api: TestClient) -> None:
    assert api.get("/holdings").status_code == 401
    assert api.get("/reserve").status_code == 401
    login_as(api, "ana@example.com")

    assert api.post("/holdings", json=CDB).status_code == 403
    holding_id = create(api, CDB)
    assert api.delete(f"/holdings/{holding_id}").status_code == 403
    goal = {"monthly_cost": "1.00", "months": 1}
    assert api.put("/reserve/goal/BRL", json=goal).status_code == 403


def test_starting_balance_is_not_yield(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    first = {"entry_date": "2026-09-01", "kind": "balance", "amount": "30000.00"}
    holding_id = create(api, {**RESERVA, "first_entry": first})
    entry(api, holding_id, "2026-10-01", "balance", "30270.00")

    holding = api.get(f"/holdings/{holding_id}").json()["holding"]

    assert (holding["current_value"], holding["yield_amount"], holding["incomplete"]) == (
        "30270.00",
        "270.00",
        False,
    )


def test_holding_and_reserve_are_compared_with_the_cdi_of_the_same_days(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    first = {"entry_date": "2026-09-01", "kind": "deposit", "amount": "10000.00"}
    holding_id = create(api, {**RESERVA, "first_entry": first})
    entry(api, holding_id, "2026-10-01", "balance", "10088.00")

    detail = api.get(f"/holdings/{holding_id}").json()
    [reserve] = api.get("/reserve").json()

    last = detail["vs_cdi"]["last"]
    # 22 dias úteis de 01/09 a 30/09 a 0,04% ao dia (CDI falso dos testes).
    assert (last["start"], last["end"], last["yield_pct"], last["cdi_pct"]) == (
        "2026-09-01",
        "2026-10-01",
        "0.88",
        "0.88",
    )
    assert last["pct_of_cdi"] is not None
    assert detail["vs_cdi"]["twelve_months"]["pct_of_cdi"] == last["pct_of_cdi"]
    assert reserve["cdi"]["pct_of_cdi"] == last["pct_of_cdi"]
    assert reserve["cdi"]["holdings"][0]["holding_id"] == holding_id


def test_without_cdi_there_is_no_comparison_and_no_error(api: TestClient) -> None:
    from carteira.api.deps import get_rate_provider  # noqa: PLC0415

    api.app.dependency_overrides[get_rate_provider] = lambda: None  # type: ignore[attr-defined]
    login_as(api, "ana@example.com")
    first = {"entry_date": "2026-09-01", "kind": "deposit", "amount": "10000.00"}
    holding_id = create(api, {**RESERVA, "first_entry": first})
    entry(api, holding_id, "2026-10-01", "balance", "10088.00")

    detail = api.get(f"/holdings/{holding_id}")
    [reserve] = api.get("/reserve").json()

    assert detail.status_code == 200
    assert detail.json()["vs_cdi"] is None
    assert reserve["cdi"] is None or reserve["cdi"]["holdings"] == []


def test_usd_holdings_have_no_cdi_comparison(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    usd = {**CDB, "currency": "USD", "asset_class": "caixa", "first_entry": None}
    holding_id = create(api, usd)
    entry(api, holding_id, "2026-09-01", "deposit", "100.00")
    entry(api, holding_id, "2026-10-01", "balance", "101.00")

    assert api.get(f"/holdings/{holding_id}").json()["vs_cdi"] is None


def test_maturity_and_agreed_rate_are_saved_edited_and_exported(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, {**CDB, "maturity_date": "2028-03-10", "rate_label": "110% do CDI"})

    saved = api.get(f"/holdings/{holding_id}").json()["holding"]
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    edited = {k: v for k, v in CDB.items() if k != "first_entry"}
    assert api.put(f"/holdings/{holding_id}", json=edited, headers=WEB).status_code < 300
    cleared = api.get(f"/holdings/{holding_id}").json()["holding"]

    assert (saved["maturity_date"], saved["rate_label"]) == ("2028-03-10", "110% do CDI")
    assert exported["holdings"][0]["maturity_date"] == "2028-03-10"
    assert (cleared["maturity_date"], cleared["rate_label"]) == (None, None)


@pytest.mark.parametrize(
    "extra",
    [
        {"maturity_date": "2150-01-01"},
        {"rate_label": "conta 12345-6"},
        {"rate_label": "x" * 41},
    ],
)
def test_bad_maturity_or_rate_is_refused(api: TestClient, extra: dict[str, str]) -> None:
    login_as(api, "ana@example.com")

    assert api.post("/holdings", json={**CDB, **extra}, headers=WEB).status_code == 422


def test_reserve_separates_what_only_matures_later(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    create(api, RESERVA)
    create(api, {**RESERVA, "name": "CDB longo", "maturity_date": "2028-03-10"})
    create(api, {**RESERVA, "name": "CDB vencido", "maturity_date": "2026-10-01"})
    api.put("/reserve/goal/BRL", json={"monthly_cost": "4000.00", "months": 6}, headers=WEB)

    [reserve] = api.get("/reserve").json()

    assert reserve["current_value"] == "30000.00"
    assert reserve["locked_value"] == "10000.00"
    # A cobertura conta só o que dá para sacar já: 20 mil ÷ 4 mil.
    assert reserve["months_covered"] == "5.00"


FUND = {
    "name": "Previdência",
    "asset_class": "fundos",
    "fund": {"cnpj": "00.000.000/0001-91", "quotas": "10.5"},
}


def test_fund_value_comes_from_the_public_quota_only_when_asked(api: TestClient) -> None:
    class Published:
        asked = 0

        def quotas(self) -> dict[str, FundQuota]:
            self.asked += 1
            return {"00000000000191": FundQuota(date(2026, 11, 3), Decimal("45.6859154"))}

    source = Published()
    api.app.dependency_overrides[get_fund_quota_provider] = lambda: source  # type: ignore[attr-defined]
    login_as(api, "ana@example.com")
    holding_id = create(api, FUND)

    quiet = api.get(f"/holdings/{holding_id}").json()["holding"]
    assert (quiet["fund"], quiet["fund_quote"], source.asked) == (
        {"cnpj": "00000000000191", "quotas": "10.5"},
        None,
        0,
    )
    [listed] = api.get("/holdings", params={"quotes": True}, headers=WEB).json()
    assert listed["fund_quote"] == {
        "value": "479.70",
        "quota": "45.6859154",
        "base_date": "2026-11-03",
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"fund": {"cnpj": "00.000.000/0001-92", "quotas": "1"}},
        {"fund": {"cnpj": "00.000.000/0001-91", "quotas": "0"}},
        {"asset_class": "renda_fixa"},
    ],
)
def test_invalid_fund_link_is_refused(api: TestClient, changes: dict[str, object]) -> None:
    login_as(api, "ana@example.com")
    assert api.post("/holdings", json=FUND | changes, headers=WEB).status_code == 422


def test_redeem_order_is_isolated_and_reads_the_amount(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    create(api, CDB | {"tax_regime": "exempt"})
    found = api.get("/holdings/redeem-order", params={"amount": "400.00"}).json()
    assert [(i["name"], i["take"]["net"]) for i in found["items"]] == [(CDB["name"], "400.00")]
    assert found["missing"] == "0.00"
    assert api.get("/holdings/redeem-order", params={"amount": "0"}).status_code == 422

    login_as(api, "bia@example.com")
    empty = {"items": [], "unknown": [], "missing": "400.00"}
    assert api.get("/holdings/redeem-order", params={"amount": "400.00"}).json() == empty


def redeem(api: TestClient, holding_id: str, on: str, amount: str) -> int:
    body = {"on": on, "amount": amount}
    return api.post(f"/holdings/{holding_id}/redeem", json=body, headers=WEB).status_code


def test_a_full_redemption_sets_the_value_received_and_closes(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, CDB)
    entry(api, holding_id, "2026-10-31", "balance", "1085.40")

    assert redeem(api, holding_id, "2026-11-10", "1070.15") == 204

    holding = api.get(f"/holdings/{holding_id}").json()["holding"]
    assert (holding["closed"], holding["withdrawals"], holding["yield_amount"]) == (
        True,
        "1070.15",
        "70.15",
    )
    # O segundo clique não repete.
    assert redeem(api, holding_id, "2026-11-10", "1070.15") == 422
    assert len(api.get(f"/holdings/{holding_id}").json()["entries"]) == 4


def test_a_redemption_before_a_later_entry_or_without_value_is_refused(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, CDB)
    entry(api, holding_id, "2026-10-31", "balance", "1085.40")
    assert redeem(api, holding_id, "2026-10-01", "1000.00") == 422
    assert redeem(api, holding_id, "2026-11-10", "0") == 422
    assert not api.get(f"/holdings/{holding_id}").json()["holding"]["closed"]


def test_another_person_cannot_redeem_my_investment(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, CDB)
    login_as(api, "bia@example.com")
    assert redeem(api, holding_id, "2026-11-10", "1000.00") == 404
