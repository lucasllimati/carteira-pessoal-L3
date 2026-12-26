"""Troca de código (de-para), ADR 0013: TRPL4 → ISAE4 junta o histórico, 1 para 1."""

import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
HEADER = "data;ticker;operacao;quantidade;preco;custos"
FIRST = "\n".join(
    [
        HEADER,
        "05/01/2025;TRPL4;compra;100;25,00;0",
        "10/03/2026;ISAE4;compra;50;28,00;0",
    ]
).encode()


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(api: TestClient, content: bytes, name: str = "lancamentos.csv") -> dict[str, object]:
    response = api.post("/imports", files={"file": (name, content, "text/csv")}, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def positions(api: TestClient) -> dict[str, str]:
    body = api.get("/portfolio", headers=WEB).json()
    return {p["ticker"]: p["quantity"] for p in body["positions"]}


def rename(api: TestClient, old: str = "TRPL4", new: str = "ISAE4") -> dict[str, object]:
    response = api.put("/assets/aliases", json={"old": old, "new": new}, headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_the_old_code_joins_the_new_one(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    assert positions(api) == {"TRPL4": "100", "ISAE4": "50"}

    result = rename(api)

    assert result == {"old": "TRPL4", "new": "ISAE4", "rows": 1, "twins": 0}
    assert positions(api) == {"ISAE4": "150"}
    assert api.get("/assets/aliases", headers=WEB).json() == [{"old": "TRPL4", "new": "ISAE4"}]


def test_an_old_statement_imported_again_does_not_duplicate(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)
    again = "\n".join(
        [HEADER, "05/01/2025;TRPL4;compra;100;25,00;0", "02/06/2025;TRPL4;compra;10;26,00;0"]
    ).encode()

    result = send(api, again, "outro.csv")

    assert result["inserted"] == 1  # só a linha nova; a antiga já estava (pela chave original)
    assert positions(api) == {"ISAE4": "160"}


def test_a_manual_trade_with_the_old_code_enters_with_the_new_one(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)
    trade = {
        "trade_date": "2026-04-01",
        "ticker": "trpl4",
        "side": "buy",
        "quantity": "5",
        "unit_price": "30.00",
        "fees": "0",
        "currency": "BRL",
    }

    assert api.post("/trades", json=trade, headers=WEB).status_code == 201

    assert positions(api) == {"ISAE4": "155"}


def test_income_class_and_profile_follow_the_new_code(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    income = {"pay_date": "2025-06-10", "ticker": "TRPL4", "kind": "dividendo", "amount": "12.00"}
    assert api.post("/income", json=income, headers=WEB).status_code == 201
    api.put("/assets/TRPL4/profile", json={"sector": "Utilidade Pública"}, headers=WEB)

    rename(api)

    tickers = {e["ticker"] for e in api.get("/income", headers=WEB).json()["events"]}
    assert tickers == {"ISAE4"}
    profiles = {p["ticker"]: p for p in api.get("/assets/profiles", headers=WEB).json()}
    assert profiles["ISAE4"]["sector"] == "Utilidade Pública"


def test_removing_the_alias_brings_the_old_code_back(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)

    assert api.delete("/assets/aliases/TRPL4", headers=WEB).status_code == 204

    assert positions(api) == {"TRPL4": "100", "ISAE4": "50"}
    assert api.get("/assets/aliases", headers=WEB).json() == []


@pytest.mark.parametrize(
    "body",
    [
        {"old": "TRPL4", "new": "TRPL4"},
        {"old": "TRPL4", "new": "não é código"},
    ],
)
def test_invalid_aliases_are_refused(api: TestClient, body: dict[str, str]) -> None:
    sign_up(api)

    assert api.put("/assets/aliases", json=body, headers=WEB).status_code == 422


def test_a_loop_is_refused(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)

    response = api.put("/assets/aliases", json={"old": "ISAE4", "new": "TRPL4"}, headers=WEB)

    assert response.status_code == 422
    assert "ciclo" in response.json()["detail"]


def test_aliases_belong_to_their_owner(api: TestClient) -> None:
    """Isolamento: a troca de A não muda os lançamentos de B nem aparece para B (404)."""
    sign_up(api, "ana@example.com")
    send(api, FIRST)
    rename(api)
    sign_up(api, "bia@example.com")
    send(api, FIRST)

    assert api.get("/assets/aliases", headers=WEB).json() == []
    assert positions(api) == {"TRPL4": "100", "ISAE4": "50"}
    assert api.delete("/assets/aliases/TRPL4", headers=WEB).status_code == 404


def test_the_export_carries_the_aliases(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 59
    assert body["ticker_aliases"] == [{"old": "TRPL4", "new": "ISAE4"}]
    codes = {(t["ticker"], t["ticker_before"]) for t in body["trades"]}
    assert codes == {("ISAE4", None), ("ISAE4", "TRPL4")}


def lines(*rows: str) -> bytes:
    return "\n".join([HEADER, *rows]).encode()


def manual(ticker: str, quantity: str, side: str = "buy") -> dict[str, str]:
    return {
        "trade_date": "2026-04-01",
        "ticker": ticker,
        "side": side,
        "quantity": quantity,
        "unit_price": "30.00",
        "fees": "0",
        "currency": "BRL",
    }


def test_the_same_statement_with_the_new_code_does_not_duplicate(api: TestClient) -> None:
    """O extrato baixado de novo pode vir com o código de hoje na operação antiga."""
    sign_up(api)
    send(api, FIRST)
    rename(api)

    result = send(api, lines("05/01/2025;ISAE4;compra;100;25,00;0"), "de-novo.csv")

    assert result["inserted"] == 0
    assert positions(api) == {"ISAE4": "150"}


def test_rows_that_entered_after_the_alias_also_go_back_on_undo(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)
    send(api, lines("02/06/2025;TRPL4;compra;10;26,00;0"), "depois.csv")
    assert api.post("/trades", json=manual("TRPL4", "5"), headers=WEB).status_code == 201
    assert positions(api) == {"ISAE4": "165"}

    assert api.delete("/assets/aliases/TRPL4", headers=WEB).status_code == 204

    assert positions(api) == {"TRPL4": "115", "ISAE4": "50"}


def test_editing_a_renamed_trade_keeps_its_original_code(api: TestClient) -> None:
    sign_up(api)
    created = api.post("/trades", json=manual("TRPL4", "5"), headers=WEB).json()
    rename(api)
    [trade] = api.get("/trades", headers=WEB).json()
    assert trade["ticker"] == "ISAE4"

    edited = api.put(f"/trades/{trade['id']}", json=manual("ISAE4", "7"), headers=WEB)
    assert edited.status_code == 200, edited.text
    assert api.delete("/assets/aliases/TRPL4", headers=WEB).status_code == 204

    assert created["id"] == edited.json()["id"]
    assert positions(api) == {"TRPL4": "7"}


def test_chains_can_be_undone_in_any_order(api: TestClient) -> None:
    sign_up(api)
    send(api, lines("05/01/2025;AAAA3;compra;10;10,00;0", "06/01/2025;BBBB3;compra;20;10,00;0"))
    rename(api, "AAAA3", "BBBB3")
    rename(api, "BBBB3", "CCCC3")
    assert positions(api) == {"CCCC3": "30"}

    assert api.delete("/assets/aliases/BBBB3", headers=WEB).status_code == 204

    assert positions(api) == {"BBBB3": "30"}  # A → B continua valendo
    assert api.delete("/assets/aliases/AAAA3", headers=WEB).status_code == 204
    assert positions(api) == {"AAAA3": "10", "BBBB3": "20"}


def test_redirecting_an_alias_moves_every_row(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api, "TRPL4", "XXXX3")
    rename(api, "YYYY3", "TRPL4")

    rename(api, "TRPL4", "ISAE4")

    assert positions(api) == {"ISAE4": "150"}


def test_undo_is_refused_when_a_later_sale_needs_the_join(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)
    assert api.post("/trades", json=manual("ISAE4", "120", "sell"), headers=WEB).status_code == 201

    response = api.delete("/assets/aliases/TRPL4", headers=WEB)

    assert response.status_code == 422
    assert "120" not in response.json()["detail"]  # sem quantidades na mensagem
    assert api.get("/assets/aliases", headers=WEB).json() == [{"old": "TRPL4", "new": "ISAE4"}]
    assert positions(api) == {"ISAE4": "30"}


def test_every_portfolio_of_the_person_is_joined(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    other = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB).json()["id"]
    on_other = {**WEB, "x-carteira-portfolio": str(other)}
    assert api.post("/trades", json=manual("TRPL4", "3"), headers=on_other).status_code == 201

    rename(api)

    body = api.get("/portfolio", headers=on_other).json()
    assert {p["ticker"]: p["quantity"] for p in body["positions"]} == {"ISAE4": "3"}
    assert positions(api) == {"ISAE4": "150"}


def test_profile_and_ceiling_are_merged_field_by_field(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    api.put("/assets/TRPL4/profile", json={"sector": "Utilidade Pública"}, headers=WEB)
    api.put("/assets/ISAE4/profile", json={"manager": "Gestora X"}, headers=WEB)
    api.put("/assets/TRPL4/ceiling", json={"price": "30"}, headers=WEB)

    rename(api)

    profiles = {p["ticker"]: p for p in api.get("/assets/profiles", headers=WEB).json()}
    assert (profiles["ISAE4"]["sector"], profiles["ISAE4"]["manager"]) == (
        "Utilidade Pública",
        "Gestora X",
    )
    assert "TRPL4" not in profiles
    settings = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "asset_settings"
    ]
    assert [(s["ticker"], s["ceiling_price"]) for s in settings] == [("ISAE4", "30")]


def test_another_person_settings_on_the_new_code_stay(api: TestClient) -> None:
    """Isolamento: o cadastro e o teto de B no código novo não mudam a junção de A."""
    sign_up(api, "bia@example.com")
    send(api, FIRST)
    api.put("/assets/ISAE4/profile", json={"sector": "Da Bia"}, headers=WEB)
    api.put("/assets/ISAE4/ceiling", json={"price": "40"}, headers=WEB)
    sign_up(api, "ana@example.com")
    send(api, FIRST)
    api.put("/assets/TRPL4/profile", json={"sector": "Da Ana"}, headers=WEB)
    api.put("/assets/TRPL4/ceiling", json={"price": "30"}, headers=WEB)

    rename(api)

    ana = {p["ticker"]: p["sector"] for p in api.get("/assets/profiles", headers=WEB).json()}
    assert ana["ISAE4"] == "Da Ana"
    api.cookies.clear()
    login = {"email": "bia@example.com", "password": PASSWORD}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200
    bia = {p["ticker"]: p["sector"] for p in api.get("/assets/profiles", headers=WEB).json()}
    assert bia["ISAE4"] == "Da Bia"
    settings = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "asset_settings"
    ]
    assert [(s["ticker"], s["ceiling_price"]) for s in settings] == [("ISAE4", "40")]
    assert positions(api) == {"TRPL4": "100", "ISAE4": "50"}


def test_a_join_warns_about_trades_that_look_repeated(api: TestClient) -> None:
    """A mesma compra lançada antes da troca com o código antigo e com o novo."""
    sign_up(api)
    send(api, lines("05/01/2025;TRPL4;compra;100;25,00;0", "07/01/2025;ISAE4;compra;100;25,00;0"))

    result = rename(api)

    assert result["twins"] == 1


def test_twins_are_found_across_a_chain(api: TestClient) -> None:
    """A gêmea já trocada antes (B → C) também conta quando A entra no mesmo papel."""
    sign_up(api)
    send(api, lines("05/01/2025;AAAA3;compra;100;25,00;0", "06/01/2025;BBBB3;compra;100;25,00;0"))
    assert rename(api, "BBBB3", "CCCC3")["twins"] == 0

    assert rename(api, "AAAA3", "CCCC3")["twins"] == 1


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


def test_statement_income_of_the_old_code_joins_and_does_not_duplicate(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)
    old = ["Credito", "15/09/2025", "Dividendo", "TRPL4 - ISA ENERGIA", "CORRETORA", 100, 0.5, 50.0]
    send(api, movimentacao(old), "mov-antigo.xlsx")

    new = ["Credito", "15/09/2025", "Dividendo", "ISAE4 - ISA ENERGIA", "CORRETORA", 100, 0.5, 50.0]
    extra = [
        "Credito",
        "15/10/2025",
        "Dividendo",
        "ISAE4 - ISA ENERGIA",
        "CORRETORA",
        100,
        0.3,
        30.0,
    ]
    send(api, movimentacao(new, extra), "mov-novo.xlsx")

    events = api.get("/income", headers=WEB).json()["events"]
    assert sorted((e["ticker"], e["amount"]) for e in events) == [
        ("ISAE4", "30.00"),
        ("ISAE4", "50.00"),
    ]


def test_cnpj_and_legal_name_move_as_a_pair(api: TestClient) -> None:
    """Ficha do IRPF: o código novo fica com o par dele, ou com o do antigo se não tem nenhum
    (nunca o CNPJ de um com a razão social do outro)."""
    sign_up(api)
    send(api, FIRST)
    old = {"cnpj": "11222333000181", "legal_name": "Empresa Antiga S.A."}
    api.put("/assets/TRPL4/profile", json=old, headers=WEB)
    api.put("/assets/ISAE4/profile", json={"cnpj": "12ABC34501DE35"}, headers=WEB)

    rename(api)

    isae = {p["ticker"]: p for p in api.get("/assets/profiles", headers=WEB).json()}["ISAE4"]
    assert (isae["cnpj"], isae["legal_name"]) == ("12ABC34501DE35", None)
