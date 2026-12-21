"""Direitos e recibos do extrato da B3 (ADR 0030): gravados à parte e mostrados em
`GET /portfolio/rights`, sem entrar na carteira."""

import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
BROKER = "CORRETORA EXEMPLO"
HEADER = [
    "Entrada/Saída",
    "Data",
    "Movimentação",
    "Produto",
    "Instituição",
    "Quantidade",
    "Preço unitário",
    "Valor da Operação",
]
LIQ = "Transferência - Liquidação"
ROWS: list[list[object]] = [
    ["Credito", "10/01/2026", LIQ, "XPML11 - XP MALLS", BROKER, 30, 100, 3000],
    ["Credito", "01/02/2026", "Direito de Subscrição", "XPML12 - XP MALLS", BROKER, 3, "-", "-"],
    ["Credito", "03/02/2026", LIQ, "XPML12 - XP MALLS", BROKER, 2, 1.5, 3],
    [
        "Debito",
        "05/02/2026",
        "Direitos de Subscrição - Exercido",
        "XPML12 - X",
        BROKER,
        5,
        "-",
        "-",
    ],
    ["Credito", "06/02/2026", "Recibo de Subscrição", "XPML13 - XP MALLS", BROKER, 5, "-", "-"],
]


def statement(*extra: list[object]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(HEADER)
    for row in (*ROWS, *extra):
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(api: TestClient, content: bytes) -> dict[str, Any]:
    response = api.post(
        "/imports",
        files={"file": ("movimentacao.xlsx", content, "application/octet-stream")},
        headers=WEB,
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def rights(api: TestClient) -> list[dict[str, Any]]:
    response = api.get("/portfolio/rights", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_the_statement_keeps_rights_and_receipts_apart_from_the_portfolio(api: TestClient) -> None:
    sign_up(api)

    body = send(api, statement())

    assert {"kind": "rights", "read": 4, "inserted": 4} in body["breakdown"]
    right, receipt = rights(api)
    assert (right["ticker"], right["kind"], right["quantity"], right["bought"]) == (
        "XPML12",
        "right",
        "0",
        "3.00",
    )
    assert (right["received"], right["exercised"], right["main_ticker"]) == ("3", "5", "XPML11")
    assert (receipt["ticker"], receipt["kind"], receipt["quantity"]) == ("XPML13", "receipt", "5")
    assert [m["kind"] for m in right["moves"]] == ["received", "bought", "exercised"]
    tickers = [p["ticker"] for p in api.get("/portfolio", headers=WEB).json()["positions"]]
    assert tickers == ["XPML11"]


def test_the_conversion_ends_the_receipt_and_sending_again_adds_nothing(api: TestClient) -> None:
    sign_up(api)
    converted = statement(
        ["Credito", "10/03/2026", "Atualização", "XPML11 - XP MALLS", BROKER, 5, "-", "-"]
    )
    send(api, converted)

    again = send(api, converted)

    assert again["already_imported"] is True
    receipt = rights(api)[1]
    assert (receipt["quantity"], receipt["converted"], receipt["converted_on"]) == (
        "0",
        "5",
        "2026-03-10",
    )


def test_sending_an_imported_statement_again_adds_only_the_missing_rights(
    api: TestClient, engine: Engine
) -> None:
    sign_up(api)
    # Os mesmos bytes nas duas vezes: o openpyxl grava a hora de criação no arquivo, e dois
    # `statement()` em segundos diferentes dariam outro hash (outra importação).
    content = statement()
    first = send(api, content)
    with engine.begin() as connection:  # como antes da 0058: o extrato sem os direitos
        connection.execute(text("DELETE FROM subscription_rights WHERE ticker = 'XPML13'"))

    again = send(api, content)

    assert (again["already_imported"], again["import_id"], again["inserted"]) == (
        False,
        first["import_id"],
        1,
    )
    assert again["breakdown"] == [{"kind": "rights", "read": 4, "inserted": 1}]
    assert [p["ticker"] for p in rights(api)] == ["XPML12", "XPML13"]
    assert [t["ticker"] for t in api.get("/trades", headers=WEB).json()] == ["XPML11"]
    actions = [e["action"] for e in api.get("/account/activity", headers=WEB).json()]
    assert "import.rights_added" in actions


def test_a_negative_rights_price_is_a_line_error(api: TestClient) -> None:
    sign_up(api)

    body = send(
        api,
        statement(["Debito", "07/02/2026", LIQ, "XPML12 - XP MALLS", BROKER, 1, -2, -2]),
    )

    assert [e["message"] for e in body["errors"]] == ["Preço unitário negativo."]


def test_undoing_the_import_takes_the_rights_with_it(api: TestClient) -> None:
    sign_up(api)
    body = send(api, statement())

    assert api.delete(f"/imports/{body['import_id']}", headers=WEB).status_code == 204

    assert rights(api) == []


def test_rights_are_per_person_and_per_portfolio(api: TestClient) -> None:
    sign_up(api, "bia@example.com")
    send(api, statement())
    sign_up(api)
    assert rights(api) == []

    created = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB)
    assert created.status_code == 201, created.text
    second = {**WEB, "x-carteira-portfolio": str(created.json()["id"])}
    send(api, statement())
    assert api.get("/portfolio/rights", headers=second).json() == []


def test_needs_login(api: TestClient) -> None:
    api.cookies.clear()

    assert api.get("/portfolio/rights", headers=WEB).status_code == 401


@pytest.mark.fiscal
def test_selling_rights_enters_the_monthly_tax_at_15_percent(api: TestClient) -> None:
    """direitos-001: direito recebido custa zero; a venda paga 15% nas operações comuns,
    sem a isenção das ações; a venda sem preço fica fora com o motivo."""
    sign_up(api)
    send(
        api,
        statement(
            [
                "Credito",
                "09/02/2026",
                "Direito de Subscrição",
                "ABCB1 - ABC",
                BROKER,
                100,
                "-",
                "-",
            ],
            ["Debito", "12/02/2026", LIQ, "ABCB1 - ABC", BROKER, 100, 0.5, 50],
            ["Credito", "02/03/2026", "Direito de Subscrição", "ABCB2 - ABC", BROKER, 10, "-", "-"],
            ["Debito", "05/03/2026", "Cessão de Direitos", "ABCB2 - ABC", BROKER, 10, "-", "-"],
        ),
    )

    body = api.get("/tax/monthly", headers=WEB).json()

    (february,) = [m for m in body["months"] if m["month"] == "2026-02"]
    assert [(s["ticker"], s["kind"], s["gross"], s["profit"]) for s in february["sales"]] == [
        ("ABCB1", "direito", "50.00", "50.00")
    ]
    assert (february["stock_sales"], february["tax_due"]) == ("0.00", "7.50")
    assert february["estimated"] is True
    assert [(o["ticker"], o["profit"]) for o in body["outside"]] == [("ABCB2", "0.00")]


def test_rights_of_another_person_never_enter_my_tax(api: TestClient) -> None:
    sign_up(api)
    send(
        api,
        statement(
            [
                "Credito",
                "09/02/2026",
                "Direito de Subscrição",
                "ABCB1 - ABC",
                BROKER,
                100,
                "-",
                "-",
            ],
            ["Debito", "12/02/2026", LIQ, "ABCB1 - ABC", BROKER, 100, 0.5, 50],
        ),
    )
    sign_up(api, "bia@example.com")

    body = api.get("/tax/monthly", headers=WEB).json()

    assert body["months"] == []
    assert body["outside"] == []


def test_rights_of_a_second_portfolio_never_enter_the_main_tax(api: TestClient) -> None:
    """O imposto é só da carteira principal: direitos vendidos na Carteira 2 ficam fora."""
    sign_up(api)
    created = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB)
    assert created.status_code == 201, created.text
    second = {**WEB, "x-carteira-portfolio": str(created.json()["id"])}
    response = api.post(
        "/imports",
        files={
            "file": (
                "movimentacao.xlsx",
                statement(
                    [
                        "Credito",
                        "09/02/2026",
                        "Direito de Subscrição",
                        "ABCB1 - ABC",
                        BROKER,
                        100,
                        "-",
                        "-",
                    ],
                    ["Debito", "12/02/2026", LIQ, "ABCB1 - ABC", BROKER, 100, 0.5, 50],
                ),
                "application/octet-stream",
            )
        },
        headers=second,
    )
    assert response.status_code == 201, response.text

    for headers in (WEB, second):
        body = api.get("/tax/monthly", headers=headers).json()
        assert body["months"] == []
        assert body["outside"] == []


RECEIPT_INCOME = [
    "Credito",
    "13/02/2026",
    "Rendimento",
    "XPML13 - XP MALLS",
    BROKER,
    5,
    0.5,
    2.5,
]


def test_income_on_receipts_is_checked_against_the_receipts(api: TestClient) -> None:
    """O rendimento pro rata do recibo (XPML13) bate com os 5 recibos: nenhum aviso de
    "a carteira tinha 0"."""
    sign_up(api)
    send(api, statement(RECEIPT_INCOME))

    issues = api.get("/portfolio/issues", headers=WEB).json()["items"]

    assert [i for i in issues if i["ticker"] == "XPML13"] == []


def test_the_main_asset_shows_the_income_of_its_receipts(api: TestClient) -> None:
    sign_up(api)
    send(api, statement(RECEIPT_INCOME))

    response = api.get("/portfolio/assets/XPML11/history", headers=WEB)

    assert response.status_code == 200, response.text
    income = [row for row in response.json() if row["kind"] == "income"]
    assert [(r["code"], r["amount"], r["quantity"], r["held"]) for r in income] == [
        ("XPML13", "2.50", "5", "5")
    ]


def test_another_persons_receipts_never_show_on_my_asset(api: TestClient) -> None:
    sign_up(api)
    send(api, statement(RECEIPT_INCOME))
    sign_up(api, "bia@example.com")
    send(api, statement())

    response = api.get("/portfolio/assets/XPML11/history", headers=WEB)

    assert response.status_code == 200, response.text
    assert [row for row in response.json() if row["kind"] == "income"] == []


def test_receipts_of_another_portfolio_never_show_on_my_asset(api: TestClient) -> None:
    sign_up(api)
    send(api, statement(RECEIPT_INCOME))
    created = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB)
    assert created.status_code == 201, created.text
    second = {**WEB, "x-carteira-portfolio": str(created.json()["id"])}

    response = api.get("/portfolio/assets/XPML11/history", headers=second)

    rows = response.json() if response.status_code == 200 else []
    assert response.status_code in {200, 404}, response.text
    assert [row for row in rows if row["kind"] == "income"] == []
