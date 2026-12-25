"""Extrato de Movimentação da B3 completo: carteira, eventos, renda fixa e duas fontes.

Planilhas sintéticas montadas aqui; nenhum dado real.
"""

import io
import uuid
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


def send(
    api: TestClient, content: bytes, name: str = "extrato.xlsx", *, restore: bool = False
) -> dict[str, object]:
    response = api.post(
        "/imports",
        files={"file": (name, content, "application/octet-stream")},
        data={"restore_excluded": "true"} if restore else None,
        headers=WEB,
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
    assert result["errors"] == []
    [rejected] = result["rejected"]  # type: ignore[misc]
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


def event_body(event: dict[str, object], **changes: object) -> dict[str, object]:
    keys = ("event_date", "ticker", "kind", "quantity", "currency", "unit_cost")
    return {**{key: event[key] for key in keys}, **changes}


def test_an_imported_event_can_be_edited_in_place_and_stays_after_a_reimport(
    api: TestClient,
) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    bonus = next(e for e in api.get("/corporate-events").json() if e["kind"] == "bonus")

    response = api.put(
        f"/corporate-events/{bonus['id']}",
        json=event_body(bonus, quantity="30", unit_cost="5"),
        headers=WEB,
    )

    assert response.status_code == 200
    assert response.json() == {"id": bonus["id"]}
    assert positions(api)["ITSA4"]["quantity"] == "230"
    edited = next(e for e in api.get("/corporate-events").json() if e["kind"] == "bonus")
    assert (edited["id"], edited["manual"], edited["quantity"], edited["unit_cost"]) == (
        bonus["id"],
        False,
        "30",
        "5",
    )
    # Outro arquivo (conteúdo diferente) com a mesma linha de bonificação: a chave do evento
    # editado continua a do arquivo, então a linha é reconhecida e a versão antiga não volta.
    second = movimentacao(
        ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 10, 1000, "ITSA4"],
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
        ["Credito", "20/05/2026", "Dividendo", "ITSA4 - ITAUSA", BROKER, 230, 0.1, 23, "ITSA4"],
    )
    again = send(api, second, "segundo.xlsx")
    assert again.get("already_imported") is not True
    assert len(api.get("/corporate-events").json()) == 2
    assert positions(api)["ITSA4"]["quantity"] == "230"
    kept = next(e for e in api.get("/corporate-events").json() if e["kind"] == "bonus")
    assert (kept["quantity"], kept["unit_cost"]) == ("30", "5")


