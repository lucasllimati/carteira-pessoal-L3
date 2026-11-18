"""Extrato de Movimentação da B3 completo: carteira, eventos, renda fixa e duas fontes.

Planilhas sintéticas montadas aqui; nenhum dado real.
"""

import io
from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 11, 16)
LIQ = "Transferência - Liquidação"
BROKER = "CORRETORA EXEMPLO"
NEGOCIACAO_HEADER = [
    "Data do Negócio",
    "Tipo de Movimentação",
    "Mercado",
    "Prazo/Vencimento",
    "Instituição",
    "Código de Negociação",
    "Quantidade",
    "Preço",
    "Valor",
]


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def workbook(header: list[str], *rows: list[object]) -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def movimentacao(*rows: list[object]) -> bytes:
    return workbook(
        [
            "Entrada/Saída",
            "Data",
            "Movimentação",
            "Produto",
            "Instituição",
            "Quantidade",
            "Preço unitário",
            "Valor da Operação",
            "Ticket",
        ],
        *rows,
    )


def negociacao(*rows: list[object]) -> bytes:
    return workbook(NEGOCIACAO_HEADER, *rows)


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(api: TestClient, content: bytes, name: str = "extrato.xlsx") -> dict[str, object]:
    response = api.post(
        "/imports", files={"file": (name, content, "application/octet-stream")}, headers=WEB
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def positions(api: TestClient) -> dict[str, dict[str, object]]:
    return {p["ticker"]: p for p in api.get("/portfolio").json()["positions"]}


STATEMENT = movimentacao(
    ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 10, 1000, "ITSA4"],
    ["Debito", "10/02/2026", LIQ, "PETR4 - PETROBRAS", BROKER, 10, 30, 300, "PETR4"],
    ["Credito", "10/04/2026", "Desdobro", "ITSA4 - ITAUSA", BROKER, 100, "-", "-", "ITSA4"],
    [
        "Credito",
        "12/04/2026",
        "Bonificação em Ativos",
        "ITSA4 - ITAUSA",
        BROKER,
        20,
        "-",
        "-",
        "ITSA4",
    ],
    ["Credito", "15/05/2026", "Dividendo", "ITSA4 - ITAUSA", BROKER, 220, 0.1, 22, "ITSA4"],
    [
        "Credito",
        "02/01/2026",
        "APLICAÇÃO",
        "CDB - CDB0000EX - BANCO EXEMPLO S/A",
        BROKER,
        1,
        500,
        500,
        "CDB",
    ],
    ["Credito", "03/03/2026", "Empréstimo", "ITSA4 - ITAUSA", BROKER, 50, "-", "-", "ITSA4"],
)


def test_statement_builds_positions_events_income_and_fixed_income(api: TestClient) -> None:
    login_as(api, "ana@example.com")

    result = send(api, STATEMENT)

    assert result["kind"] == "statement"
    assert {c["kind"]: (c["read"], c["inserted"]) for c in result["breakdown"]} == {  # type: ignore[union-attr]
        "trades": (2, 1),  # a venda de PETR4 não tem compra antes: recusada
        "events": (2, 2),
        "income": (1, 1),
        "fixed_income": (1, 1),
    }
    [rejected] = result["errors"]  # type: ignore[misc]
    assert rejected["line"] == 3
    assert "PETR4" in rejected["message"]
    assert {s["label"]: s["count"] for s in result["skipped"]} == {"Empréstimo": 1}  # type: ignore[union-attr]
    assert any("sem custo" in note for note in result["notes"])  # type: ignore[union-attr]
    itsa = positions(api)["ITSA4"]
    assert (itsa["quantity"], itsa["total_cost"], itsa["cost_pending"]) == ("220", "1000.00", True)
    [holding] = api.get("/holdings").json()
    assert (holding["asset_class"], holding["current_value"], holding["imported"]) == (
        "renda_fixa",
        "500.00",
        True,
    )


