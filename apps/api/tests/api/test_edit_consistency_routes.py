"""Corrigir o passado refaz tudo dali para frente: a carteira corrigida dá os mesmos
números de uma criada já certa, em toda tela que sai das compras e vendas."""

from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.routes.portfolio import get_history_provider, get_quote_provider
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 4, 2)
Row = tuple[str, str, str, str, str]
RIGHT: list[Row] = [
    ("2020-03-18", "PETR4", "buy", "300", "14.80"),
    ("2020-09-16", "XPML11", "buy", "40", "102.00"),
    ("2022-06-15", "PETR4", "sell", "150", "29.40"),
    ("2025-11-12", "XPML11", "buy", "20", "100.50"),
    ("2026-02-11", "PETR4", "buy", "10", "41.00"),
]
# Compra de 2020 com quantidade e data erradas, preço 100 vezes maior e uma linha a mais.
WRONG: list[Row] = [
    ("2020-04-18", "PETR4", "buy", "30000", "14.80"),
    ("2020-09-16", "XPML11", "buy", "40", "10200.00"),
    ("2022-06-15", "PETR4", "sell", "150", "29.40"),
    ("2025-11-12", "XPML11", "buy", "20", "100.50"),
    ("2026-02-11", "PETR4", "buy", "10", "41.00"),
    ("2021-05-12", "ABEV3", "buy", "300", "17.80"),
]
INCOME = [
    ("2020-05-20", "2020-05-04", "PETR4", "dividendo", "0.50"),
    ("2021-05-20", "2021-05-04", "PETR4", "dividendo", "1.10"),
    ("2023-05-20", "2023-05-04", "PETR4", "dividendo", "1.20"),
    ("2025-10-15", "2025-09-30", "XPML11", "rendimento", "0.92"),
    ("2026-03-13", "2026-02-27", "XPML11", "rendimento", "0.92"),
]
SCREENS = [
    "/portfolio?quotes=true",  # Visão geral e Posições
    "/portfolio/history",  # Compras e vendas: aportes por mês
    "/portfolio/value-history?quotes=true",  # evolução
    "/portfolio/returns?quotes=true",
    "/portfolio/contributions?quotes=true",
    "/portfolio/snapshot?day=2021-01-04&quotes=true",
    "/net-worth/history",  # Patrimônio e Fechamento do mês
    "/income",  # Proventos
    "/income/analysis?start=2020-01&end=2026-04",
    "/tax/monthly",
]


class FakeMarket:
    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        return {
            ticker: {start + timedelta(days=i): Decimal(30) for i in range((end - start).days + 1)}
            for ticker, (_currency, start, end) in requests.items()
        }

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        at = datetime(2026, 4, 2, 15, tzinfo=UTC)
        return {t: Quote(t, Money(Decimal(32), c), None, at) for t, c in tickers.items()}


@pytest.fixture
def web(api: TestClient) -> Iterator[TestClient]:
    market = FakeMarket()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    overrides[get_history_provider] = lambda: market
    overrides[get_quote_provider] = lambda: market
    yield api
    for dependency in (today, get_history_provider, get_quote_provider):
        overrides.pop(dependency, None)


def trade(row: Row) -> dict[str, str]:
    day, ticker, side, quantity, price = row
    return {
        "trade_date": day,
        "ticker": ticker,
        "side": side,
        "quantity": quantity,
        "unit_price": price,
        "fees": "0",
        "currency": "BRL",
    }


def person(web: TestClient, email: str, rows: list[Row]) -> list[str]:
    web.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert web.post("/auth/register", json=body, headers=WEB).status_code == 201
    ids = []
    for row in rows:
        created = web.post("/trades", json=trade(row), headers=WEB)
        assert created.status_code == 201, created.text
        ids.append(created.json()["id"])
    for pay, ex, ticker, kind, per_share in INCOME:
        saved = web.post(
            "/income",
            json={
                "pay_date": pay,
                "ex_date": ex,
                "ticker": ticker,
                "kind": kind,
                "per_share": per_share,
            },
            headers=WEB,
        )
        assert saved.status_code == 201, saved.text
    return ids


def without_row_details(value: Any) -> Any:
    """Tira o que identifica a linha no banco, não a conta."""
    if isinstance(value, dict):
        skip = {"id", "created_at", "edited_at", "quote_as_of"}
        return {k: without_row_details(v) for k, v in value.items() if k not in skip}
    if isinstance(value, list):
        return [without_row_details(v) for v in value]
    return value


def screens(web: TestClient) -> dict[str, Any]:
    found = {}
    for path in SCREENS:
        response = web.get(path, headers=WEB)
        assert response.status_code == 200, f"{path}: {response.text}"
        found[path] = without_row_details(response.json())
    return found


def assert_same(fixed: dict[str, Any], right: dict[str, Any]) -> None:
    for path in SCREENS:
        assert fixed[path] == right[path], path


def test_editing_old_trades_equals_a_portfolio_created_right(web: TestClient) -> None:
    ids = person(web, "ana@example.com", WRONG)
    before = screens(web)
    for trade_id, row in zip(ids, RIGHT, strict=False):
        saved = web.put(f"/trades/{trade_id}", json=trade(row), headers=WEB)
        assert saved.status_code == 200, saved.text
    assert web.delete(f"/trades/{ids[-1]}", headers=WEB).status_code == 204
    fixed = screens(web)

    person(web, "bia@example.com", RIGHT)
    right = screens(web)

    assert_same(fixed, right)
    assert all(before[path] != right[path] for path in SCREENS if path != "/tax/monthly")


def test_fixing_by_the_sheet_equals_a_portfolio_created_right(web: TestClient) -> None:
    person(web, "ana@example.com", WRONG)
    sheet = web.get("/trades/sheet", params={"file_format": "csv"}, headers=WEB)
    lines = sheet.content.decode("utf-8-sig").splitlines()
    ids = {tuple(line.split(";")[:3]): line.split(";")[-1] for line in lines[1:]}
    keep = [lines[0]]
    for wrong, (day, ticker, side, quantity, price) in zip(WRONG, RIGHT, strict=False):
        label = {"buy": "compra", "sell": "venda"}[side]
        old = f"{date.fromisoformat(wrong[0]):%d/%m/%Y}"
        new = f"{date.fromisoformat(day):%d/%m/%Y}"
        row_id = ids[old, ticker, label]
        keep.append(f"{new};{ticker};{label};{quantity};{price.replace('.', ',')};0;BRL;{row_id}")
    content = "\r\n".join(keep).encode()
    files = {"file": ("carteira.csv", content, "text/csv")}
    preview = web.post("/trades/sheet/preview", files=files, headers=WEB).json()
    data = {"fingerprint": preview["fingerprint"], "delete_missing": "true"}
    saved = web.post("/trades/sheet", files=files, data=data, headers=WEB)
    assert saved.status_code == 200, saved.text
    fixed = screens(web)

    person(web, "bia@example.com", RIGHT)

    assert_same(fixed, screens(web))
