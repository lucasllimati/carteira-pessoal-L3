"""Editar e excluir negociações e proventos que vieram de arquivo.

A linha editada continua sendo do arquivo (mesmo id, importação e chave): reimportar a
reconhece e não traz a versão errada de volta. A excluída deixa a chave lembrada.
"""

import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
HEADER = "data;ticker;operacao;quantidade;preco;custos"
FIRST = "\n".join(
    [HEADER, "10/01/2026;ITSA4;compra;100;10,00;0", "11/01/2026;ITSA4;compra;50;11,00;0"]
).encode()
# O mesmo extrato baixado de novo, com um dia a mais (outro arquivo, mesmas linhas).
AGAIN = "\n".join(
    [
        HEADER,
        "10/01/2026;ITSA4;compra;100;10,00;0",
        "11/01/2026;ITSA4;compra;50;11,00;0",
        "12/01/2026;ITSA4;compra;5;12,00;0",
    ]
).encode()
EDIT = {
    "trade_date": "2026-01-10",
    "ticker": "ITSA4",
    "side": "buy",
    "quantity": "120",
    "unit_price": "10.00",
    "fees": "1.50",
    "currency": "BRL",
}


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(api: TestClient, content: bytes, name: str = "a.csv") -> dict[str, object]:
    response = api.post(
        "/imports", files={"file": (name, content, "application/octet-stream")}, headers=WEB
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def quantity(api: TestClient, ticker: str = "ITSA4") -> str | None:
    positions = api.get("/portfolio", headers=WEB).json()["positions"]
    return next((p["quantity"] for p in positions if p["ticker"] == ticker), None)


def first_trade(api: TestClient) -> dict[str, object]:
    trades = api.get("/trades", headers=WEB).json()
    return next(t for t in trades if t["trade_date"] == "2026-01-10")


def test_an_imported_trade_is_edited_in_place(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST, "negociacoes.csv")
    trade = first_trade(api)

    response = api.put(f"/trades/{trade['id']}", json=EDIT, headers=WEB)

    assert response.status_code == 200, response.text
    assert response.json() == {"id": trade["id"]}
    edited = first_trade(api)
    assert (edited["quantity"], edited["fees"], edited["source"]) == ("120", "1.50", "import")
    assert edited["import_file_name"] == "negociacoes.csv"
    assert edited["edited_at"] is not None
    assert quantity(api) == "170"


def test_importing_again_keeps_the_edited_version(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    api.put(f"/trades/{first_trade(api)['id']}", json=EDIT, headers=WEB)

    result = send(api, AGAIN, "de-novo.csv")

    assert result["inserted"] == 1  # só o dia novo
    assert quantity(api) == "175"


def test_a_deleted_imported_trade_does_not_come_back(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)

    assert api.delete(f"/trades/{first_trade(api)['id']}", headers=WEB).status_code == 204
    assert quantity(api) == "50"
    result = send(api, AGAIN, "de-novo.csv")

    assert result["inserted"] == 1
    assert quantity(api) == "55"
    assert result["excluded"] == 1


def test_undoing_the_import_removes_the_edited_rows(api: TestClient) -> None:
    sign_up(api)
    import_id = send(api, FIRST)["import_id"]
    api.put(f"/trades/{first_trade(api)['id']}", json=EDIT, headers=WEB)

    assert api.delete(f"/imports/{import_id}", headers=WEB).status_code == 204

    assert api.get("/trades", headers=WEB).json() == []


def test_an_edit_that_breaks_a_later_sale_changes_nothing(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    sale = {**EDIT, "trade_date": "2026-02-01", "side": "sell", "quantity": "150"}
    assert api.post("/trades", json=sale, headers=WEB).status_code == 201
    trade = first_trade(api)

    response = api.put(f"/trades/{trade['id']}", json={**EDIT, "quantity": "10"}, headers=WEB)

    assert response.status_code == 422
    assert first_trade(api)["quantity"] == "100"
    assert first_trade(api)["edited_at"] is None


def test_deleting_an_imported_buy_that_a_sale_needs_is_refused(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    sale = {**EDIT, "trade_date": "2026-02-01", "side": "sell", "quantity": "150"}
    api.post("/trades", json=sale, headers=WEB)

    response = api.delete(f"/trades/{first_trade(api)['id']}", headers=WEB)

    assert response.status_code == 409
    assert quantity(api) is None  # vendeu tudo; nada mudou
    assert len(api.get("/trades", headers=WEB).json()) == 3


def test_another_person_cannot_edit_or_delete_imported_rows(api: TestClient) -> None:
    """Isolamento: B recebe 404 para a linha importada de A, e a linha fica como estava."""
    sign_up(api, "ana@example.com")
    send(api, FIRST)
    trade_id = first_trade(api)["id"]
    sign_up(api, "bia@example.com")

    assert api.put(f"/trades/{trade_id}", json=EDIT, headers=WEB).status_code == 404
    assert api.delete(f"/trades/{trade_id}", headers=WEB).status_code == 404

    api.cookies.clear()
    login = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200
    assert quantity(api) == "150"


def test_a_row_of_another_portfolio_is_not_found(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    trade_id = first_trade(api)["id"]
    other = api.post("/portfolios", json={"name": "Outra"}, headers=WEB).json()["id"]
    on_other = {**WEB, "x-carteira-portfolio": str(other)}

    assert api.delete(f"/trades/{trade_id}", headers=on_other).status_code == 404
    assert quantity(api) == "150"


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


DIVIDEND = [
    "Credito",
    "15/09/2026",
    "Dividendo",
    "ITSA4 - ITAUSA S.A.",
    "CORRETORA",
    100,
    0.2,
    20.0,
]
INCOME_FILE = movimentacao(DIVIDEND)
INCOME_AGAIN = movimentacao(
    DIVIDEND,
    ["Credito", "14/10/2026", "Rendimento", "MXRF11 - FII", "CORRETORA", 10, 0.1, 1.0],
)
INCOME_EDIT = {
    "pay_date": "2026-09-16",
    "ticker": "ITSA4",
    "kind": "jcp",
    "amount": "18.50",
    "currency": "BRL",
}


def income(api: TestClient) -> list[dict[str, object]]:
    return api.get("/income", headers=WEB).json()["events"]  # type: ignore[no-any-return]


def test_imported_income_is_edited_in_place_and_survives_a_new_import(api: TestClient) -> None:
    sign_up(api)
    send(api, INCOME_FILE, "mov.xlsx")
    [event] = income(api)

    response = api.put(f"/income/{event['id']}", json=INCOME_EDIT, headers=WEB)

    assert response.status_code == 200, response.text
    [edited] = income(api)
    assert (edited["id"], edited["kind"], edited["amount"], edited["source"]) == (
        event["id"],
        "jcp",
        "18.50",
        "import",
    )
    assert edited["edited_at"] is not None
    send(api, INCOME_AGAIN, "mov-de-novo.xlsx")
    assert sorted((e["ticker"], e["amount"]) for e in income(api)) == [
        ("ITSA4", "18.50"),
        ("MXRF11", "1.00"),
    ]


def test_a_deleted_imported_income_does_not_come_back(api: TestClient) -> None:
    sign_up(api)
    send(api, INCOME_FILE, "mov.xlsx")
    [event] = income(api)

    assert api.delete(f"/income/{event['id']}", headers=WEB).status_code == 204
    result = send(api, INCOME_AGAIN, "mov-de-novo.xlsx")

    assert [e["ticker"] for e in income(api)] == ["MXRF11"]
    assert result["excluded"] == 1


def test_manual_income_can_be_edited(api: TestClient) -> None:
    sign_up(api)
    manual = {"pay_date": "2026-09-15", "ticker": "ITSA4", "kind": "dividendo", "amount": "20.00"}
    created = api.post("/income", json=manual, headers=WEB).json()

    response = api.put(f"/income/{created['id']}", json={**manual, "amount": "21.00"}, headers=WEB)

    assert response.status_code == 200
    [event] = income(api)
    assert (event["id"], event["amount"], event["source"]) == (created["id"], "21.00", "manual")


def test_an_edited_manual_income_is_still_recognized_by_a_later_import(api: TestClient) -> None:
    """O manual corrigido para o valor do extrato não duplica quando o extrato chega."""
    sign_up(api)
    typo = {"pay_date": "2026-09-15", "ticker": "ITSA4", "kind": "dividendo", "amount": "2.00"}
    created = api.post("/income", json=typo, headers=WEB).json()
    api.put(f"/income/{created['id']}", json={**typo, "amount": "20.00"}, headers=WEB)

    send(api, INCOME_FILE, "mov.xlsx")

    assert len(income(api)) == 1


def test_another_person_cannot_edit_or_delete_imported_income(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    send(api, INCOME_FILE, "mov.xlsx")
    [event] = income(api)
    sign_up(api, "bia@example.com")

    assert api.put(f"/income/{event['id']}", json=INCOME_EDIT, headers=WEB).status_code == 404
    assert api.delete(f"/income/{event['id']}", headers=WEB).status_code == 404


def test_the_export_carries_edits_and_exclusions(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    trades = api.get("/trades", headers=WEB).json()
    api.put(f"/trades/{first_trade(api)['id']}", json=EDIT, headers=WEB)
    other = next(t for t in trades if t["trade_date"] == "2026-01-11")
    api.delete(f"/trades/{other['id']}", headers=WEB)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 57
    [trade] = body["trades"]
    assert trade["edited_at"] is not None
    [excluded] = body["import_exclusions"]
    assert set(excluded) == {"portfolio_id", "kind", "key", "created_at"}
    assert excluded["kind"] == "trade"


SETTLEMENT = movimentacao(
    ["Credito", "20/10/2026", "Transferência - Liquidação", "ITSA4 - ITAUSA", "C", 100, 10, 1000]
)


def settled_trade(api: TestClient) -> dict[str, object]:
    [trade] = api.get("/trades", headers=WEB).json()
    return trade  # type: ignore[no-any-return]


def test_a_new_date_on_a_settlement_row_becomes_the_trade_date(api: TestClient) -> None:
    sign_up(api)
    send(api, SETTLEMENT, "mov.xlsx")
    trade = settled_trade(api)
    assert trade["is_settlement_date"] is True
    body = {**EDIT, "trade_date": "2026-10-20", "quantity": "100", "fees": "1.00"}

    api.put(f"/trades/{trade['id']}", json=body, headers=WEB)
    assert settled_trade(api)["is_settlement_date"] is True  # mesma data: continua estimativa
    api.put(f"/trades/{trade['id']}", json={**body, "trade_date": "2026-10-16"}, headers=WEB)

    assert settled_trade(api)["is_settlement_date"] is False


def test_another_source_does_not_overwrite_a_corrected_row(api: TestClient) -> None:
    """A Negociação chega depois do extrato: não duplica e não desfaz a correção."""
    sign_up(api)
    send(api, SETTLEMENT, "mov.xlsx")
    trade = settled_trade(api)
    body = {**EDIT, "trade_date": "2026-10-20", "quantity": "100", "fees": "1.00"}
    api.put(f"/trades/{trade['id']}", json=body, headers=WEB)

    send(api, "\n".join([HEADER, "16/10/2026;ITSA4;compra;100;10,00;4,90"]).encode(), "neg.csv")

    after = settled_trade(api)
    assert (after["trade_date"], after["fees"]) == ("2026-10-20", "1.00")


def test_undoing_the_import_keeps_the_exclusions(api: TestClient) -> None:
    sign_up(api)
    import_id = send(api, FIRST)["import_id"]
    api.delete(f"/trades/{first_trade(api)['id']}", headers=WEB)
    assert api.delete(f"/imports/{import_id}", headers=WEB).status_code == 204

    result = send(api, FIRST)

    assert result["inserted"] == 1
    assert quantity(api) == "50"
    # Sem o aviso, a linha excluída pareceria só mais uma "duplicada" (DE-6).
    assert result["excluded"] == 1


def test_a_clean_import_has_no_exclusion_note(api: TestClient) -> None:
    sign_up(api)

    result = send(api, FIRST)

    assert not any("excluiu" in note for note in result["notes"])


def test_a_refused_deletion_remembers_nothing(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    sale = {**EDIT, "trade_date": "2026-02-01", "side": "sell", "quantity": "150"}
    api.post("/trades", json=sale, headers=WEB)

    assert api.delete(f"/trades/{first_trade(api)['id']}", headers=WEB).status_code == 409

    assert (
        api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
            "import_exclusions"
        ]
        == []
    )


def test_one_of_two_identical_rows_can_be_deleted(api: TestClient) -> None:
    sign_up(api)
    twice = "\n".join(
        [HEADER, "10/01/2026;ITSA4;compra;10;10,00;0"] * 1 + ["10/01/2026;ITSA4;compra;10;10,00;0"]
    )
    send(api, twice.encode())
    [one, _] = api.get("/trades", headers=WEB).json()

    api.delete(f"/trades/{one['id']}", headers=WEB)
    result = send(api, (twice + "\n12/01/2026;ITSA4;compra;5;12,00;0").encode(), "de-novo.csv")

    assert result["inserted"] == 1
    assert quantity(api) == "15"


def test_an_exclusion_does_not_block_another_portfolio(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    api.delete(f"/trades/{first_trade(api)['id']}", headers=WEB)
    other = api.post("/portfolios", json={"name": "Outra"}, headers=WEB).json()["id"]
    on_other = {**WEB, "x-carteira-portfolio": str(other)}

    response = api.post("/imports", files={"file": ("a.csv", FIRST, "text/csv")}, headers=on_other)

    assert response.json()["inserted"] == 2


def test_income_of_another_portfolio_is_not_found(api: TestClient) -> None:
    sign_up(api)
    send(api, INCOME_FILE, "mov.xlsx")
    [event] = income(api)
    other = api.post("/portfolios", json={"name": "Outra"}, headers=WEB).json()["id"]
    on_other = {**WEB, "x-carteira-portfolio": str(other)}

    assert api.put(f"/income/{event['id']}", json=INCOME_EDIT, headers=on_other).status_code == 404
    assert api.delete(f"/income/{event['id']}", headers=on_other).status_code == 404
    assert income(api)[0]["amount"] == "20.00"


def test_the_export_carries_income_exclusions(api: TestClient) -> None:
    sign_up(api)
    send(api, INCOME_FILE, "mov.xlsx")
    api.delete(f"/income/{income(api)[0]['id']}", headers=WEB)

    [excluded] = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "import_exclusions"
    ]

    assert excluded["kind"] == "income"


def test_exclusions_have_a_ceiling(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sign_up(api)
    send(api, FIRST)
    monkeypatch.setattr("carteira.application.trades.MAX_IMPORT_EXCLUSIONS_PER_USER", 0)

    response = api.delete(f"/trades/{first_trade(api)['id']}", headers=WEB)

    assert response.status_code == 422
    assert quantity(api) == "150"
