"""Importar só a partir de uma data (`since` em `POST /imports`)."""

import io

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from openpyxl import Workbook

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
HEADER = "data;ticker;operacao;quantidade;preco;custos"
OLD = "10/12/2025;ITSA4;compra;100;10,00;0"
NEW = "10/01/2026;ITSA4;compra;50;11,00;0"
FILE = "\n".join([HEADER, OLD, NEW]).encode()


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def post(
    api: TestClient,
    content: bytes = FILE,
    *,
    since: str | None = None,
    name: str = "a.csv",
    restore: bool = False,
) -> Response:
    data = {"since": since} if since is not None else {}
    if restore:
        data["restore_excluded"] = "true"
    return api.post(
        "/imports",
        files={"file": (name, content, "application/octet-stream")},
        data=data,
        headers=WEB,
    )


def dates(api: TestClient) -> list[str]:
    return sorted(t["trade_date"] for t in api.get("/trades", headers=WEB).json())


def test_only_the_lines_from_the_date_on_are_saved(api: TestClient) -> None:
    sign_up(api)
    body = post(api, since="2026-01-01").json()

    assert (body["inserted"], body["trades_read"]) == (1, 1)
    assert (body["since"], body["older"]) == ("2026-01-01", 1)
    assert dates(api) == ["2026-01-10"]


def test_the_whole_file_later_brings_only_what_was_left_out(api: TestClient) -> None:
    sign_up(api)
    post(api, since="2026-01-01")
    body = post(api).json()

    assert (body["already_imported"], body["inserted"], body["duplicates"]) == (False, 1, 1)
    assert (body["since"], body["older"]) == (None, 0)
    assert dates(api) == ["2025-12-10", "2026-01-10"]


def test_the_same_cut_twice_changes_nothing(api: TestClient) -> None:
    sign_up(api)
    first = post(api, since="2026-01-01").json()
    again = post(api, since="2026-01-01").json()

    assert again["already_imported"] is True
    assert again["import_id"] == first["import_id"]
    assert again["older"] == 1


def test_a_cut_of_a_file_already_imported_whole_duplicates_nothing(api: TestClient) -> None:
    sign_up(api)
    post(api)
    body = post(api, since="2026-01-01").json()

    assert (body["inserted"], body["duplicates"]) == (0, 1)
    assert dates(api) == ["2025-12-10", "2026-01-10"]


def test_undoing_the_cut_after_the_whole_file_does_not_lock_its_lines(api: TestClient) -> None:
    sign_up(api)
    cut = post(api, since="2026-01-01").json()
    post(api)
    assert api.delete(f"/imports/{cut['import_id']}", headers=WEB).status_code == 204
    assert dates(api) == ["2025-12-10"]

    assert post(api, since="2026-01-01").json()["inserted"] == 1
    assert dates(api) == ["2025-12-10", "2026-01-10"]


def test_nothing_from_the_date_on_is_refused_with_the_date(api: TestClient) -> None:
    sign_up(api)
    response = post(api, since="2026-06-01")

    assert response.status_code == 422
    assert "01/06/2026" in response.json()["detail"]
    assert dates(api) == []


def test_an_invalid_date_is_refused(api: TestClient) -> None:
    sign_up(api)

    assert post(api, since="ontem").status_code == 422


def test_what_came_before_stays_as_it_was(api: TestClient) -> None:
    """A venda do arquivo usa a compra que já estava salva antes da data."""
    sign_up(api)
    post(api, "\n".join([HEADER, OLD]).encode(), name="antigo.csv")
    changed = "\n".join(
        [HEADER, "10/12/2025;ITSA4;compra;999;1,00;0", "12/01/2026;ITSA4;venda;40;12,00;0"]
    ).encode()
    assert post(api, changed, since="2026-01-01").status_code == 201

    position = api.get("/portfolio", headers=WEB).json()["positions"][0]
    assert float(position["quantity"]) == 60


def test_only_the_excluded_lines_from_the_date_on_come_back(api: TestClient) -> None:
    sign_up(api)
    post(api)
    for trade in api.get("/trades", headers=WEB).json():
        assert api.delete(f"/trades/{trade['id']}", headers=WEB).status_code == 204

    assert post(api, since="2026-01-01").json()["excluded"] == 1
    post(api, since="2026-01-01", restore=True)

    assert dates(api) == ["2026-01-10"]


def test_the_statement_is_cut_too(api: TestClient) -> None:
    sign_up(api)
    book = Workbook()
    sheet = book.active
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
    settled = "Transferência - Liquidação"
    product = "ITSA4 - ITAUSA"
    sheet.append(["Credito", "10/12/2025", settled, product, "CORRETORA", 100, 10, 1000])
    sheet.append(["Credito", "20/12/2025", "Dividendo", product, "CORRETORA", 100, 1, 100])
    sheet.append(["Credito", "10/01/2026", settled, product, "CORRETORA", 50, 10, 500])
    buffer = io.BytesIO()
    book.save(buffer)

    body = post(api, buffer.getvalue(), since="2026-01-01", name="extrato.xlsx").json()

    assert (body["kind"], body["inserted"], body["older"]) == ("statement", 1, 2)
    assert dates(api) == ["2026-01-10"]


def test_the_cut_of_one_person_does_not_touch_another(api: TestClient) -> None:
    sign_up(api)
    post(api, since="2026-01-01")
    sign_up(api, "bia@example.com")

    assert dates(api) == []
    assert post(api, since="2026-01-01").json()["already_imported"] is False
