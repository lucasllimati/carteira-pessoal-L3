"""Notas de aluguel em PDF: gravar sem repetir, mostrar o emprestado, apagar, isolamento."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from carteira.application import lending as cases

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
FIXTURES = Path(__file__).parents[1] / "fixtures" / "sinacor"
NOTE = (FIXTURES / "nota-emprestimo.txt").read_text(encoding="utf-8")
TRADING = (FIXTURES / "nota-compra.txt").read_text(encoding="utf-8")
URL = "/imports/lending-notes"
MakePdf = Callable[..., bytes]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(api: TestClient, content: bytes) -> Any:
    files = {"file": ("aluguel.pdf", content, "application/pdf")}
    return api.post(URL, files=files, headers=WEB)


def shown(api: TestClient) -> dict[str, Any]:
    return api.get(URL, headers=WEB).json()  # type: ignore[no-any-return]


def test_a_note_is_saved_and_shows_what_is_still_lent(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)

    done = send(api, note_pdf([NOTE]))

    assert done.status_code == 201, done.text
    assert (done.json()["saved"], done.json()["repeated"], done.json()["warnings"]) == (2, 0, [])
    found = shown(api)
    assert [(s["ticker"], s["quantity_open"]) for s in found["open"]] == [("ABCD11", 1500)]
    assert found["years"] == [
        {"year": 2026, "count": 2, "gross": "20.00", "withheld": "4.41", "net": "15.19"}
    ]
    assert len(found["settlements"]) == 2
    assert "1000000000000000000001" not in str(found)


def test_sending_the_same_note_again_adds_nothing(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)
    send(api, note_pdf([NOTE]))

    again = send(api, note_pdf([NOTE])).json()

    assert (again["saved"], again["repeated"]) == (0, 2)
    assert len(shown(api)["settlements"]) == 2


def test_the_limit_does_not_count_what_is_already_saved(
    api: TestClient, note_pdf: MakePdf, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.application import lending  # noqa: PLC0415

    monkeypatch.setattr(lending, "MAX_SETTLEMENTS_PER_USER", 2)
    sign_up(api)
    assert send(api, note_pdf([NOTE])).status_code == 201

    again = send(api, note_pdf([NOTE]))
    other = send(api, note_pdf([NOTE.replace("55001", "55002")]))

    assert again.status_code == 201, again.text
    assert (again.json()["saved"], again.json()["repeated"]) == (0, 2)
    assert other.status_code == 422, other.text
    assert len(shown(api)["settlements"]) == 2


def test_a_trading_note_is_refused(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)

    assert send(api, note_pdf([TRADING])).status_code == 422
    assert shown(api)["settlements"] == []


def test_a_file_that_is_not_a_pdf_is_refused(api: TestClient) -> None:
    sign_up(api)

    assert send(api, b"texto qualquer").status_code == 415


def test_a_record_can_be_deleted(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)
    send(api, note_pdf([NOTE]))
    first = shown(api)["settlements"][0]["id"]

    assert api.delete(f"{URL}/{first}", headers=WEB).status_code == 204
    assert api.delete(f"{URL}/{first}", headers=WEB).status_code == 404
    assert len(shown(api)["settlements"]) == 1


def test_another_person_or_portfolio_sees_nothing(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api, "ana@example.com")
    send(api, note_pdf([NOTE]))
    mine = shown(api)["settlements"][0]["id"]
    created = api.post("/portfolios", json={"name": "Outra"}, headers=WEB)
    other = {**WEB, "X-Carteira-Portfolio": str(created.json()["id"])}
    assert api.get(URL, headers=other).json()["settlements"] == []
    assert api.delete(f"{URL}/{mine}", headers=other).status_code == 404
    export = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert len(export["lending_settlements"]) == 2
    sign_up(api, "bia@example.com")

    assert shown(api)["settlements"] == []
    assert api.delete(f"{URL}/{mine}", headers=WEB).status_code == 404
    assert api.delete(f"{URL}/{uuid.uuid4()}", headers=WEB).status_code == 404


def test_the_routes_need_session_and_web_header(api: TestClient, note_pdf: MakePdf) -> None:
    assert api.get(URL, headers=WEB).status_code == 401
    sign_up(api)

    assert api.get(URL).status_code == 403
    files = {"file": ("aluguel.pdf", note_pdf([NOTE]), "application/pdf")}
    assert api.post(URL, files=files).status_code == 403


def test_every_contract_of_a_note_can_be_deleted_at_once(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    send(api, note_pdf([NOTE]))
    number = shown(api)["settlements"][0]["note_number"]

    assert api.delete(f"{URL}/by-note/{number}", headers=WEB).status_code == 204

    assert shown(api)["settlements"] == []
    assert api.delete(f"{URL}/by-note/{number}", headers=WEB).status_code == 404


def test_deleting_a_note_never_touches_another_person_or_portfolio(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api, "ana@example.com")
    send(api, note_pdf([NOTE]))
    number = shown(api)["settlements"][0]["note_number"]
    created = api.post("/portfolios", json={"name": "Outra"}, headers=WEB)
    other = {**WEB, "X-Carteira-Portfolio": str(created.json()["id"])}
    assert api.delete(f"{URL}/by-note/{number}", headers=other).status_code == 404
    sign_up(api, "bia@example.com")

    assert api.delete(f"{URL}/by-note/{number}", headers=WEB).status_code == 404


def test_the_lending_list_follows_a_ticker_rename(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)
    send(api, note_pdf([NOTE]))
    renamed = api.put("/assets/aliases", json={"old": "ABCD11", "new": "WXYZ11"}, headers=WEB)
    assert renamed.status_code == 200, renamed.text

    found = shown(api)

    assert {s["ticker"] for s in found["settlements"]} == {"WXYZ11", "WXYZ3"}
    assert [s["ticker"] for s in found["open"]] == ["WXYZ11"]


def test_reading_the_pdfs_holds_no_database_connection(
    api: TestClient,
    session_factory: sessionmaker[Session],
    note_pdf: MakePdf,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Muitos PDFs passam de 1 min: a transação do login não pode ficar aberta enquanto isso."""
    sign_up(api)
    pool = session_factory.kw["bind"].pool
    held: list[int] = []
    real = cases.read_files

    def spy(*args: Any, **kwargs: Any) -> Any:
        held.append(pool.checkedout())
        return real(*args, **kwargs)

    monkeypatch.setattr(cases, "read_files", spy)

    assert send(api, note_pdf([NOTE])).status_code == 201

    assert held == [0]