def test_pending_bonus_cost_can_be_informed_and_survives_a_reimport(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    events = api.get("/corporate-events").json()
    bonus = next(e for e in events if e["kind"] == "bonus")
    assert (bonus["cost_pending"], bonus["manual"]) == (True, False)

    response = api.put(
        f"/corporate-events/{bonus['id']}/cost", json={"unit_cost": "5"}, headers=WEB
    )

    assert response.status_code == 204
    itsa = positions(api)["ITSA4"]
    assert (itsa["total_cost"], itsa["cost_pending"]) == ("1100.00", False)
    again = send(api, STATEMENT + b"", "outro-nome.xlsx")  # mesmo conteúdo: já importado
    assert again["already_imported"] is True
    assert len(api.get("/corporate-events").json()) == 2


def test_cost_cannot_be_set_on_a_split(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    split = next(e for e in api.get("/corporate-events").json() if e["kind"] == "split")

    response = api.put(
        f"/corporate-events/{split['id']}/cost", json={"unit_cost": "1"}, headers=WEB
    )

    assert response.status_code == 422


def test_undoing_the_statement_removes_everything_it_brought(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    import_id = send(api, STATEMENT)["import_id"]

    assert api.delete(f"/imports/{import_id}", headers=WEB).status_code == 204

    assert api.get("/portfolio").json()["positions"] == []
    assert api.get("/corporate-events").json() == []
    assert api.get("/holdings").json() == []
    assert api.get("/income").json()["events"] == []


def test_negociacao_then_statement_does_not_duplicate(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(
        api,
        negociacao(
            ["08/01/2026", "Compra", "Mercado à Vista", "-", BROKER, "ITSA4", 100, 10, 1000]
        ),
        "neg.xlsx",
    )

    result = send(api, STATEMENT)

    assert {c["kind"]: c["inserted"] for c in result["breakdown"]}["trades"] == 0  # type: ignore[union-attr]
    assert any("outra fonte" in note for note in result["notes"])  # type: ignore[union-attr]
    assert positions(api)["ITSA4"]["quantity"] == "220"


def test_statement_then_negociacao_does_not_duplicate(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)

    result = send(
        api,
        negociacao(
            ["08/01/2026", "Compra", "Mercado à Vista", "-", BROKER, "ITSA4", 100, 10, 1000]
        ),
        "neg.xlsx",
    )

    assert (result["inserted"], result["duplicates"]) == (0, 1)
    assert positions(api)["ITSA4"]["quantity"] == "220"


def test_manual_events_follow_the_ledger_rules(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    split = {"event_date": "2026-06-01", "ticker": "ITSA4", "kind": "split", "quantity": "220"}
    orphan = {"event_date": "2026-06-01", "ticker": "BBAS3", "kind": "split", "quantity": "1"}

    created = api.post("/corporate-events", json=split, headers=WEB)
    assert created.status_code == 201
    assert api.post("/corporate-events", json=orphan, headers=WEB).status_code == 422
    assert positions(api)["ITSA4"]["quantity"] == "440"
    event_id = created.json()["id"]
    imported = next(e for e in api.get("/corporate-events").json() if not e["manual"])
    assert api.delete(f"/corporate-events/{imported['id']}", headers=WEB).status_code == 409
    assert api.delete(f"/corporate-events/{event_id}", headers=WEB).status_code == 204
    assert positions(api)["ITSA4"]["quantity"] == "220"


def test_imported_fixed_income_entries_leave_only_by_undoing_the_import(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    [holding] = api.get("/holdings").json()
    [entry] = api.get(f"/holdings/{holding['id']}").json()["entries"]

    response = api.delete(f"/holdings/{holding['id']}/entries/{entry['id']}", headers=WEB)

    assert response.status_code == 409


def test_users_never_see_or_touch_each_others_events(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    event_id = api.get("/corporate-events").json()[0]["id"]
    login_as(api, "bia@example.com")

    assert api.get("/corporate-events").json() == []
    cost = {"unit_cost": "1"}
    assert api.put(f"/corporate-events/{event_id}/cost", json=cost, headers=WEB).status_code == 404
    assert api.delete(f"/corporate-events/{event_id}", headers=WEB).status_code == 404
    assert api.delete("/corporate-events/123", headers=WEB).status_code == 404


def test_event_routes_require_login_and_the_web_header(api: TestClient) -> None:
    assert api.get("/corporate-events").status_code == 401
    login_as(api, "ana@example.com")
    split = {"event_date": "2026-06-01", "ticker": "ITSA4", "kind": "split", "quantity": "1"}

    assert api.post("/corporate-events", json=split).status_code == 403
