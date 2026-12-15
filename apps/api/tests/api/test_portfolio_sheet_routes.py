"""Planilha da carteira: baixar, editar fora, conferir o antes e depois e gravar."""

import csv
import io
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
HGLG = {
    "trade_date": "2020-03-10",
    "ticker": "HGLG11",
    "side": "buy",
    "quantity": "10",
    "unit_price": "150.25",
    "fees": "1.50",
    "currency": "BRL",
}
BTC = {
    **HGLG,
    "ticker": "BTC",
    "quantity": "0.1234567891",
    "unit_price": "250000.12345678",
    "trade_date": "2021-05-03",
}
TEMPLATE = "data;ticker;operacao;quantidade;preco;custos"
type Cells = list[dict[str, str]]
type Preview = dict[str, object]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def sign_in(api: TestClient, email: str) -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/login", json=body, headers=WEB).status_code == 200


def add(api: TestClient, trade: dict[str, str], **headers: str) -> str:
    response = api.post("/trades", json=trade, headers={**WEB, **headers})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def trades(api: TestClient, **headers: str) -> list[dict[str, str]]:
    return api.get("/trades", headers={**WEB, **headers}).json()  # type: ignore[no-any-return]


def download(api: TestClient, file_format: str = "csv", **headers: str) -> bytes:
    response = api.get(
        "/trades/sheet", params={"file_format": file_format}, headers={**WEB, **headers}
    )
    assert response.status_code == 200, response.text
    return response.content


def edited(content: bytes, change: Callable[[Cells], Cells | None]) -> bytes:
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig")), delimiter=";"))
    names = list(rows[0])
    rows = change(rows) or rows
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, names, delimiter=";")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


def set_quantity(value: str, line: int = 0) -> Callable[[Cells], None]:
    def change(rows: Cells) -> None:
        rows[line]["quantidade"] = value

    return change


def preview(api: TestClient, content: bytes, name: str = "c.csv", **headers: str) -> Preview:
    response = api.post(
        "/trades/sheet/preview", files={"file": (name, content)}, headers={**WEB, **headers}
    )
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def counts(plan: Preview) -> tuple[int, int, int, int]:
    groups = [plan[name]["total"] for name in ("updates", "creates", "missing")]  # type: ignore[index]
    return (*groups, plan["unchanged"])  # type: ignore[return-value]


def confirm(
    api: TestClient, content: bytes, plan: Preview, status: int = 200, **fields: str
) -> dict[str, object]:
    response = api.post(
        "/trades/sheet",
        files={"file": ("c.csv", content)},
        data={"fingerprint": str(plan["fingerprint"]), **fields},
        headers=WEB,
    )
    assert response.status_code == status, response.text
    return response.json()  # type: ignore[no-any-return]


@pytest.mark.parametrize("file_format", ["csv", "xlsx"])
def test_the_untouched_sheet_has_nothing_to_change(api: TestClient, file_format: str) -> None:
    sign_up(api)
    add(api, HGLG)
    add(api, BTC)
    add(api, {**BTC, "quantity": "1234567.1234567891", "unit_price": "0.00000001"})

    plan = preview(api, download(api, file_format), f"c.{file_format}")

    assert counts(plan) == (0, 0, 0, 3)
    assert plan["errors"] == []


def test_ten_becomes_a_hundred_only_after_confirming(api: TestClient) -> None:
    """O caso pedido: HGLG11 de 2020 com 10 cotas vira 100 na mesma linha."""
    sign_up(api)
    trade_id = add(api, HGLG)
    content = edited(download(api), set_quantity("100"))

    plan = preview(api, content)

    assert counts(plan) == (1, 0, 0, 0)
    [change] = plan["updates"]["items"]  # type: ignore[index]
    assert (change["before"]["quantity"], change["after"]["quantity"]) == ("10", "100")
    assert trades(api)[0]["quantity"] == "10"  # conferir não grava

    done = confirm(api, content, plan)
    assert [done[k] for k in ("updated", "created", "deleted")] == [1, 0, 0]
    [item] = trades(api)
    assert (item["id"], item["quantity"], item["unit_price"]) == (trade_id, "100", "150.25")
    # O mesmo arquivo de novo: nada a fazer.
    assert counts(preview(api, content)) == (0, 0, 0, 1)


