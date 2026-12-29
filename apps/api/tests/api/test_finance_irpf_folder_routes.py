"""Pasta de comprovantes do ano: o que entra, o zip e o isolamento (banco real)."""

import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import WEB, sign_up, spend

pytestmark = pytest.mark.integration

URL = "/finance/irpf-folder"
PDF = b"%PDF-1.4\nconteudo de teste\n%%EOF\n"


def attach(api: TestClient, key: str) -> None:
    done = api.post(
        f"/finance/transactions/{key}/attachments",
        files={"file": ("nota.pdf", PDF, "application/pdf")},
        headers=WEB,
    )
    assert done.status_code == 201, done.text


def test_the_folder_and_its_zip(api: TestClient) -> None:
    account = sign_up(api)
    doctor = spend(api, account, "-300.00", "=CONSULTA QA", "Saúde")
    spend(api, account, "-90.00", "CURSO QA", "Educação")
    spend(api, account, "-50.00", "MERCADO QA", "Mercado")
    assert api.get(f"{URL}/zip", params={"year": 2026}, headers=WEB).status_code == 422
    attach(api, doctor)
    groups = api.get(URL, params={"year": 2026}, headers=WEB).json()
    assert [(g["name"], [e["receipts"] for e in g["entries"]]) for g in groups] == [
        ("Educação", [0]),
        ("Saúde", [1]),
    ]
    done = api.get(f"{URL}/zip", params={"year": 2026}, headers=WEB)
    assert done.status_code == 200
    with zipfile.ZipFile(io.BytesIO(done.content)) as packed:
        [receipt] = [name for name in packed.namelist() if name != "lista.csv"]
        assert packed.read(receipt) == PDF
        listing = packed.read("lista.csv").decode("utf-8-sig")
    assert "'=CONSULTA QA;BRL;300,00" in listing  # não vira fórmula
    assert "falta" in listing
    assert "MERCADO" not in listing
    assert api.get(URL, params={"year": 2025}, headers=WEB).json() == []


def test_the_tag_counts_and_someone_else_sees_nothing(api: TestClient) -> None:
    key = spend(api, sign_up(api), "-50.00", "OUTRO QA", "Mercado")
    marks = {"tags": ["IRPF"], "reconciled": False}
    done = api.put(f"/finance/transactions/{key}/marks", json=marks, headers=WEB)
    assert done.status_code == 204
    [group] = api.get(URL, params={"year": 2026}, headers=WEB).json()
    assert (group["name"], len(group["entries"])) == ("Etiqueta irpf", 1)
    attach(api, key)
    sign_up(api, "bia@example.com")
    assert api.get(URL, params={"year": 2026}, headers=WEB).json() == []
    assert api.get(f"{URL}/zip", params={"year": 2026}, headers=WEB).status_code == 422
