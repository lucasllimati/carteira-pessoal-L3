"""Proventos: cadastro manual, Excel de Movimentação da B3, visão geral e isolamento."""

import io
from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from carteira.api.deps import get_inflation_provider, today
from carteira.domain.calendar import YearMonth

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 11, 16)
DIVIDEND = {"pay_date": "2026-10-15", "ticker": "ITSA4", "kind": "dividendo", "amount": "12.34"}
TRADES = "\n".join(
    ["data;ticker;operacao;quantidade;preco;custos", "10/01/2026;ITSA4;compra;100;10,00;0"]
).encode()


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def movimentacao(*rows: list[object]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(
        [
            "Entrada/Saída",
            "Data",
            "Movimentação",
            "Produto",
            "Instituição",
            "Quantidade",
            "Preço unitário",
            "Valor da Operação",
        ]
    )
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


EXTRATO = movimentacao(
    ["Credito", "15/09/2026", "Dividendo", "ITSA4 - ITAUSA S.A.", "CORRETORA", 100, 0.2, 20.0],
    ["Credito", "14/10/2026", "Rendimento", "MXRF11 - FII", "CORRETORA", 10, 0.1, 1.0],
    ["Credito", "20/10/2026", "Transferência - Liquidação", "ITSA4 - ITAUSA", "C", 100, 10, 1000],
)


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(api: TestClient, content: bytes, name: str) -> dict[str, object]:
    response = api.post(
        "/imports", files={"file": (name, content, "application/octet-stream")}, headers=WEB
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_manual_income_shows_in_summary_months_and_ranking(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, TRADES, "c.csv")  # ITSA4 com custo de R$ 1.000,00

    response = api.post("/income", json=DIVIDEND, headers=WEB)

    assert response.status_code == 201
    data = api.get("/income").json()
    [summary] = data["summary"]
    assert (summary["last_12_months"], summary["this_month"]) == ("12.34", "0.00")
    # O primeiro provento foi em outubro: um mês fechado de histórico, e não 12.
    assert (summary["monthly_average"], summary["average_months"]) == ("12.34", 1)
    assert (summary["estimated_12_months"], summary["estimated_total"]) == ("0.00", "0.00")
    assert summary["previous_month"] == "12.34"
    assert [(m["month"], m["amount"]) for m in data["months"]] == [
        ("2026-10", "12.34"),
        ("2026-11", "0.00"),
    ]
    assert data["tickers"] == [
        {
            "ticker": "ITSA4",
            "currency": "BRL",
            "last_12_months": "12.34",
            "total": "12.34",
            "current_12_months": "12.34",
            "yield_on_cost": "1.23",
            "parts": [],
            "class_key": "acoes",
        }
    ]
    [event] = data["events"]
    assert (event["kind"], event["amount"], event["source"]) == ("dividendo", "12.34", "manual")


@pytest.mark.parametrize(
    "payload",
    [
        {**DIVIDEND, "amount": "0"},
        {**DIVIDEND, "amount": "1.005"},
        {**DIVIDEND, "kind": "bonus"},
        {**DIVIDEND, "ex_date": "2026-10-20"},
        {**DIVIDEND, "currency": "EUR"},
    ],
)
def test_invalid_income_is_rejected(api: TestClient, payload: dict[str, str]) -> None:
    login_as(api, "ana@example.com")

    assert api.post("/income", json=payload, headers=WEB).status_code == 422


def test_b3_statement_imports_income_and_settlements_and_is_idempotent(
    api: TestClient,
) -> None:
    login_as(api, "ana@example.com")

    first = send(api, EXTRATO, "movimentacao.xlsx")
    again = send(api, EXTRATO, "movimentacao.xlsx")

    assert (first["kind"], first["inserted"], first["source"]) == (
        "statement",
        3,
        "b3_movimentacao",
    )
    assert {item["kind"]: item["inserted"] for item in first["breakdown"]} == {
        "trades": 1,
        "events": 0,
        "income": 2,
        "fixed_income": 0,
    }
    assert again["already_imported"] is True
    events = api.get("/income").json()["events"]
    assert sorted((e["ticker"], e["kind"], e["source"]) for e in events) == [
        ("ITSA4", "dividendo", "import"),
        ("MXRF11", "rendimento", "import"),
    ]
    [trade] = api.get("/trades").json()  # a liquidação virou compra
    assert (trade["ticker"], trade["side"], trade["trade_date"]) == ("ITSA4", "buy", "2026-10-20")


def test_undoing_the_statement_import_removes_its_income(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    import_id = send(api, EXTRATO, "movimentacao.xlsx")["import_id"]

    assert api.delete(f"/imports/{import_id}", headers=WEB).status_code == 204

    assert api.get("/income").json()["events"] == []


def test_imported_income_shows_its_file(api: TestClient) -> None:
    """Editar e excluir importados: `test_import_edits_routes.py`."""
    login_as(api, "ana@example.com")
    send(api, EXTRATO, "movimentacao.xlsx")

    event = api.get("/income").json()["events"][0]

    assert (event["source"], event["import_file_name"], event["edited_at"]) == (
        "import",
        "movimentacao.xlsx",
        None,
    )


def test_manual_income_can_be_deleted_and_is_audited(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    event_id = api.post("/income", json=DIVIDEND, headers=WEB).json()["id"]

    assert api.delete(f"/income/{event_id}", headers=WEB).status_code == 204

    assert api.get("/income").json()["events"] == []
    actions = [item["action"] for item in api.get("/account/activity", headers=WEB).json()]
    assert actions[:2] == ["income.deleted", "income.created"]


def test_users_never_see_each_others_income(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    event_id = api.post("/income", json=DIVIDEND, headers=WEB).json()["id"]
    login_as(api, "bia@example.com")

    data = api.get("/income").json()
    assert (data["events"], data["summary"], data["months"]) == ([], [], [])
    assert api.delete(f"/income/{event_id}", headers=WEB).status_code == 404
    assert api.delete("/income/123", headers=WEB).status_code == 404


def test_income_routes_require_login_and_the_web_header(api: TestClient) -> None:
    assert api.get("/income").status_code == 401
    login_as(api, "ana@example.com")

    assert api.post("/income", json=DIVIDEND).status_code == 403
    event_id = api.post("/income", json=DIVIDEND, headers=WEB).json()["id"]
    assert api.delete(f"/income/{event_id}").status_code == 403


def test_identical_lines_in_one_statement_are_both_kept(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    twice = movimentacao(
        ["Credito", "15/09/2026", "Dividendo", "ITSA4 - ITAUSA", "CORRETORA A", 100, 0.2, 20.0],
        ["Credito", "15/09/2026", "Dividendo", "ITSA4 - ITAUSA", "CORRETORA B", 100, 0.2, 20.0],
    )

    result = send(api, twice, "duas-corretoras.xlsx")

    assert (result["inserted"], result["duplicates"]) == (2, 0)


def test_manual_income_is_not_duplicated_by_a_later_import(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    manual = {"pay_date": "2026-09-15", "ticker": "ITSA4", "kind": "dividendo", "amount": "20.00"}
    api.post("/income", json=manual, headers=WEB)

    result = send(api, EXTRATO, "movimentacao.xlsx")

    assert (result["inserted"], result["duplicates"]) == (2, 1)  # 1 provento + 1 compra
    assert len(api.get("/income").json()["events"]) == 2


def test_announced_future_income_appears_in_the_monthly_series(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    future = {"pay_date": "2027-01-20", "ticker": "ITSA4", "kind": "jcp", "amount": "5.00"}
    api.post("/income", json=future, headers=WEB)

    months = api.get("/income").json()["months"]

    assert months[-1] == {"month": "2027-01", "currency": "BRL", "amount": "5.00"}
    assert sum(Decimal(m["amount"]) for m in months) == Decimal("5.00")


def test_account_limit_blocks_new_income(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from carteira.application import income as income_module  # noqa: PLC0415

    monkeypatch.setattr(income_module, "MAX_INCOME_PER_USER", 0)
    login_as(api, "ana@example.com")

    assert api.post("/income", json=DIVIDEND, headers=WEB).status_code == 422


def test_the_outlook_brings_the_next_twelve_months(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    future = {"pay_date": "2027-01-20", "ticker": "ITSA4", "kind": "jcp", "amount": "5.00"}
    api.post("/income", json=future, headers=WEB)

    outlook = api.get("/income").json()["outlook"]

    assert len(outlook) == 12
    january = next(m for m in outlook if m["month"] == "2027-01")
    assert (january["recorded"], january["estimated"], january["announced"]) == (
        "5.00",
        "0.00",
        "0.00",
    )
    assert january["expected"] == "5.00"
    login_as(api, "bia@example.com")
    assert api.get("/income").json()["outlook"] == []


def test_the_projection_opens_by_asset_and_the_payment_by_share(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    trades = "data;ticker;operacao;quantidade;preco;custos\n02/01/2025;HGLG11;compra;10;160,00;0"
    sent = api.post("/imports", files={"file": ("a.csv", trades, "text/csv")}, headers=WEB)
    assert sent.status_code == 201, sent.text
    base = {"ticker": "HGLG11", "kind": "rendimento"}
    for month in range(1, 11):
        paid = base | {"pay_date": f"2026-{month:02d}-14", "amount": "11.00"}
        assert api.post("/income", json=paid, headers=WEB).status_code == 201

    body = api.get("/income").json()

    assert {event["per_unit"] for event in body["events"]} == {"1.1"}
    march = next(m for m in body["outlook"] if m["month"] == "2027-03")
    assert (march["expected"], march["low"], march["eventual"]) == ("11.00", "11.00", "0.00")
    (row,) = march["assets"]
    assert (row["ticker"], row["quantity"], row["projected"]) == ("HGLG11", "10", "11.00")
    assert row["per_share"] == {
        "basis": "last_year",
        "normal": "1.1",
        "low": "1.1",
        "eventual": "0",
        "low_month": "2026-01",
    }
    last = body["checked"][-1]
    assert (last["month"], last["projected"], last["received"]) == ("2026-10", "11.00", "11.00")


def test_real_growth_needs_two_years_and_is_only_mine(api: TestClient) -> None:
    class Ipca:
        def monthly_ipca(self, start: date, end: date) -> dict[YearMonth, Decimal]:
            return {YearMonth(2024, 1).shift(i): Decimal(0) for i in range(34)}

    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_inflation_provider] = Ipca
    try:
        assert api.get("/income/real-growth").status_code == 401
        login_as(api, "ana@example.com")
        assert api.get("/income/real-growth").json() is None
        for day, amount in (("2024-11-10", "100.00"), ("2026-03-10", "125.00")):
            body = {**DIVIDEND, "pay_date": day, "amount": amount}
            assert api.post("/income", json=body, headers=WEB).status_code == 201
        assert api.get("/income/real-growth").json() == {
            "first": "2025-11",
            "last": "2026-10",
            "before": "100.00",
            "now": "125.00",
            "pct": "25.0",
            "before_real": "100.00",
            "now_real": "125.00",
            "real_pct": "25.0",
        }
        login_as(api, "bia@example.com")
        assert api.get("/income/real-growth").json() is None
    finally:
        overrides.pop(get_inflation_provider, None)


def test_income_cuts_compare_the_last_month_with_the_usual_one(api: TestClient) -> None:
    assert api.get("/income/cuts").status_code == 401
    login_as(api, "ana@example.com")
    trade = {
        "ticker": "MXRF11",
        "side": "buy",
        "quantity": "100",
        "unit_price": "10.00",
        "trade_date": "2026-01-05",
        "fees": "0",
    }
    assert api.post("/trades", json=trade, headers=WEB).status_code == 201
    for month, amount in ((8, "10.00"), (9, "10.00"), (10, "10.00"), (11, "7.00")):
        body = {
            "ticker": "MXRF11",
            "kind": "rendimento",
            "pay_date": f"2026-{month:02d}-10",
            "amount": amount,
        }
        assert api.post("/income", json=body, headers=WEB).status_code == 201

    assert api.get("/income/cuts").json() == {
        "items": [
            {
                "ticker": "MXRF11",
                "month": "2026-11",
                "paid": "0.0700",
                "usual": "0.1000",
                "pct": "-30.0",
            }
        ]
    }
    login_as(api, "bia@example.com")
    assert api.get("/income/cuts").json() == {"items": []}
