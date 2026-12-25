"""Trazer de volta linhas de arquivo que a pessoa excluiu: só pedindo, com o mesmo arquivo."""

import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
HEADER = "data;ticker;operacao;quantidade;preco;custos"
FILE = "\n".join(
    [HEADER, "10/01/2026;ITSA4;compra;100;10,00;0", "11/01/2026;ITSA4;compra;50;11,00;0"]
).encode()


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(
    api: TestClient,
    content: bytes = FILE,
    *,
    restore: bool = False,
    name: str = "a.csv",
    portfolio: str | None = None,
) -> dict[str, object]:
    response = api.post(
        "/imports",
        files={"file": (name, content, "application/octet-stream")},
        data={"restore_excluded": "true"} if restore else None,
        headers={**WEB, **({"X-Carteira-Portfolio": portfolio} if portfolio else {})},
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def dates(api: TestClient) -> list[str]:
    return sorted(t["trade_date"] for t in api.get("/trades", headers=WEB).json())


def drop_first(api: TestClient) -> None:
    trade = next(
        t for t in api.get("/trades", headers=WEB).json() if t["trade_date"] == "2026-01-10"
    )
    assert api.delete(f"/trades/{trade['id']}", headers=WEB).status_code == 204


def statement(*rows: list[object]) -> bytes:
    sheet_rows = [
        [
            "Entrada/Saída",
            "Data",
            "Movimentação",
            "Produto",
            "Instituição",
            "Quantidade",
            "Preço unitário",
            "Valor da Operação",
        ],
        *rows,
    ]
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Movimentação"
    for row in sheet_rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_the_same_file_says_how_many_lines_were_excluded(api: TestClient) -> None:
    sign_up(api)
    assert send(api)["excluded"] == 0
    drop_first(api)

    again = send(api)

    assert (again["already_imported"], again["excluded"]) == (True, 1)
    assert dates(api) == ["2026-01-11"]  # só informa


def test_restoring_brings_the_line_back_into_the_same_import(api: TestClient) -> None:
    sign_up(api)
    first = send(api)
    drop_first(api)

    result = send(api, restore=True)

    assert (result["inserted"], result["excluded"]) == (1, 0)
    assert result["already_imported"] is False
    assert result["import_id"] == first["import_id"]
    assert dates(api) == ["2026-01-10", "2026-01-11"]
    assert len(api.get("/imports", headers=WEB).json()) == 1
    # Nada mais a trazer: pedir de novo não duplica.
    assert send(api, restore=True)["already_imported"] is True
    assert dates(api) == ["2026-01-10", "2026-01-11"]


def test_undoing_the_import_also_removes_the_restored_line(api: TestClient) -> None:
    sign_up(api)
    first = send(api)
    drop_first(api)
    send(api, restore=True)

    assert api.delete(f"/imports/{first['import_id']}", headers=WEB).status_code == 204

    assert dates(api) == []


def test_restoring_keeps_the_other_corrections(api: TestClient) -> None:
    sign_up(api)
    send(api)
    second = next(
        t for t in api.get("/trades", headers=WEB).json() if t["trade_date"] == "2026-01-11"
    )
    fields = ("trade_date", "ticker", "side", "unit_price", "fees", "currency")
    body = {**{k: second[k] for k in fields}, "quantity": "70"}
    assert api.put(f"/trades/{second['id']}", json=body, headers=WEB).status_code == 200
    drop_first(api)

    assert send(api, restore=True)["inserted"] == 1

    quantities = {t["trade_date"]: t["quantity"] for t in api.get("/trades", headers=WEB).json()}
    assert quantities == {"2026-01-10": "100", "2026-01-11": "70"}


def test_income_of_the_statement_is_restored(api: TestClient) -> None:
    sign_up(api)
    content = statement(
        ["Credito", "20/01/2026", "Rendimento", "MXRF11 - FUNDO", "CORRETORA", 100, 0.1, 10]
    )
    send(api, content, name="movimentacao.xlsx")
    [event] = api.get("/income", headers=WEB).json()["events"]
    assert api.delete(f"/income/{event['id']}", headers=WEB).status_code == 204

    result = send(api, content, name="movimentacao.xlsx", restore=True)

    assert (result["inserted"], result["excluded"]) == (1, 0)
    [event] = api.get("/income", headers=WEB).json()["events"]
    assert event["amount"] == "10.00"


def test_a_restored_line_that_does_not_fit_stays_excluded(api: TestClient) -> None:
    """No extrato, a venda que não fecha é recusada: ela continua na lista de excluídas."""
    sign_up(api)
    buy = {
        "trade_date": "2026-01-02",
        "ticker": "MXRF11",
        "side": "buy",
        "quantity": "100",
        "unit_price": "10.00",
        "fees": "0",
        "currency": "BRL",
    }
    buy_id = api.post("/trades", json=buy, headers=WEB).json()["id"]
    content = statement(
        [
            "Debito",
            "20/01/2026",
            "Transferência - Liquidação",
            "MXRF11 - FUNDO",
            "CORRETORA",
            100,
            11,
            1100,
        ]
    )
    assert send(api, content, name="m.xlsx")["inserted"] == 1
    sale = next(t for t in api.get("/trades", headers=WEB).json() if t["side"] == "sell")
    assert api.delete(f"/trades/{sale['id']}", headers=WEB).status_code == 204
    assert api.delete(f"/trades/{buy_id}", headers=WEB).status_code == 204

    result = send(api, content, name="m.xlsx", restore=True)

    assert (result["inserted"], result["excluded"]) == (0, 1)
    assert len(result["rejected"]) == 1  # type: ignore[arg-type]


def test_a_restored_event_that_does_not_fit_stays_excluded(api: TestClient) -> None:
    """Desdobro sem a posição que o sustenta é recusado: continua na lista de excluídas."""
    sign_up(api)
    buy = ["Credito", "12/01/2026", "Transferência - Liquidação", "ITSA4 - ITAUSA", "CORRETORA"]
    split = ["Credito", "12/04/2026", "Desdobro", "ITSA4 - ITAUSA", "CORRETORA"]
    first = send(api, statement([*buy, 100, 10, 1000], [*split, 100, "-", "-"]), name="a.xlsx")
    [event] = api.get("/corporate-events", headers=WEB).json()
    assert api.delete(f"/corporate-events/{event['id']}", headers=WEB).status_code == 204
    assert api.delete(f"/imports/{first['import_id']}", headers=WEB).status_code == 204

    result = send(api, statement([*split, 100, "-", "-"]), name="b.xlsx", restore=True)

    assert (result["inserted"], result["excluded"], result["duplicates"]) == (0, 1, 0)
    assert len(result["rejected"]) == 1  # type: ignore[arg-type]
    assert api.get("/corporate-events", headers=WEB).json() == []


BONUS = [
    "Credito",
    "12/04/2026",
    "Bonificação em Ativos",
    "ITSA4 - ITAUSA",
    "CORRETORA",
    20,
    "-",
    "-",
]


def event_ids(api: TestClient, portfolio: str | None = None) -> list[str]:
    headers = {**WEB, **({"X-Carteira-Portfolio": portfolio} if portfolio else {})}
    return [e["id"] for e in api.get("/corporate-events", headers=headers).json()]


@pytest.mark.parametrize("which", [0, 1])
def test_restoring_one_of_two_identical_events_brings_exactly_it_back(
    api: TestClient, which: int
) -> None:
    """Dois eventos iguais no arquivo (chaves de ocorrência 1 e 2): o que foi excluído volta,
    seja qual for, e o outro não conta duas vezes."""
    sign_up(api)
    content = statement(settled_buy("12/01/2026"), BONUS, BONUS)
    send(api, content, name="m.xlsx")
    ids = event_ids(api)
    assert len(ids) == 2
    assert api.delete(f"/corporate-events/{ids[which]}", headers=WEB).status_code == 204

    result = send(api, content, name="m.xlsx", restore=True)

    assert (result["inserted"], result["excluded"], result["duplicates"]) == (1, 0, 0)
    assert len(event_ids(api)) == 2


def test_a_restored_event_joins_the_one_typed_by_hand(api: TestClient) -> None:
    """Excluiu a linha do arquivo e lançou o mesmo evento à mão, com a data-ex: ao trazer a
    linha de volta, é um evento só (as ações não dobram)."""
    sign_up(api)
    content = statement(settled_buy("12/01/2026"), BONUS)
    send(api, content, name="m.xlsx")
    [event] = event_ids(api)
    assert api.delete(f"/corporate-events/{event}", headers=WEB).status_code == 204
    typed = {
        "ticker": "ITSA4",
        "kind": "bonus",
        "event_date": "2026-04-10",
        "quantity": "20",
        "total_cost": "0",
    }
    created = api.post("/corporate-events", json=typed, headers=WEB)
    assert created.status_code == 201, created.text

    result = send(api, content, name="m.xlsx", restore=True)

    assert (result["inserted"], result["excluded"]) == (0, 0)
    assert len(event_ids(api)) == 1


def test_an_excluded_event_is_remembered_only_in_its_own_portfolio(api: TestClient) -> None:
    sign_up(api)
    content = statement(settled_buy("12/01/2026"), BONUS)
    send(api, content, name="m.xlsx")
    [event] = event_ids(api)
    assert api.delete(f"/corporate-events/{event}", headers=WEB).status_code == 204
    other = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB).json()["id"]

    result = send(api, content, name="m.xlsx", portfolio=other)

    assert result["excluded"] == 0
    assert len(event_ids(api, other)) == 1
    assert event_ids(api) == []  # a principal segue sem o evento
    assert send(api, content, name="m.xlsx")["excluded"] == 1