def test_a_manual_event_can_be_edited(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    split = {"event_date": "2026-06-01", "ticker": "ITSA4", "kind": "split", "quantity": "220"}
    event_id = api.post("/corporate-events", json=split, headers=WEB).json()["id"]
    assert positions(api)["ITSA4"]["quantity"] == "440"

    moved = api.put(
        f"/corporate-events/{event_id}",
        json={**split, "event_date": "2026-06-02", "quantity": "110"},
        headers=WEB,
    )

    assert moved.status_code == 200
    assert positions(api)["ITSA4"]["quantity"] == "330"
    edited = next(e for e in api.get("/corporate-events").json() if e["id"] == event_id)
    assert (edited["event_date"], edited["quantity"], edited["manual"]) == (
        "2026-06-02",
        "110",
        True,
    )


def test_a_manual_event_edited_into_another_one_gets_its_own_key(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    first = {"event_date": "2026-06-01", "ticker": "ITSA4", "kind": "bonus", "quantity": "5"}
    second = {**first, "event_date": "2026-06-02"}
    first_id = api.post("/corporate-events", json=first, headers=WEB).json()["id"]
    second_id = api.post("/corporate-events", json=second, headers=WEB).json()["id"]

    same = api.put(f"/corporate-events/{second_id}", json=first, headers=WEB)  # fica idêntico
    untouched = api.put(f"/corporate-events/{first_id}", json=first, headers=WEB)  # a própria chave

    assert (same.status_code, untouched.status_code) == (200, 200)
    manual = [e for e in api.get("/corporate-events").json() if e["manual"]]
    assert sorted(e["id"] for e in manual) == sorted([first_id, second_id])
    assert {e["event_date"] for e in manual} == {"2026-06-01"}
    assert positions(api)["ITSA4"]["quantity"] == "230"


def test_an_edit_that_breaks_the_ledger_is_refused_and_changes_nothing(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    split = next(e for e in api.get("/corporate-events").json() if e["kind"] == "split")

    orphan = api.put(
        f"/corporate-events/{split['id']}", json=event_body(split, ticker="BBAS3"), headers=WEB
    )
    costed_split = api.put(
        f"/corporate-events/{split['id']}", json=event_body(split, unit_cost="1"), headers=WEB
    )

    assert orphan.status_code == 422
    assert costed_split.status_code == 422
    assert positions(api)["ITSA4"]["quantity"] == "220"
    assert next(e for e in api.get("/corporate-events").json() if e["kind"] == "split") == split


def test_editing_an_event_that_does_not_exist_is_a_404(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    body = {"event_date": "2026-06-01", "ticker": "ITSA4", "kind": "split", "quantity": "2"}

    missing = api.put(f"/corporate-events/{uuid.uuid4()}", json=body, headers=WEB)
    not_an_id = api.put("/corporate-events/nao-e-id", json=body, headers=WEB)

    assert (missing.status_code, not_an_id.status_code) == (404, 404)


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
    assert api.delete(f"/corporate-events/{event_id}", headers=WEB).status_code == 204
    assert positions(api)["ITSA4"]["quantity"] == "220"


def imported_kinds(api: TestClient) -> list[str]:
    events = api.get("/corporate-events").json()
    return sorted(e["kind"] for e in events if not e["manual"])


def exclude_event(api: TestClient, kind: str) -> None:
    event = next(e for e in api.get("/corporate-events").json() if e["kind"] == kind)
    assert api.delete(f"/corporate-events/{event['id']}", headers=WEB).status_code == 204


def test_an_imported_event_can_be_excluded_and_the_same_file_does_not_bring_it_back(
    api: TestClient,
) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)

    exclude_event(api, "bonus")

    assert imported_kinds(api) == ["split"]
    assert positions(api)["ITSA4"]["quantity"] == "200"  # sem os 20 da bonificação
    again = send(api, STATEMENT)
    assert (again["already_imported"], again["excluded"]) == (True, 1)
    assert imported_kinds(api) == ["split"]
    assert positions(api)["ITSA4"]["quantity"] == "200"


def test_an_excluded_event_stays_out_of_a_new_import_until_it_is_asked_back(
    api: TestClient,
) -> None:
    login_as(api, "ana@example.com")
    first = send(api, STATEMENT)
    exclude_event(api, "bonus")
    assert api.delete(f"/imports/{first['import_id']}", headers=WEB).status_code == 204

    second = send(api, STATEMENT)

    assert (second["excluded"], second["duplicates"]) == (1, 0)
    assert imported_kinds(api) == ["split"]
    assert positions(api)["ITSA4"]["quantity"] == "200"
    assert api.delete(f"/imports/{second['import_id']}", headers=WEB).status_code == 204
    restored = send(api, STATEMENT, restore=True)
    assert restored["excluded"] == 0
    assert imported_kinds(api) == ["bonus", "split"]
    assert positions(api)["ITSA4"]["quantity"] == "220"


def test_restoring_brings_an_excluded_event_back_into_the_file_already_imported(
    api: TestClient,
) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    [holding] = api.get("/holdings").json()
    assert api.delete(f"/holdings/{holding['id']}", headers=WEB).status_code == 204
    exclude_event(api, "bonus")

    restored = send(api, STATEMENT, restore=True)

    # A bonificação e a renda fixa: tudo o que a pessoa tinha excluído deste arquivo.
    assert (restored["already_imported"], restored["inserted"], restored["excluded"]) == (
        False,
        2,
        0,
    )
    assert restored["duplicates"] == 0
    assert imported_kinds(api) == ["bonus", "split"]
    assert positions(api)["ITSA4"]["quantity"] == "220"
    assert len(api.get("/holdings").json()) == 1
    # Só o excluído voltou: nada duplicou e o que já estava no arquivo segue como estava
    # (a venda de PETR4 do extrato é recusada, então só a compra de ITSA4 está no ledger).
    assert send(api, STATEMENT)["already_imported"] is True
    assert len(api.get("/trades").json()) == 1


def test_an_excluded_event_is_remembered_per_person(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    exclude_event(api, "bonus")
    login_as(api, "bia@example.com")

    result = send(api, STATEMENT)

    assert result["excluded"] == 0
    assert imported_kinds(api) == ["bonus", "split"]  # a exclusão da Ana não vale para a Bia


def test_the_excluded_event_goes_into_the_account_export_as_a_key_only(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    exclude_event(api, "bonus")

    [excluded] = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "import_exclusions"
    ]

    assert excluded["kind"] == "event"
    assert "ITSA4" not in str(excluded)  # só a chave, sem ativo nem valor


def test_event_exclusions_have_a_ceiling(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    monkeypatch.setattr("carteira.application.corporate_events.MAX_IMPORT_EXCLUSIONS_PER_USER", 0)
    event = next(e for e in api.get("/corporate-events").json() if e["kind"] == "bonus")

    response = api.delete(f"/corporate-events/{event['id']}", headers=WEB)

    assert response.status_code == 422
    assert imported_kinds(api) == ["bonus", "split"]  # nada saiu pela metade
    assert positions(api)["ITSA4"]["quantity"] == "220"


def test_excluding_an_event_a_later_sale_needs_is_refused_and_remembers_nothing(
    api: TestClient,
) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    sale = {
        "trade_date": "2026-06-01",
        "ticker": "ITSA4",
        "side": "sell",
        "quantity": "220",
        "unit_price": "12",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.post("/trades", json=sale, headers=WEB).status_code == 201
    event = next(e for e in api.get("/corporate-events").json() if e["kind"] == "bonus")

    response = api.delete(f"/corporate-events/{event['id']}", headers=WEB)

    assert response.status_code == 409
    assert imported_kinds(api) == ["bonus", "split"]
    assert send(api, STATEMENT)["excluded"] == 0  # a exclusão que falhou não ficou lembrada


CDB = "CDB - CDB0000EX - BANCO EXEMPLO S/A"


def deposit(day: str, amount: int, product: str = CDB) -> list[object]:
    return ["Credito", day, "APLICAÇÃO", product, BROKER, 1, amount, amount, "CDB"]


def entries_of(api: TestClient) -> list[tuple[str, str]]:
    return sorted(
        (entry["entry_date"], entry["amount"])
        for holding in api.get("/holdings").json()
        for entry in api.get(f"/holdings/{holding['id']}").json()["entries"]
    )


def delete_entry(api: TestClient, day: str) -> None:
    [holding] = api.get("/holdings").json()
    entries = api.get(f"/holdings/{holding['id']}").json()["entries"]
    entry = next(e for e in entries if e["entry_date"] == day)
    path = f"/holdings/{holding['id']}/entries/{entry['id']}"
    assert api.delete(path, headers=WEB).status_code == 204


def test_an_excluded_fixed_income_entry_does_not_come_back(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    january, february = deposit("02/01/2026", 500), deposit("02/02/2026", 700)
    send(api, movimentacao(january, february))
    delete_entry(api, "2026-01-02")

    # Extrato sobreposto: traz a linha excluída e uma nova.
    result = send(api, movimentacao(january, february, deposit("02/03/2026", 900)), "mar.xlsx")

    assert (result["inserted"], result["excluded"], result["duplicates"]) == (1, 1, 1)
    assert entries_of(api) == [("2026-02-02", "700.00"), ("2026-03-02", "900.00")]


def test_a_deleted_imported_holding_stays_deleted_until_asked_back(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    statement = movimentacao(deposit("02/01/2026", 500), deposit("02/02/2026", 700))
    send(api, statement)
    [holding] = api.get("/holdings").json()
    assert api.delete(f"/holdings/{holding['id']}", headers=WEB).status_code == 204

    again = send(api, statement)
    assert (again["already_imported"], again["excluded"]) == (True, 2)
    other = send(api, movimentacao(deposit("02/01/2026", 500), deposit("05/05/2026", 50, "LCI X")))
    assert (other["inserted"], other["excluded"]) == (1, 1)
    assert [h["name"] for h in api.get("/holdings").json()] == ["LCI X"]

    restored = send(api, statement, restore=True)

    assert (restored["inserted"], restored["excluded"], restored["duplicates"]) == (2, 0, 0)
    assert entries_of(api) == [
        ("2026-01-02", "500.00"),
        ("2026-02-02", "700.00"),
        ("2026-05-05", "50.00"),
    ]


def test_one_of_two_equal_deposits_can_be_excluded(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    twin = deposit("02/01/2026", 500)
    send(api, movimentacao(twin, twin))
    delete_entry(api, "2026-01-02")

    result = send(api, movimentacao(twin, twin, deposit("02/02/2026", 700)), "fev.xlsx")

    assert (result["inserted"], result["excluded"]) == (1, 1)
    assert entries_of(api) == [("2026-01-02", "500.00"), ("2026-02-02", "700.00")]


def test_excluded_fixed_income_is_remembered_per_person(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    statement = movimentacao(deposit("02/01/2026", 500), deposit("05/05/2026", 50, "LCI X"))
    send(api, statement)
    [cdb, lci] = sorted(api.get("/holdings").json(), key=lambda h: h["name"])
    assert api.delete(f"/holdings/{cdb['id']}", headers=WEB).status_code == 204
    login_as(api, "bia@example.com")

    assert api.delete(f"/holdings/{lci['id']}", headers=WEB).status_code == 404
    result = send(api, statement)

    assert (result["inserted"], result["excluded"]) == (2, 0)


def test_a_typed_entry_equal_to_the_line_does_not_come_back_either(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    january, february = deposit("02/01/2026", 500), deposit("02/02/2026", 700)
    send(api, movimentacao(january))
    [holding] = api.get("/holdings").json()
    typed = {"entry_date": "2026-02-02", "kind": "deposit", "amount": "700"}
    api.post(f"/holdings/{holding['id']}/entries", json=typed, headers=WEB)
    send(api, movimentacao(january, february), "fev.xlsx")  # já estava lá, digitado
    delete_entry(api, "2026-02-02")

    result = send(api, movimentacao(january, february, deposit("02/03/2026", 900)), "mar.xlsx")

    assert (result["inserted"], result["excluded"]) == (1, 1)


def test_excluded_fixed_income_does_not_block_another_portfolio(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    statement = movimentacao(deposit("02/01/2026", 500))
    send(api, statement)
    [holding] = api.get("/holdings").json()
    api.delete(f"/holdings/{holding['id']}", headers=WEB)
    other = api.post("/portfolios", json={"name": "Outra"}, headers=WEB).json()["id"]

    response = api.post(
        "/imports",
        files={"file": ("mov.xlsx", statement, "application/octet-stream")},
        headers={**WEB, "x-carteira-portfolio": str(other)},
    )

    assert (response.json()["inserted"], response.json()["excluded"]) == (1, 0)


def test_a_typed_holding_leaves_nothing_remembered_and_the_ceiling_holds(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    login_as(api, "ana@example.com")
    send(api, movimentacao(deposit("02/01/2026", 500)))
    monkeypatch.setattr("carteira.application.holdings.MAX_IMPORT_EXCLUSIONS_PER_USER", 0)
    [imported] = api.get("/holdings").json()
    typed = api.post(
        "/holdings",
        json={
            "name": "LCI digitada",
            "asset_class": "renda_fixa",
            "currency": "BRL",
            "first_entry": {"entry_date": "2026-01-05", "kind": "deposit", "amount": "10"},
        },
        headers=WEB,
    ).json()

    assert api.delete(f"/holdings/{typed['id']}", headers=WEB).status_code == 204
    assert api.delete(f"/holdings/{imported['id']}", headers=WEB).status_code == 422
    assert entries_of(api) == [("2026-01-02", "500.00")]  # nada saiu pela metade


def test_users_never_see_or_touch_each_others_events(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    before = api.get("/corporate-events").json()
    event_id = before[0]["id"]
    login_as(api, "bia@example.com")

    assert api.get("/corporate-events").json() == []
    cost = {"unit_cost": "1"}
    assert api.put(f"/corporate-events/{event_id}/cost", json=cost, headers=WEB).status_code == 404
    edit = event_body(before[0], quantity="1")
    assert api.put(f"/corporate-events/{event_id}", json=edit, headers=WEB).status_code == 404
    assert api.delete(f"/corporate-events/{event_id}", headers=WEB).status_code == 404
    assert api.delete("/corporate-events/123", headers=WEB).status_code == 404
    # O 404 da Bia não deixa chave lembrada para a Ana.
    api.cookies.clear()
    login = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200
    assert send(api, STATEMENT)["excluded"] == 0
    assert imported_kinds(api) == ["bonus", "split"]
    assert api.get("/corporate-events").json() == before  # a edição da Bia não mudou nada


def test_event_routes_require_login_and_the_web_header(api: TestClient) -> None:
    split = {"event_date": "2026-06-01", "ticker": "ITSA4", "kind": "split", "quantity": "1"}
    missing = f"/corporate-events/{uuid.uuid4()}"
    assert api.get("/corporate-events").status_code == 401
    assert api.put(missing, json=split, headers=WEB).status_code == 401
    login_as(api, "ana@example.com")

    assert api.post("/corporate-events", json=split).status_code == 403
    assert api.put(missing, json=split).status_code == 403


def test_negociacao_after_the_statement_moves_the_trade_to_the_trading_day(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)  # compra de ITSA4 liquidada em 12/01

    result = send(
        api,
        negociacao(
            ["08/01/2026", "Compra", "Mercado à Vista", "-", BROKER, "ITSA4", 100, 10, 1000],
            ["09/01/2026", "Venda", "Mercado à Vista", "-", BROKER, "ITSA4", 50, 11, 550],
        ),
        "neg.xlsx",
    )

    # A compra já existia (data corrigida para o pregão); a venda do dia 09 só fecha
    # porque a compra passou para o dia 08.
    assert (result["inserted"], result["duplicates"]) == (1, 1)
    trades = {(t["side"], t["trade_date"]) for t in api.get("/trades").json()}
    assert ("buy", "2026-01-08") in trades
    assert ("buy", "2026-01-12") not in trades


def test_one_settlement_for_two_trades_of_the_day_is_not_duplicated(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(
        api,
        negociacao(
            ["08/01/2026", "Compra", "Mercado à Vista", "-", BROKER, "ITSA4", 60, 10, 600],
            ["08/01/2026", "Compra", "Mercado à Vista", "-", BROKER, "ITSA4", 40, 10.10, 404],
        ),
        "neg.xlsx",
    )

    result = send(
        api,
        movimentacao(
            ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 10.04, 1004, "ITSA4"]
        ),
    )

    assert {c["kind"]: c["inserted"] for c in result["breakdown"]}["trades"] == 0  # type: ignore[union-attr]
    assert positions(api)["ITSA4"]["quantity"] == "100"


def test_near_miss_from_another_source_is_flagged(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(
        api,
        negociacao(
            ["08/01/2026", "Compra", "Mercado à Vista", "-", BROKER, "ITSA4", 100, 10, 1000]
        ),
        "neg.xlsx",
    )

    result = send(
        api,
        movimentacao(
            ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 90, 10, 900, "ITSA4"]
        ),
    )

    assert any("parece já existir" in note for note in result["notes"])  # type: ignore[union-attr]


def test_sale_with_pending_cost_is_flagged(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, STATEMENT)
    send(
        api,
        movimentacao(["Debito", "20/06/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 10, 12, 120, "ITSA4"]),
    )

    [sale] = api.get("/portfolio").json()["realized"]

    assert sale["cost_pending"] is True


def test_holdings_limit_is_checked_before_the_heavy_work(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.application import imports  # noqa: PLC0415

    def boom(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("não devia chegar aqui")

    monkeypatch.setattr(imports, "MAX_HOLDINGS_PER_USER", 0)
    monkeypatch.setattr(imports, "_store_positions", boom)
    login_as(api, "ana@example.com")

    response = api.post(
        "/imports",
        files={"file": ("extrato.xlsx", STATEMENT, "application/octet-stream")},
        headers=WEB,
    )

    assert response.status_code == 422


def test_statement_sales_keep_the_tax_month_an_estimate_until_the_trading_day(
    api: TestClient,
) -> None:
    """O extrato traz a liquidação; o Excel de Negociação traz o pregão e tira a marca."""
    login_as(api, "ana@example.com")
    send(
        api,
        movimentacao(
            ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 10, 1000, "ITSA4"],
            ["Debito", "03/02/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 12, 1200, "ITSA4"],
        ),
    )

    months = api.get("/tax/monthly", headers=WEB).json()["months"]
    assert [(m["month"], m["estimated"]) for m in months] == [("2026-02", True)]
    assert months[0]["sales"][0]["settlement_date"] is True

    send(
        api,
        negociacao(
            ["08/01/2026", "Compra", "Mercado à Vista", "-", BROKER, "ITSA4", 100, 10, 1000],
            ["30/01/2026", "Venda", "Mercado à Vista", "-", BROKER, "ITSA4", 100, 12, 1200],
        ),
        "neg.xlsx",
    )

    months = api.get("/tax/monthly", headers=WEB).json()["months"]
    assert [(m["month"], m["estimated"]) for m in months] == [("2026-01", False)]
    assert months[0]["sales"][0]["settlement_date"] is False


def test_a_pair_with_the_same_date_still_confirms_the_trading_day(api: TestClient) -> None:
    """Sem mudar data nem custo, o par tira a marca de liquidação (mês deixa de ser estimativa)."""
    login_as(api, "ana@example.com")
    send(
        api,
        movimentacao(
            ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 10, 1000, "ITSA4"],
            ["Debito", "03/02/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 12, 1200, "ITSA4"],
        ),
    )

    send(
        api,
        negociacao(
            ["12/01/2026", "Compra", "Mercado à Vista", "-", BROKER, "ITSA4", 100, 10, 1000],
            ["03/02/2026", "Venda", "Mercado à Vista", "-", BROKER, "ITSA4", 100, 12, 1200],
        ),
        "neg.xlsx",
    )

    months = api.get("/tax/monthly", headers=WEB).json()["months"]
    assert [(m["month"], m["estimated"]) for m in months] == [("2026-02", False)]


def test_a_bonus_entered_by_hand_takes_the_fraction_of_the_statement(api: TestClient) -> None:
    """ADR 0031: a pessoa lançou 3 ações na data-ex; o extrato traz 3,65 no crédito e o leilão
    da fração. O evento é um só, com o custo dela, e reimportar não muda nada."""
    login_as(api, "ana@example.com")
    first = movimentacao(["Credito", "05/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 73, 10, 730])
    send(api, first, "compra.xlsx")
    bonus = {
        "event_date": "2026-02-03",
        "ticker": "ITSA4",
        "kind": "bonus",
        "quantity": "3",
        "unit_cost": "13.56",
    }
    assert api.post("/corporate-events", json=bonus, headers=WEB).status_code == 201
    rows = (
        [
            "Credito",
            "06/02/2026",
            "Bonificação em Ativos",
            "ITSA4 - ITAUSA",
            BROKER,
            3.65,
            "-",
            "-",
        ],
        ["Credito", "06/03/2026", "Leilão de Fração", "ITSA4 - ITAUSA", BROKER, 0.65, 10, 6.5],
    )
    sent = send(api, movimentacao(*rows), "extrato.xlsx")
    assert "já estava lançado à mão" in str(sent["notes"])
    send(api, movimentacao(rows[0]), "de-novo.xlsx")

    [event] = api.get("/corporate-events").json()
    assert (event["event_date"], event["quantity"], event["unit_cost"]) == (
        "2026-02-03",
        "3.65",
        "13.56",
    )
    [position] = api.get("/portfolio").json()["positions"]
    assert position["quantity"] == "76"


def test_an_event_with_another_quantity_enters_with_a_warning(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    first = movimentacao(["Credito", "05/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 73, 10, 730])
    send(api, first, "compra.xlsx")
    bonus = {"event_date": "2026-02-03", "ticker": "ITSA4", "kind": "bonus", "quantity": "3"}
    assert api.post("/corporate-events", json=bonus, headers=WEB).status_code == 201
    row = ["Credito", "06/02/2026", "Bonificação em Ativos", "ITSA4 - ITAUSA", BROKER, 1, "-", "-"]
    sent = send(api, movimentacao(row), "extrato.xlsx")
    assert "já existir com outra quantidade" in str(sent["notes"])
    assert len(api.get("/corporate-events").json()) == 2


BONUS = "Bonificação em Ativos"
ITSA4 = "ITSA4 - ITAUSA"


def bonus_line(day: str, quantity: float, broker: str = BROKER) -> list[object]:
    return ["Credito", day, BONUS, ITSA4, broker, quantity, "-", "-"]


def ana_with_a_bonus_by_hand(api: TestClient, quantity: str = "3") -> str:
    """73 ações e o evento lançado na data-ex, com o custo. Devolve o id do evento."""
    login_as(api, "ana@example.com")
    first = movimentacao(["Credito", "05/01/2026", LIQ, ITSA4, BROKER, 73, 10, 730])
    send(api, first, "compra.xlsx")
    bonus = {
        "event_date": "2026-02-03",
        "ticker": "ITSA4",
        "kind": "bonus",
        "quantity": quantity,
        "unit_cost": "13.56",
    }
    created = api.post("/corporate-events", json=bonus, headers=WEB)
    assert created.status_code == 201
    return str(created.json()["id"])


def events_of(api: TestClient) -> list[tuple[str, str, str | None, bool]]:
    found = [
        (e["event_date"], e["quantity"], e["unit_cost"], e["manual"])
        for e in api.get("/corporate-events").json()
    ]
    return sorted(found, key=lambda e: (e[0], e[1], e[2] or ""))


def test_one_line_per_broker_is_the_event_entered_as_a_total(api: TestClient) -> None:
    """Na conta da pessoa são 3; o extrato traz 2,5 numa corretora e 1,15 na outra."""
    ana_with_a_bonus_by_hand(api)
    rows = (bonus_line("06/02/2026", 2.5), bonus_line("06/02/2026", 1.15, "OUTRA CORRETORA"))
    sent = send(api, movimentacao(*rows), "extrato.xlsx")
    assert "2 eventos do extrato já estavam lançados à mão" in str(sent["notes"])
    entered = [("2026-02-03", "1.15", "13.56", False), ("2026-02-03", "2.5", "13.56", False)]
    assert events_of(api) == entered

    send(api, movimentacao(*rows), "de-novo.xlsx")
    assert events_of(api) == entered


def test_the_event_of_another_broker_in_a_later_file_still_enters(api: TestClient) -> None:
    """O evento já confirmado não casa outra vez: a segunda corretora é outra linha."""
    ana_with_a_bonus_by_hand(api)
    send(api, movimentacao(bonus_line("06/02/2026", 3.65)), "a.xlsx")
    send(api, movimentacao(bonus_line("09/02/2026", 3.1, "OUTRA CORRETORA")), "b.xlsx")
    assert events_of(api) == [
        ("2026-02-03", "3.65", "13.56", False),
        ("2026-02-09", "3.1", None, False),
    ]


def test_a_line_equal_to_the_event_entered_does_not_hide_the_other_broker(
    api: TestClient,
) -> None:
    ana_with_a_bonus_by_hand(api)
    same_day = bonus_line("03/02/2026", 3)
    send(api, movimentacao(same_day, [*same_day[:4], "OUTRA CORRETORA", *same_day[5:]]), "a.xlsx")
    assert events_of(api) == [
        ("2026-02-03", "3", None, False),
        ("2026-02-03", "3", "13.56", False),
    ]


def test_deleting_or_fixing_the_confirmed_event_survives_the_next_file(api: TestClient) -> None:
    event_id = ana_with_a_bonus_by_hand(api)
    line = bonus_line("06/02/2026", 3.65)
    send(api, movimentacao(line), "a.xlsx")

    fixed = {
        "event_date": "2026-02-04",
        "ticker": "ITSA4",
        "kind": "bonus",
        "quantity": "4",
        "unit_cost": "13.56",
    }
    assert api.put(f"/corporate-events/{event_id}", json=fixed, headers=WEB).status_code == 200
    send(api, movimentacao(line), "b.xlsx")
    assert events_of(api) == [("2026-02-04", "4", "13.56", False)]

    assert api.delete(f"/corporate-events/{event_id}", headers=WEB).status_code == 204
    send(api, movimentacao(line), "c.xlsx")
    assert events_of(api) == []


def test_undoing_the_import_gives_back_what_the_person_entered(api: TestClient) -> None:
    ana_with_a_bonus_by_hand(api)
    rows = (bonus_line("06/02/2026", 2.5), bonus_line("06/02/2026", 1.15, "OUTRA CORRETORA"))
    sent = send(api, movimentacao(*rows), "a.xlsx")
    assert api.delete(f"/imports/{sent['import_id']}", headers=WEB).status_code == 204
    assert events_of(api) == [("2026-02-03", "3", "13.56", True)]
    [position] = api.get("/portfolio").json()["positions"]
    assert position["quantity"] == "76"

    # E o mesmo arquivo volta a completar, com a fração.
    send(api, movimentacao(*rows), "a.xlsx")
    assert [quantity for _, quantity, _, _ in events_of(api)] == ["1.15", "2.5"]


def test_the_event_of_someone_else_is_not_confirmed(api: TestClient) -> None:
    ana_with_a_bonus_by_hand(api)
    login_as(api, "bia@example.com")
    first = movimentacao(["Credito", "05/01/2026", LIQ, ITSA4, BROKER, 73, 10, 730])
    send(api, first, "compra.xlsx")
    send(api, movimentacao(bonus_line("06/02/2026", 3.65)), "a.xlsx")
    assert events_of(api) == [("2026-02-06", "3.65", None, False)]
    api.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB)
    assert events_of(api) == [("2026-02-03", "3", "13.56", True)]
