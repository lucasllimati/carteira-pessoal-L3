"""Provento por cota (ADR 0023): corrigir o passado refaz o provento dali para frente."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 11, 16)
BUY = {
    "trade_date": "2020-03-02",
    "ticker": "HGLG11",
    "side": "buy",
    "quantity": "10",
    "unit_price": "150.00",
    "fees": "0",
    "currency": "BRL",
}
PER_SHARE = {
    "pay_date": "2020-06-15",
    "ex_date": "2020-05-29",
    "ticker": "HGLG11",
    "kind": "rendimento",
    "per_share": "1.10",
}


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def buy(api: TestClient, **changes: str) -> str:
    response = api.post("/trades", json={**BUY, **changes}, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def events(api: TestClient) -> list[dict[str, object]]:
    return api.get("/income").json()["events"]  # type: ignore[no-any-return]


def test_per_share_income_takes_the_position_on_the_ex_date(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    buy(api)
    buy(api, trade_date="2020-06-01", quantity="5")  # depois da data com: não conta

    response = api.post("/income", json=PER_SHARE, headers=WEB)

    assert response.status_code == 201, response.text
    [event] = events(api)
    assert (event["amount"], event["quantity"], event["per_share"]) == ("11.00", "10", "1.1")


def test_fixing_an_old_trade_redoes_the_income_from_then_on(api: TestClient) -> None:
    """O exemplo do dono: lançou 10 HGLG11 em 2020, eram 1000."""
    login_as(api, "ana@example.com")
    trade_id = buy(api)
    api.post("/income", json=PER_SHARE, headers=WEB)
    later = {**PER_SHARE, "pay_date": "2021-06-15", "ex_date": "2021-05-31"}
    api.post("/income", json=later, headers=WEB)
    before = {**PER_SHARE, "pay_date": "2020-02-14", "ex_date": "2020-01-31"}
    buy(api, trade_date="2020-01-02", ticker="KNRI11")
    api.post("/income", json={**before, "ticker": "KNRI11"}, headers=WEB)

    response = api.put(f"/trades/{trade_id}", json={**BUY, "quantity": "1000"}, headers=WEB)

    assert response.status_code == 200, response.text
    amounts = {(e["ticker"], e["pay_date"]): (e["amount"], e["quantity"]) for e in events(api)}
    assert amounts == {
        ("HGLG11", "2020-06-15"): ("1100.00", "1000"),
        ("HGLG11", "2021-06-15"): ("1100.00", "1000"),
        ("KNRI11", "2020-02-14"): ("11.00", "10"),  # outro ativo: intocado
    }
    summary = api.get("/income").json()["tickers"]
    assert {t["ticker"]: t["total"] for t in summary}["HGLG11"] == "2200.00"


def test_a_new_buy_before_the_ex_date_also_counts(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    buy(api)
    api.post("/income", json=PER_SHARE, headers=WEB)

    buy(api, trade_date="2020-04-01", quantity="90")

    [event] = events(api)
    assert (event["amount"], event["quantity"]) == ("110.00", "100")


def test_income_without_shares_on_the_ex_date_stays_and_is_flagged(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    trade_id = buy(api)
    api.post("/income", json=PER_SHARE, headers=WEB)

    response = api.put(f"/trades/{trade_id}", json={**BUY, "trade_date": "2020-06-01"}, headers=WEB)

    assert response.status_code == 200, response.text
    [event] = events(api)
    assert (event["amount"], event["quantity"]) == ("11.00", "10")  # não some
    issues = api.get("/portfolio/issues", headers=WEB).json()["items"]
    assert {"kind": "income_without_position", "ticker": "HGLG11"}.items() <= issues[0].items()


def test_fixed_total_income_is_not_touched(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    trade_id = buy(api)
    total = {k: v for k, v in PER_SHARE.items() if k != "per_share"} | {"amount": "11.00"}
    api.post("/income", json=total, headers=WEB)

    api.put(f"/trades/{trade_id}", json={**BUY, "quantity": "1000"}, headers=WEB)

    [event] = events(api)
    assert (event["amount"], event["per_share"]) == ("11.00", None)


def test_editing_a_total_into_per_share_turns_the_recalculation_on(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    buy(api, quantity="40")
    total = {"pay_date": "2020-06-15", "ticker": "HGLG11", "kind": "rendimento", "amount": "9"}
    event_id = api.post("/income", json=total, headers=WEB).json()["id"]

    response = api.put(f"/income/{event_id}", json=PER_SHARE, headers=WEB)

    assert response.status_code == 200, response.text
    [event] = events(api)
    assert (event["amount"], event["quantity"], event["per_share"]) == ("44.00", "40", "1.1")


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({**PER_SHARE, "ex_date": "2020-02-01"}, "não tinha cotas"),  # antes da compra
        ({k: v for k, v in PER_SHARE.items() if k != "ex_date"}, "data com"),
        ({**PER_SHARE, "amount": "11.00"}, "valor por cota (um dos"),
        ({k: v for k, v in PER_SHARE.items() if k != "per_share"}, "valor por cota (um dos"),
        ({**PER_SHARE, "per_share": "0"}, None),
    ],
)
def test_per_share_input_is_checked(
    api: TestClient, payload: dict[str, str], message: str | None
) -> None:
    login_as(api, "ana@example.com")
    buy(api)

    response = api.post("/income", json=payload, headers=WEB)

    assert response.status_code == 422
    if message:
        assert message in response.text
    assert events(api) == []


def test_another_persons_trade_never_rescales_my_income(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    buy(api)
    api.post("/income", json=PER_SHARE, headers=WEB)
    login_as(api, "bia@example.com")
    buy(api, quantity="1000")
    api.post("/income", json=PER_SHARE, headers=WEB)

    api.cookies.clear()
    api.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB)

    [event] = events(api)
    assert (event["amount"], event["quantity"]) == ("11.00", "10")


def test_identical_per_share_rows_are_redone_without_clashing(api: TestClient) -> None:
    """Dois lançamentos iguais ganham chaves #1 e #2; refazer os dois não pode colidir."""
    login_as(api, "ana@example.com")
    trade_id = buy(api)
    for _ in range(2):
        assert api.post("/income", json=PER_SHARE, headers=WEB).status_code == 201

    response = api.put(f"/trades/{trade_id}", json={**BUY, "quantity": "1000"}, headers=WEB)

    assert response.status_code == 200, response.text
    assert [(e["amount"], e["quantity"]) for e in events(api)] == [("1100.00", "1000")] * 2