def test_restoring_touches_only_this_person_and_portfolio(api: TestClient) -> None:
    sign_up(api)
    send(api)
    drop_first(api)
    other = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB).json()["id"]

    assert send(api, restore=True, portfolio=other)["inserted"] == 2
    assert send(api)["excluded"] == 1  # a principal segue com a linha fora

    sign_up(api, "bia@example.com")
    assert send(api, restore=True)["inserted"] == 2
    api.cookies.clear()
    api.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB)
    assert send(api)["excluded"] == 1
    assert dates(api) == ["2026-01-11"]


def settled_buy(day: str) -> list[object]:
    return [
        "Credito",
        day,
        "Transferência - Liquidação",
        "ITSA4 - ITAUSA",
        "CORRETORA",
        100,
        10,
        1000,
    ]


def test_a_saved_twin_does_not_take_the_match_of_the_restored_line(api: TestClient) -> None:
    """Duas compras iguais; a excluída foi lançada à mão. Trazer de volta não conta três."""
    sign_up(api)
    content = statement(settled_buy("14/01/2026"), settled_buy("14/01/2026"))
    assert send(api, content, name="m.xlsx")["inserted"] == 2
    twin = api.get("/trades", headers=WEB).json()[1]
    assert api.delete(f"/trades/{twin['id']}", headers=WEB).status_code == 204
    manual = {
        "trade_date": "2026-01-12",
        "ticker": "ITSA4",
        "side": "buy",
        "quantity": "100",
        "unit_price": "10.00",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.post("/trades", json=manual, headers=WEB).status_code == 201

    result = send(api, content, name="m.xlsx", restore=True)

    assert (result["inserted"], result["duplicates"]) == (0, 1)
    assert len(dates(api)) == 2


def test_the_history_counts_what_the_import_holds(api: TestClient) -> None:
    sign_up(api)
    send(api)
    for _ in range(2):
        drop_first(api)
        assert send(api, restore=True)["duplicates"] == 0

    [row] = api.get("/imports", headers=WEB).json()
    assert (row["trades_inserted"], row["trades_read"]) == (2, 2)


def test_a_refused_restore_changes_nothing(api: TestClient) -> None:
    """No CSV, a venda que não fecha derruba o pedido: a linha segue excluída."""
    sign_up(api)
    content = "\n".join(
        [HEADER, "10/01/2026;ITSA4;compra;100;10,00;0", "11/01/2026;ITSA4;venda;100;11,00;0"]
    ).encode()
    send(api, content)
    for side in ("sell", "buy"):
        trade = next(t for t in api.get("/trades", headers=WEB).json() if t["side"] == side)
        assert api.delete(f"/trades/{trade['id']}", headers=WEB).status_code == 204
    sale = "\n".join([HEADER, "11/01/2026;ITSA4;venda;100;11,00;0"]).encode()

    response = api.post(
        "/imports",
        files={"file": ("v.csv", sale, "text/csv")},
        data={"restore_excluded": "true"},
        headers=WEB,
    )

    assert response.status_code == 422
    assert dates(api) == []
    assert send(api, content)["excluded"] == 2