def test_the_first_sheet_still_works_after_several_rounds(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    first = download(api)
    for quantity in ("100", "1000"):
        content = edited(first, set_quantity(quantity))
        confirm(api, content, preview(api, content))

    assert [t["quantity"] for t in trades(api)] == ["1000"]


def test_excel_edited_by_hand(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    book = load_workbook(io.BytesIO(download(api, "xlsx")))
    sheet = book.active
    assert sheet is not None
    sheet["D2"] = 100
    sheet["E2"] = 151.1
    buffer = io.BytesIO()
    book.save(buffer)

    plan = preview(api, buffer.getvalue(), "c.xlsx")

    [change] = plan["updates"]["items"]  # type: ignore[index]
    assert (change["after"]["quantity"], change["after"]["unit_price"]) == ("100", "151.1")
    confirm(api, buffer.getvalue(), plan)
    assert trades(api)[0]["quantity"] == "100"


def test_new_lines_and_copied_lines_enter_once(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)

    def change(rows: Cells) -> Cells:
        copy = {**rows[0], "data": "10/04/2020"}  # linha copiada, com o id da original
        blank = {**rows[0], "data": "10/05/2020", "id": ""}
        return [copy, *rows, blank]

    content = edited(download(api), change)
    plan = preview(api, content)
    assert counts(plan) == (0, 2, 0, 1)

    confirm(api, content, plan)

    assert len(trades(api)) == 3
    assert counts(preview(api, content)) == (0, 0, 0, 3)


def test_unchecked_lines_stay_as_they_are(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    add(api, BTC)

    def change(rows: Cells) -> None:
        rows[0]["quantidade"] = "100"
        rows[1]["quantidade"] = "2"

    content = edited(download(api), change)
    plan = preview(api, content)
    first, _ = plan["updates"]["items"]  # type: ignore[index]

    assert confirm(api, content, plan, skipped=first["key"])["updated"] == 1

    assert {t["ticker"]: t["quantity"] for t in trades(api)} == {"HGLG11": "10", "BTC": "2"}


def test_removed_lines_only_leave_when_asked(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    add(api, BTC)

    def change(rows: Cells) -> Cells:
        rows[0]["quantidade"] = "100"
        return rows[:1]

    content = edited(download(api), change)
    plan = preview(api, content)
    assert counts(plan) == (1, 0, 1, 0)
    assert plan["can_delete_missing"] is True

    confirm(api, content, plan)
    assert len(trades(api)) == 2

    plan = preview(api, content)
    assert confirm(api, content, plan, delete_missing="true")["deleted"] == 1
    assert [t["ticker"] for t in trades(api)] == ["HGLG11"]


def test_a_line_with_error_blocks_deleting_but_not_the_rest(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    add(api, BTC)

    def change(rows: Cells) -> None:
        rows[0]["quantidade"] = "100"
        rows[1]["quantidade"] = "muitos"

    content = edited(download(api), change)
    plan = preview(api, content)

    assert [e["line"] for e in plan["errors"]] == [3]  # type: ignore[attr-defined]
    assert plan["can_delete_missing"] is False
    assert confirm(api, content, plan, delete_missing="true")["deleted"] == 0
    assert len(trades(api)) == 2


def test_a_wallet_changed_meanwhile_asks_to_check_again(api: TestClient) -> None:
    sign_up(api)
    trade_id = add(api, HGLG)
    content = edited(download(api), set_quantity("100"))
    plan = preview(api, content)
    api.put(f"/trades/{trade_id}", json={**HGLG, "quantity": "30"}, headers=WEB)

    confirm(api, content, plan, status=409)

    assert trades(api)[0]["quantity"] == "30"


def test_a_change_that_does_not_fit_saves_nothing(api: TestClient) -> None:
    sign_up(api)
    add(api, BTC)
    add(api, HGLG)
    add(api, {**HGLG, "side": "sell", "trade_date": "2020-06-10"})

    def change(rows: Cells) -> None:
        rows[0]["quantidade"] = "4"  # a venda de 10 deixa de caber
        rows[2]["quantidade"] = "9"

    content = edited(download(api), change)

    confirm(api, content, preview(api, content), status=422)

    assert sorted(t["quantity"] for t in trades(api)) == ["0.1234567891", "10", "10"]


def test_buy_and_sale_change_together(api: TestClient) -> None:
    """A conferência é só no fim: a ordem das linhas não atrapalha."""
    sign_up(api)
    add(api, HGLG)
    add(api, {**HGLG, "side": "sell", "trade_date": "2020-06-10"})

    def change(rows: Cells) -> Cells:
        for row in rows:
            row["quantidade"] = "40"
        return rows[::-1]

    content = edited(download(api), change)
    confirm(api, content, preview(api, content))

    assert [t["quantity"] for t in trades(api)] == ["40", "40"]


def test_imported_lines_keep_the_correction(api: TestClient) -> None:
    sign_up(api)
    original = f"{TEMPLATE}\n10/03/2020;HGLG11;compra;10;150,25;0".encode()
    assert api.post("/imports", files={"file": ("a.csv", original)}, headers=WEB).is_success
    content = edited(download(api), set_quantity("100"))
    confirm(api, content, preview(api, content))

    again = f"{TEMPLATE}\n10/03/2020;HGLG11;compra;10;150,25;0\n".encode()
    assert api.post("/imports", files={"file": ("b.csv", again)}, headers=WEB).is_success

    [item] = trades(api)
    assert item["quantity"] == "100"
    assert item["edited_at"] is not None


def test_the_sheet_sent_to_imports_is_not_imported(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    for file_format in ("csv", "xlsx"):
        content = download(api, file_format)
        response = api.post("/imports", files={"file": (f"c.{file_format}", content)}, headers=WEB)
        assert response.status_code == 409
        assert response.json()["code"] == "portfolio_sheet"
    assert len(trades(api)) == 1


def test_a_sheet_of_another_portfolio_is_copied_then_updated(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    content = download(api)
    other = api.post("/portfolios", json={"name": "Testes"}, headers=WEB).json()["id"]
    on_other = {"x-carteira-portfolio": other}

    plan = preview(api, content, **on_other)
    assert counts(plan) == (0, 1, 0, 0)
    assert plan["unknown_ids"] == 1
    response = api.post(
        "/trades/sheet",
        files={"file": ("c.csv", content)},
        data={"fingerprint": str(plan["fingerprint"])},
        headers={**WEB, **on_other},
    )
    assert response.json()["created"] == 1

    bigger = edited(content, set_quantity("100"))
    assert counts(preview(api, bigger, **on_other)) == (1, 0, 0, 0)
    assert trades(api)[0]["quantity"] == "10"  # a carteira de origem não muda


def test_another_person_never_sees_or_changes_the_lines(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    content = edited(download(api), set_quantity("100"))
    sign_up(api, "bia@example.com")

    plan = preview(api, content)
    assert counts(plan) == (0, 1, 0, 0)  # o id da Ana não diz nada para a Bia
    assert plan["unknown_ids"] == 1
    confirm(api, content, plan)
    assert b"HGLG11" in download(api)

    sign_in(api, "ana@example.com")
    assert [t["quantity"] for t in trades(api)] == ["10"]


def test_requires_login_and_the_web_header(api: TestClient) -> None:
    sign_up(api)
    files = {"file": ("c.csv", b"x")}
    assert api.get("/trades/sheet").status_code == 403
    assert api.post("/trades/sheet/preview", files=files).status_code == 403
    assert api.post("/trades/sheet", files=files).status_code == 403
    api.cookies.clear()
    assert api.get("/trades/sheet", headers=WEB).status_code == 401
    assert api.post("/trades/sheet/preview", files=files, headers=WEB).status_code == 401


@pytest.mark.parametrize("content", [b"", b"data;id\n1;2", b"PK\x03\x04lixo", b"\xff\x00;;"])
def test_unreadable_files_are_refused(api: TestClient, content: bytes) -> None:
    sign_up(api)
    response = api.post("/trades/sheet/preview", files={"file": ("c.csv", content)}, headers=WEB)
    assert response.status_code == 422


def test_excel_without_the_id_column_never_offers_to_delete(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    add(api, BTC)
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(TEMPLATE.split(";"))
    sheet.append(["10/03/2020", "HGLG11", "compra", "100", "150,25", 1.5])
    buffer = io.BytesIO()
    book.save(buffer)

    plan = preview(api, buffer.getvalue(), "c.xlsx")

    assert counts(plan) == (1, 0, 1, 0)
    assert plan["can_delete_missing"] is False


def test_chained_corrections_keep_the_first_key(api: TestClient) -> None:
    """10 vira 20 e 20 vira 30: importar depois a compra de 20 não a duplica."""
    sign_up(api)
    add(api, {**HGLG, "fees": "0"})
    add(api, {**HGLG, "fees": "0", "quantity": "20"})

    def change(rows: Cells) -> None:
        for row in rows:
            row["quantidade"] = {"10": "20", "20": "30"}[row["quantidade"]]

    content = edited(download(api), change)
    confirm(api, content, preview(api, content))

    original = f"{TEMPLATE}\n10/03/2020;HGLG11;compra;20;150,25;0".encode()
    imported = api.post("/imports", files={"file": ("a.csv", original)}, headers=WEB).json()
    assert imported["inserted"] == 0
    assert sorted(t["quantity"] for t in trades(api)) == ["20", "30"]


def test_two_lines_can_swap_values(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    add(api, {**HGLG, "quantity": "20"})

    def change(rows: Cells) -> None:
        for row in rows:
            row["quantidade"] = {"10": "20", "20": "10"}[row["quantidade"]]

    content = edited(download(api), change)

    assert confirm(api, content, preview(api, content))["updated"] == 2


def sheet_of_equal_lines(total: int) -> bytes:
    lines = ["data;ticker;operacao;quantidade;preco;id"]
    return "\n".join(lines + ["10/03/2020;ITSA4;compra;1;10,00;"] * total).encode()


def test_many_equal_lines(api: TestClient) -> None:
    sign_up(api)
    allowed = sheet_of_equal_lines(900)
    assert confirm(api, allowed, preview(api, allowed))["created"] == 900
    assert counts(preview(api, allowed)) == (0, 0, 0, 900)

    above = sheet_of_equal_lines(1_001)
    confirm(api, above, preview(api, above), status=422)
    assert len(trades(api)) == 900


def test_the_error_list_is_capped(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    bad = b"\n10/03/2020;ITSA4;compra;1;0,123456789;;BRL;" * 300

    plan = preview(api, download(api) + bad)

    assert (len(plan["errors"]), plan["error_total"]) == (200, 300)  # type: ignore[arg-type]
    assert plan["can_delete_missing"] is False


def test_a_long_accented_header_is_still_the_sheet(api: TestClient) -> None:
    sign_up(api)
    add(api, HGLG)
    first, rest = download(api).split(b"\r\n", 1)
    content = first + (";" + "ção" * 700).encode()[:1500] + b"\r\n" + rest

    response = api.post("/imports", files={"file": ("c.csv", content)}, headers=WEB)

    assert response.status_code == 409


def test_a_cut_excel_never_offers_to_delete(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_up(api)
    for day in ("10", "11", "12"):
        add(api, {**HGLG, "trade_date": f"2020-03-{day}"})
    content = download(api, "xlsx")
    for module in ("xlsx", "portfolio_sheet.tab"):
        monkeypatch.setattr(f"carteira.adapters.connectors.{module}.MAX_SCANNED_ROWS", 3)

    plan = preview(api, content, "c.xlsx")

    assert plan["missing"]["total"] == 1  # type: ignore[index]
    assert plan["can_delete_missing"] is False
