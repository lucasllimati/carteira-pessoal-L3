"""`GET /tax/irpf`: a remuneração do aluguel de quem emprestou (dúvida 23, caso aluguel-001)."""

from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = [pytest.mark.integration, pytest.mark.fiscal]

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
NOTE = (Path(__file__).parents[1] / "fixtures" / "sinacor" / "nota-emprestimo.txt").read_text(
    encoding="utf-8"
)
MakePdf = Callable[..., bytes]


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2027, 3, 10)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(api: TestClient, content: bytes, headers: dict[str, str] | None = None) -> None:
    files = {"file": ("aluguel.pdf", content, "application/pdf")}
    sent = api.post("/imports/lending-notes", files=files, headers=headers or WEB)
    assert sent.status_code == 201, sent.text


def irpf(api: TestClient, year: int) -> Any:
    response = api.get(f"/tax/irpf?year={year}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_lender_gets_the_net_remuneration_of_the_year(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    send(api, note_pdf([NOTE]))

    lending = irpf(api, 2026)["lending"]

    assert (lending["settlements"], lending["gross"], lending["withheld"], lending["net"]) == (
        2,
        "20.00",
        "4.41",
        "15.19",
    )
    assert "Tributação Exclusiva/Definitiva" in lending["reason"]
    assert irpf(api, 2025)["lending"] is None


def test_only_the_main_portfolio_and_the_person_count(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)
    created = api.post("/portfolios", json={"name": "Outra"}, headers=WEB)
    assert created.status_code == 201, created.text
    send(api, note_pdf([NOTE]), {**WEB, "X-Carteira-Portfolio": str(created.json()["id"])})

    assert irpf(api, 2026)["lending"] is None

    send(api, note_pdf([NOTE]))
    sign_up(api, "bia@example.com")
    assert irpf(api, 2026)["lending"] is None
