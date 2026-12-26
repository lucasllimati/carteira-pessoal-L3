"""Comprovantes nos lançamentos de Finanças: tipo pelos magic bytes, cifrado no banco, só
para a dona, apagado com o lançamento, listado na exportação. Arquivos sintéticos."""

from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from carteira.domain.finance import attachments as limits

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
PDF = b"%PDF-1.4\n% comprovante sintetico SEGREDO-FICTICIO\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def sign_in(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/login", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 200, response.text


def spend(api: TestClient) -> str:
    body = {"name": "Conta Inter", "institution": "inter", "opening_date": "2026-01-01"}
    account = api.post("/finance/accounts", json=body, headers=WEB)
    assert account.status_code == 201, account.text
    tx = {
        "account_id": account.json()["id"],
        "posted_on": "2026-11-10",
        "amount": "-150.00",
        "description": "Consulta médica",
    }
    created = api.post("/finance/transactions", json=tx, headers=WEB)
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def attach(
    api: TestClient, tx: str, content: bytes = PDF, name: str = "../../etc/passwd.pdf"
) -> Any:
    files = {"file": (name, content, "application/pdf")}
    return api.post(f"/finance/transactions/{tx}/attachments", files=files, headers=WEB)


def test_upload_lists_and_downloads_only_as_attachment(api: TestClient, engine: Engine) -> None:
    sign_up(api)
    tx = spend(api)

    created = attach(api, tx)
    listed = api.get(f"/finance/transactions/{tx}/attachments", headers=WEB)
    download = api.get(f"/finance/attachments/{created.json()['id']}", headers=WEB)

    assert created.status_code == 201, created.text
    body = created.json()
    assert (body["kind"], body["size_bytes"]) == ("pdf", len(PDF))
    assert body["file_name"].startswith("comprovante-")
    assert body["file_name"].endswith(".pdf")
    assert "passwd" not in str(body)
    assert listed.json() == [body]
    assert download.status_code == 200
    assert download.content == PDF
    assert download.headers["content-type"] == "application/pdf"
    assert download.headers["content-disposition"] == f'attachment; filename="{body["file_name"]}"'
    assert download.headers["cache-control"] == "no-store"
    assert download.headers["x-content-type-options"] == "nosniff"
    assert download.headers["content-security-policy"].startswith("sandbox")
    with engine.connect() as connection:
        raw = connection.scalar(text("SELECT content FROM finance_attachments"))
    assert b"SEGREDO-FICTICIO" not in bytes(raw)
    assert b"%PDF" not in bytes(raw)


def test_the_type_comes_from_the_bytes_not_from_name_or_header(api: TestClient) -> None:
    sign_up(api)
    tx = spend(api)

    html = attach(api, tx, b"<html><script>alert(1)</script></html>", name="recibo.pdf")
    svg = attach(api, tx, b"<svg xmlns='http://www.w3.org/2000/svg'/>", name="recibo.png")
    png = attach(api, tx, PNG, name="recibo.pdf")

    assert html.status_code == 422
    assert svg.status_code == 422
    assert png.status_code == 201
    assert png.json()["kind"] == "png"
    download = api.get(f"/finance/attachments/{png.json()['id']}", headers=WEB)
    assert download.headers["content-type"] == "image/png"


def test_empty_and_too_large_files_are_refused(api: TestClient) -> None:
    sign_up(api)
    tx = spend(api)

    empty = attach(api, tx, b"")
    large = attach(api, tx, b"%PDF-" + b"0" * limits.MAX_ATTACHMENT_BYTES)

    assert empty.status_code == 422
    assert large.status_code == 413
    assert api.get(f"/finance/transactions/{tx}/attachments", headers=WEB).json() == []


