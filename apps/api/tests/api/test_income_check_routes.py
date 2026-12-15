"""Conferência dos proventos com o Yahoo: diferenças, só leitura e isolamento."""

from collections.abc import Iterator, Mapping
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import UserRepository
from carteira.api.deps import today
from carteira.api.routes.income import get_dividend_provider
from carteira.domain.money import Currency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 11, 16)
TRADES = "\n".join(
    ["data;ticker;operacao;quantidade;preco;custos", "10/01/2026;ITSA4;compra;100;10,00;0"]
).encode()


class FakeDividends:
    def __init__(self) -> None:
        self.asked: list[set[str]] = []

    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, list[tuple[date, Decimal]] | None]:
        self.asked.append(set(requests))
        return {
            ticker: [(date(2026, 3, 2), Decimal("0.20")), (date(2026, 6, 1), Decimal("0.10"))]
            for ticker in requests
        }


@pytest.fixture
def fake(api: TestClient) -> Iterator[FakeDividends]:
    provider = FakeDividends()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    overrides[get_dividend_provider] = lambda: provider
    yield provider
    overrides.pop(today, None)
    overrides.pop(get_dividend_provider, None)


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def setup_ana(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    response = api.post("/imports", files={"file": ("c.csv", TRADES, "text/csv")}, headers=WEB)
    assert response.status_code == 201, response.text
    income = {"pay_date": "2026-03-20", "ticker": "ITSA4", "kind": "dividendo", "amount": "15.00"}
    assert api.post("/income", json=income, headers=WEB).status_code == 201


def test_check_lists_missing_and_different_without_changing_anything(
    api: TestClient, fake: FakeDividends
) -> None:
    setup_ana(api)
    before = api.get("/income").json()["events"]

    response = api.get("/income/yahoo-check?months=12", headers=WEB)

    assert response.status_code == 200, response.text
    body = response.json()
    assert [(i["status"], i["ex_date"]) for i in body["items"]] == [
        ("different", "2026-03-02"),
        ("missing", "2026-06-01"),
    ]
    assert body["items"][0]["expected"] == "20.00"
    assert body["items"][0]["recorded"] == "15.00"
    assert body["checked"] == ["ITSA4"]
    assert fake.asked == [{"ITSA4"}]
    assert api.get("/income").json()["events"] == before


def test_check_only_sees_and_sends_the_session_users_data(
    api: TestClient, fake: FakeDividends
) -> None:
    setup_ana(api)
    login_as(api, "bia@example.com")

    response = api.get("/income/yahoo-check", headers=WEB)

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["checked"] == []
    assert fake.asked == []  # nada da Ana sai para o provedor


def test_another_persons_portfolio_is_not_found_and_nothing_is_sent(
    api: TestClient, fake: FakeDividends, session_factory: sessionmaker[Session]
) -> None:
    """Revisão 2026-12-14 (QA): a carteira de outra pessoa no header dá 404, como em toda rota
    que lê dado de carteira, e nenhum código dela vai ao provedor."""
    setup_ana(api)
    with session_factory.begin() as session:
        ana = UserRepository(session).get_by_email("ana@example.com")
        assert ana is not None
        anas = str(PortfolioRepository(session).add(ana.id, "Carteira 2").id)
    login_as(api, "bia@example.com")

    response = api.get("/income/yahoo-check", headers={**WEB, "x-carteira-portfolio": anas})

    assert response.status_code == 404
    assert fake.asked == []


def test_check_needs_a_session_and_a_valid_period(api: TestClient, fake: FakeDividends) -> None:
    api.cookies.clear()
    assert api.get("/income/yahoo-check", headers=WEB).status_code == 401
    login_as(api, "ana@example.com")
    assert api.get("/income/yahoo-check?months=241", headers=WEB).status_code == 422


def test_check_without_the_web_client_header_sends_nothing(
    api: TestClient, fake: FakeDividends
) -> None:
    setup_ana(api)

    response = api.get("/income/yahoo-check", headers={"sec-fetch-site": "cross-site"})

    assert response.status_code == 403
    assert fake.asked == []
