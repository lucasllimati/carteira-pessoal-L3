"""Garantias: cadastro, nota cifrada, limites, exportação e isolamento."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from carteira.domain.finance.attachments import MAX_ATTACHMENT_BYTES

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
URL = "/finance/warranties"
PDF = b"%PDF-1.7 nota da geladeira"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def body(**changes: object) -> dict[str, object]:
    return {"name": "Geladeira", "bought_on": "2026-03-10", "ends_on": "2027-03-10", **changes}


def create(api: TestClient, **changes: object) -> dict[str, object]:
    response = api.post(URL, json=body(**changes), headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def send(api: TestClient, item: dict[str, object], content: bytes = PDF) -> int:
    files = {"file": ("../minha nota.pdf", content, "text/html")}
    return api.put(f"{URL}/{item['id']}/file", files=files, headers=WEB).status_code


def test_the_first_to_end_comes_first_and_names_are_sealed(api: TestClient, engine: Engine) -> None:
    sign_up(api)
    create(api, name="Depois", ends_on="2028-01-01")
    create(api, name="Antes")

    assert [w["name"] for w in api.get(URL, headers=WEB).json()] == ["Antes", "Depois"]
    with engine.connect() as connection:
        names = connection.scalars(text("SELECT name FROM finance_warranties")).all()
    assert not any(b"Antes" in bytes(name) for name in names)


def test_the_receipt_is_sealed_and_comes_back_as_a_download(
    api: TestClient, engine: Engine
) -> None:
    sign_up(api)
    item = create(api)
    assert api.get(f"{URL}/{item['id']}/file", headers=WEB).status_code == 404

    assert send(api, item) == 200
    saved = api.get(URL, headers=WEB).json()[0]
    file = api.get(f"{URL}/{item['id']}/file", headers=WEB)

    assert (saved["kind"], saved["size_bytes"]) == ("pdf", len(PDF))
    assert file.content == PDF
    assert file.headers["content-type"] == "application/pdf"
    assert file.headers["content-disposition"] == f'attachment; filename="{saved["file_name"]}"'
    assert file.headers["cache-control"] == "no-store"
    with engine.connect() as connection:
        raw = connection.scalar(text("SELECT content FROM finance_warranties"))
    assert b"geladeira" not in bytes(raw)


def test_only_small_pdfs_and_images_are_kept(api: TestClient) -> None:
    sign_up(api)
    item = create(api)

    assert send(api, item, b"") == 422
    assert send(api, item, b"<html><script>alert(1)</script>") == 422
    assert send(api, item, PDF + b"x" * MAX_ATTACHMENT_BYTES) == 413


@pytest.mark.parametrize(
    "wrong", [{"name": "  "}, {"ends_on": "2026-03-09"}, {"bought_on": "2099-01-01"}]
)
def test_what_does_not_add_up_is_refused(api: TestClient, wrong: dict[str, object]) -> None:
    sign_up(api)
    assert api.post(URL, json=body(**wrong), headers=WEB).status_code == 422


def test_editing_keeps_the_receipt_and_the_export_lists_it(api: TestClient) -> None:
    sign_up(api)
    item = create(api)
    assert send(api, item) == 200
    url = f"{URL}/{item['id']}"

    edited = api.put(url, json=body(name="Fogão"), headers=WEB).json()
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert (edited["name"], edited["kind"]) == ("Fogão", "pdf")
    assert exported["finance"]["warranties"] == [
        {
            "name": "Fogão",
            "bought_on": "2026-03-10",
            "ends_on": "2027-03-10",
            "kind": "pdf",
            "size_bytes": len(PDF),
        }
    ]
    assert api.delete(url, headers=WEB).status_code == 204
    assert api.get(URL, headers=WEB).json() == []


def test_someone_elses_warranty_is_not_found(api: TestClient) -> None:
    assert api.get(URL, headers=WEB).status_code == 401
    sign_up(api)
    item = create(api)
    assert send(api, item) == 200
    url = f"{URL}/{item['id']}"

    sign_up(api, "bia@example.com")

    assert api.get(URL, headers=WEB).json() == []
    assert api.get(f"{url}/file", headers=WEB).status_code == 404
    assert api.put(url, json=body(), headers=WEB).status_code == 404
    assert send(api, item) == 404
    assert api.delete(url, headers=WEB).status_code == 404