def test_a_transaction_holds_a_limited_number_of_receipts(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_up(api)
    tx = spend(api)
    monkeypatch.setattr("carteira.application.finance.attachments.MAX_PER_TRANSACTION", 1)

    first = attach(api, tx)
    second = attach(api, tx)

    assert first.status_code == 201
    assert second.status_code == 422


def test_deleting_the_transaction_deletes_its_receipts(api: TestClient, engine: Engine) -> None:
    sign_up(api)
    tx = spend(api)
    attachment = attach(api, tx).json()["id"]

    assert api.delete(f"/finance/transactions/{tx}", headers=WEB).status_code == 204

    assert api.get(f"/finance/attachments/{attachment}", headers=WEB).status_code == 404
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM finance_attachments")) == 0


def test_deleting_a_receipt(api: TestClient) -> None:
    sign_up(api)
    tx = spend(api)
    attachment = attach(api, tx).json()["id"]

    deleted = api.delete(f"/finance/attachments/{attachment}", headers=WEB)

    assert deleted.status_code == 204
    assert api.get(f"/finance/transactions/{tx}/attachments", headers=WEB).json() == []
    assert api.delete(f"/finance/attachments/{attachment}", headers=WEB).status_code == 404


def test_another_person_gets_404_everywhere(api: TestClient) -> None:
    sign_up(api, "bia@example.com")
    sign_up(api)
    tx = spend(api)
    attachment = attach(api, tx).json()["id"]
    sign_in(api, "bia@example.com")

    assert api.get(f"/finance/attachments/{attachment}", headers=WEB).status_code == 404
    assert api.delete(f"/finance/attachments/{attachment}", headers=WEB).status_code == 404
    assert api.get(f"/finance/transactions/{tx}/attachments", headers=WEB).status_code == 404
    assert attach(api, tx).status_code == 404
    sign_in(api, "ana@example.com")
    assert api.get(f"/finance/attachments/{attachment}", headers=WEB).status_code == 200


def test_receipts_need_login_and_the_web_client_header(api: TestClient) -> None:
    sign_up(api)
    tx = spend(api)
    attachment = attach(api, tx).json()["id"]

    without_header = api.get(f"/finance/attachments/{attachment}")
    api.cookies.clear()
    anonymous = api.get(f"/finance/attachments/{attachment}", headers=WEB)

    assert without_header.status_code == 403
    assert anonymous.status_code == 401


def test_the_export_lists_the_receipts_without_their_content(api: TestClient) -> None:
    sign_up(api)
    tx = spend(api)
    created = attach(api, tx).json()

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 62
    [listed] = body["finance"]["attachments"]
    when = listed.pop("created_at")
    assert listed == {
        "id": created["id"],
        "transaction_id": tx,
        "kind": "pdf",
        "size_bytes": len(PDF),
    }
    assert datetime.fromisoformat(when) == datetime.fromisoformat(created["created_at"])
    assert "SEGREDO-FICTICIO" not in str(body)


def test_deleting_the_account_deletes_the_receipts(api: TestClient, engine: Engine) -> None:
    sign_up(api)
    attach(api, spend(api))

    response = api.post(
        "/account/delete", json={"password": PASSWORD, "confirmation": "APAGAR"}, headers=WEB
    )

    assert response.status_code == 204, response.text
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM finance_attachments")) == 0


def test_a_person_holds_a_limited_number_of_receipts(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_up(api)
    tx = spend(api)
    monkeypatch.setattr("carteira.application.finance.attachments.MAX_PER_USER", 1)

    first = attach(api, tx)
    second = attach(api, tx)

    assert first.status_code == 201
    assert second.status_code == 422


def test_the_database_refuses_a_receipt_on_someone_elses_transaction(
    api: TestClient, engine: Engine
) -> None:
    sign_up(api, "bia@example.com")
    sign_up(api)
    tx = spend(api)

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO finance_attachments (id, user_id, transaction_id, kind, size_bytes,"
                " content) SELECT gen_random_uuid(), u.id, CAST(:tx AS uuid), 'pdf', 1, '\\x00'"
                " FROM users u WHERE u.email = 'bia@example.com'"
            ),
            {"tx": tx},
        )
