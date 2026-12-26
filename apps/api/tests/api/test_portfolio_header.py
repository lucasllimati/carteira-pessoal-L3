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


@pytest.mark.parametrize("header", ["abc", "00000000-0000-4000-8000-000000000000", "' OR 1=1 --"])
def test_a_malformed_or_unknown_header_is_404(api: TestClient, header: str) -> None:
    sign_up(api)

    response = api.get("/portfolio", headers=on(header))

    assert response.status_code == 404
    assert response.json() == {"detail": "Carteira não encontrada.", "code": "portfolio_not_found"}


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

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 61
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


def test_person_wide_routes_ignore_a_stale_portfolio_header(api: TestClient) -> None:
    """Lista de acompanhamento e exclusão da conta são da pessoa: um header velho (carteira
    apagada noutra aba) não pode bloquear o direito de apagar a conta."""
    sign_up(api)
    stale = on(str(uuid.uuid4()))

    watched = api.put(
        "/watchlist/WEGE3",
        json={"currency": "BRL", "ceiling_price": None, "note": None},
        headers=stale,
    )
    deleted = api.post(
        "/account/delete", json={"password": PASSWORD, "confirmation": "APAGAR"}, headers=stale
    )

    assert watched.status_code == 200
    assert deleted.status_code == 204


RESERVE = {
    "name": "Conta remunerada",
    "asset_class": "caixa",
    "currency": "BRL",
    "is_emergency_reserve": True,
    "first_entry": {"entry_date": "2026-09-01", "kind": "deposit", "amount": "10000.00"},
}


def test_the_emergency_reserve_lives_only_in_the_main_portfolio(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    """A reserva (e a tela dela) usa só a principal: marcada noutra carteira, sumiria de
    todas as telas (fora do patrimônio da carteira e fora da reserva)."""
    sign_up(api)
    second = second_portfolio(session_factory)

    refused = api.post("/holdings", json=RESERVE, headers=on(second))
    plain = api.post(
        "/holdings", json={**RESERVE, "is_emergency_reserve": False}, headers=on(second)
    )
    marked_later = api.put(f"/holdings/{plain.json()['id']}", json=RESERVE, headers=on(second))
    in_main = api.post("/holdings", json=RESERVE, headers=WEB)

    assert refused.status_code == 422
    assert "principal" in refused.json()["detail"]
    assert plain.status_code == 201
    assert marked_later.status_code == 422
    assert in_main.status_code == 201


INCOME = {"pay_date": "2026-02-10", "ticker": "ITSA4", "kind": "dividendo", "amount": "12.34"}
EVENT = {"event_date": "2025-06-02", "ticker": "ITSA4", "kind": "split", "quantity": "2"}
CDB = {
    "name": "CDB Banco Exemplo",
    "asset_class": "renda_fixa",
    "currency": "BRL",
    "first_entry": {"entry_date": "2026-01-05", "kind": "deposit", "amount": "1000.00"},
}


def test_items_of_one_portfolio_are_404_from_another_of_the_same_person(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    """O mesmo dono, outra carteira: lançamento, provento, evento, investimento e movimento
    da principal não aparecem nem se apagam com o header da Carteira 2."""
    sign_up(api)
    second = on(second_portfolio(session_factory))
    trade = api.post("/trades", json=BUY, headers=WEB).json()["id"]
    income = api.post("/income", json=INCOME, headers=WEB).json()["id"]
    event = api.post("/corporate-events", json=EVENT, headers=WEB).json()["id"]
    holding = api.post("/holdings", json=CDB, headers=WEB).json()["id"]
    detail = api.get(f"/holdings/{holding}", headers=WEB).json()
    entry = detail["entries"][0]["id"]

    attempts = {
        "trade": api.delete(f"/trades/{trade}", headers=second).status_code,
        "income": api.delete(f"/income/{income}", headers=second).status_code,
        "event": api.delete(f"/corporate-events/{event}", headers=second).status_code,
        "event_edit": api.put(
            f"/corporate-events/{event}", json={**EVENT, "quantity": "3"}, headers=second
        ).status_code,
        "holding": api.get(f"/holdings/{holding}", headers=second).status_code,
        "holding_delete": api.delete(f"/holdings/{holding}", headers=second).status_code,
        "entry": api.delete(f"/holdings/{holding}/entries/{entry}", headers=second).status_code,
    }

    assert attempts == dict.fromkeys(attempts, 404)
    assert api.get(f"/holdings/{holding}", headers=WEB).status_code == 200
    assert tickers(api, WEB) == ["ITSA4"]
    [kept] = api.get("/corporate-events", headers=WEB).json()
    assert kept["quantity"] == "2"


def test_a_sale_in_the_main_portfolio_shows_up_in_the_tax(api: TestClient) -> None:
    """Controle positivo do teste da Carteira 2: na principal, a venda entra no IR."""
    sign_up(api)
    api.post("/trades", json=BUY, headers=WEB)
    api.post("/trades", json=SELL, headers=WEB)

    months = api.get("/tax/monthly", headers=WEB).json()["months"]

    assert [m["month"] for m in months] == ["2026-02"]
