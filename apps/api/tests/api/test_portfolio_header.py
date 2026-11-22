"""Carteira ativa pelo header `X-Carteira-Portfolio` (ADR 0009): escopo, principal e isolamento."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import UserRepository

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
BUY = {
    "trade_date": "2025-03-10",
    "ticker": "ITSA4",
    "side": "buy",
    "quantity": "3000",
    "unit_price": "10.00",
    "fees": "0",
}
SELL = {**BUY, "trade_date": "2026-02-12", "side": "sell", "unit_price": "12.00"}
CSV = b"data;ticker;operacao;quantidade;preco;custos\n10/01/2026;WEGE3;compra;10;40,00;0\n"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def second_portfolio(factory: sessionmaker[Session], email: str = "ana@example.com") -> str:
    with factory.begin() as session:
        user = UserRepository(session).get_by_email(email)
        assert user is not None
        return str(PortfolioRepository(session).add(user.id, "Carteira 2").id)


def on(portfolio_id: str) -> dict[str, str]:
    return {**WEB, "x-carteira-portfolio": portfolio_id}


def tickers(api: TestClient, headers: dict[str, str]) -> list[str]:
    return sorted(p["ticker"] for p in api.get("/portfolio", headers=headers).json()["positions"])


def test_without_the_header_the_main_portfolio_is_used(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    second = second_portfolio(session_factory)

    assert api.post("/trades", json=BUY, headers=WEB).status_code == 201

    assert tickers(api, WEB) == ["ITSA4"]
    assert tickers(api, on(second)) == []


def test_trades_go_to_the_portfolio_in_the_header(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    second = second_portfolio(session_factory)

    assert api.post("/trades", json=BUY, headers=on(second)).status_code == 201

    assert tickers(api, on(second)) == ["ITSA4"]
    assert tickers(api, WEB) == []


@pytest.mark.parametrize("header", ["abc", str(uuid.uuid4()), "' OR 1=1 --"])
def test_a_malformed_or_unknown_header_is_404(api: TestClient, header: str) -> None:
    sign_up(api)

    response = api.get("/portfolio", headers=on(header))

    assert response.status_code == 404
    assert response.json()["detail"] == "Carteira não encontrada."


def test_another_persons_portfolio_is_404(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api, "ana@example.com")
    ana_second = second_portfolio(session_factory, "ana@example.com")
    sign_up(api, "bia@example.com")

    reads = api.get("/portfolio", headers=on(ana_second))
    writes = api.post("/trades", json=BUY, headers=on(ana_second))
    imports = api.post(
        "/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=on(ana_second)
    )

    assert (reads.status_code, writes.status_code, imports.status_code) == (404, 404, 404)
    sign_up_again = api.post(
        "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )
    assert sign_up_again.status_code == 200
    assert tickers(api, on(ana_second)) == []


def test_tax_always_uses_the_main_portfolio(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    second = second_portfolio(session_factory)
    api.post("/trades", json=BUY, headers=on(second))
    api.post("/trades", json=SELL, headers=on(second))

    from_main = api.get("/tax/monthly", headers=WEB).json()["months"]
    from_second = api.get("/tax/monthly", headers=on(second)).json()["months"]

    assert from_main == []
    assert from_second == []


def test_the_same_file_imports_into_two_portfolios(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    second = second_portfolio(session_factory)

    first = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    again = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=on(second))
    undo = api.delete(f"/imports/{again.json()['import_id']}", headers=on(second))

    assert (first.status_code, again.status_code) == (201, 201)
    assert undo.status_code == 204
    assert tickers(api, WEB) == ["WEGE3"]
    assert tickers(api, on(second)) == []


def test_export_v8_lists_portfolios_and_tags_each_row(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    second = second_portfolio(session_factory)
    api.post("/trades", json=BUY, headers=WEB)
    api.post("/trades", json=BUY, headers=on(second))

    body = api.get("/account/export", headers=WEB).json()

    assert body["version"] == 8
    names = {p["id"]: (p["name"], p["is_main"]) for p in body["portfolios"]}
    assert names[second] == ("Carteira 2", False)
    assert sorted(names.values()) == [("Carteira 2", False), ("Carteira principal", True)]
    assert sorted(t["portfolio_id"] for t in body["trades"]) == sorted(names)


def test_registering_creates_the_main_portfolio(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)

    with session_factory.begin() as session:
        user = UserRepository(session).get_by_email("ana@example.com")
        assert user is not None
        rows = PortfolioRepository(session).list_rows(user.id)

    assert [(row.name, row.is_main) for row in rows] == [("Carteira principal", True)]