def test_per_share_income_stays_in_its_own_portfolio(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    buy(api)
    api.post("/income", json=PER_SHARE, headers=WEB)
    created = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB)
    assert created.status_code == 201, created.text
    other = {**WEB, "X-Carteira-Portfolio": created.json()["id"]}

    moved = api.post("/trades", json={**BUY, "quantity": "500"}, headers=other)
    refused = api.post("/income", json={**PER_SHARE, "ticker": "KNRI11"}, headers=other)

    assert moved.status_code == 201, moved.text
    [event] = events(api)
    assert (event["amount"], event["quantity"]) == ("11.00", "10")  # carteira principal
    assert refused.status_code == 422


def test_a_total_too_big_for_the_column_keeps_the_row(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    trade_id = buy(api)
    api.post("/income", json={**PER_SHARE, "per_share": "9999999999"}, headers=WEB)

    huge = {**BUY, "quantity": "999999999999", "unit_price": "0.01"}
    response = api.put(f"/trades/{trade_id}", json=huge, headers=WEB)

    assert response.status_code == 200, response.text
    [event] = events(api)
    assert event["quantity"] == "10"  # não coube: fica como estava


def test_export_keeps_the_per_share_value(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    buy(api)
    api.post("/income", json=PER_SHARE, headers=WEB)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 58
    assert [row["per_share"] for row in body["income_events"]] == ["1.1"]


TOTAL = {
    "pay_date": "2020-06-15",
    "ticker": "HGLG11",
    "kind": "rendimento",
    "amount": "11.00",
    "quantity": "10",
}


def ex_date(api: TestClient, income_id: str, day: str) -> int:
    url = f"/income/{income_id}/ex-date"
    return api.put(url, json={"ex_date": day}, headers=WEB).status_code


def test_the_ex_date_alone_can_be_set_on_a_received_income(api: TestClient) -> None:
    """O extrato da B3 não traz a data com: a tela do ativo a informa sem mexer no resto."""
    login_as(api, "ana@example.com")
    buy(api)
    made = api.post("/income", json=TOTAL, headers=WEB).json()["id"]

    assert ex_date(api, made, "2020-05-29") == 204

    (event,) = events(api)
    assert (event["ex_date"], event["amount"], event["quantity"]) == ("2020-05-29", "11.00", "10")
    assert ex_date(api, made, "2020-06-16") == 422  # depois do pagamento


def test_setting_the_ex_date_keeps_the_tax_withheld_abroad(api: TestClient) -> None:
    """Só a data com muda: o bruto (imposto retido lá fora) continua o mesmo."""
    login_as(api, "ana@example.com")
    buy(api, ticker="AAPL", currency="USD", unit_price="150.00")
    usd = {
        "pay_date": "2020-06-15",
        "ticker": "AAPL",
        "kind": "dividendo",
        "amount": "8.50",
        "currency": "USD",
        "withheld": "1.50",
        "quantity": "10",
    }
    made = api.post("/income", json=usd, headers=WEB).json()["id"]
    (before,) = events(api)

    assert ex_date(api, made, "2020-05-29") == 204

    (after,) = events(api)
    assert before["gross_amount"] == "10.00"
    assert (after["gross_amount"], after["amount"], after["ex_date"]) == (
        "10.00",
        "8.50",
        "2020-05-29",
    )


def test_the_ex_date_route_refuses_per_share_and_other_people(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    buy(api)
    per_share = api.post("/income", json=PER_SHARE, headers=WEB).json()["id"]
    total = api.post("/income", json={**TOTAL, "pay_date": "2020-07-15"}, headers=WEB).json()["id"]

    assert ex_date(api, per_share, "2020-05-20") == 422
    assert api.put(f"/income/{total}/ex-date", json={"ex_date": "2020-06-30"}).status_code == 403
    login_as(api, "bia@example.com")
    assert ex_date(api, total, "2020-06-30") == 404
    assert ex_date(api, "nao-e-id", "2020-06-30") == 404
