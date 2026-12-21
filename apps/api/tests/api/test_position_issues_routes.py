"""`GET /portfolio/issues`: a central de inconsistências da carteira em uso."""

from collections.abc import Iterator, Mapping
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.routes.portfolio import get_history_provider
from carteira.domain.money import Currency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 4, 2)
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "12/01/2026;ITSA4;compra;100;10,00;0;BRL",
        # Digitou o preço do lote no lugar do unitário: 100 no lugar de 10.
        "12/02/2026;ITSA4;compra;10;100,00;0;BRL",
    ]
).encode()


class FakeHistory:
    """Fechamento de 10 todo dia para qualquer ativo."""

    def __init__(self) -> None:
        self.asked: list[set[str]] = []

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.append(set(requests))
        return {
            ticker: {start + timedelta(days=i): Decimal(10) for i in range((end - start).days + 1)}
            for ticker, (_currency, start, end) in requests.items()
        }


@pytest.fixture
def history(api: TestClient) -> Iterator[FakeHistory]:
    fake = FakeHistory()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    overrides[get_history_provider] = lambda: fake
    yield fake
    for dependency in (today, get_history_provider):
        overrides.pop(dependency, None)


def login(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert imported.status_code == 201, imported.text


def issues(api: TestClient, query: str = "") -> dict[str, object]:
    response = api.get(f"/portfolio/issues?{query}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def add_bonus_without_cost(api: TestClient, ticker: str, quantity: str) -> None:
    body = {
        "event_date": "2026-03-02",
        "ticker": ticker,
        "kind": "bonus",
        "quantity": quantity,
        "currency": "BRL",
    }
    response = api.post("/corporate-events", json=body, headers=WEB)
    assert response.status_code == 201, response.text


def test_a_bonus_without_cost_is_listed_without_asking_for_prices(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    add_bonus_without_cost(api, "ITSA4", "11")

    body = issues(api)

    assert body["prices_checked"] is False
    assert [(i["kind"], i["ticker"]) for i in body["items"]] == [("cost_pending", "ITSA4")]  # type: ignore[union-attr]
    assert history.asked == []  # sem o opt-in, nem o código sai


def test_a_new_code_with_the_same_quantity_suggests_joining_the_history(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    add_bonus_without_cost(api, "ITSB4", "110")

    items = issues(api)["items"]

    assert [(i["kind"], i["ticker"], i["other"]) for i in items] == [  # type: ignore[union-attr]
        ("ticker_change", "ITSB4", "ITSA4")
    ]


def test_with_quotes_a_price_far_from_the_close_points_to_the_trade(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)

    body = issues(api, "quotes=true")

    assert body["prices_checked"] is True
    [item] = body["items"]  # type: ignore[misc]
    trades = api.get("/trades", headers=WEB).json()
    wrong = next(t for t in trades if t["unit_price"].startswith("100"))
    assert item["kind"] == "price_outlier"
    assert item["trade_id"] == wrong["id"]
    assert (item["trade_date"], item["close"], item["deviation"]) == (
        "2026-02-12",
        "10.00",
        "900.00",
    )
    assert history.asked == [{"ITSA4"}]


def test_another_person_never_sees_my_issues(api: TestClient, history: FakeHistory) -> None:
    login(api, "ana@example.com")
    add_bonus_without_cost(api, "ITSA4", "11")
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert issues(api, "quotes=true") == {"items": [], "prices_checked": True}


def test_issues_need_login_and_the_web_header(api: TestClient, history: FakeHistory) -> None:
    assert api.get("/portfolio/issues", headers=WEB).status_code == 401
    login(api)

    assert api.get("/portfolio/issues").status_code == 403


def test_one_check_per_person_at_a_time(api: TestClient, history: FakeHistory) -> None:
    from carteira.api.report_gate import ReportBusyError, get_issues_gate  # noqa: PLC0415

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    login(api)
    api.app.dependency_overrides[get_issues_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.get("/portfolio/issues", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_issues_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429


def add_trade(api: TestClient, day: str, ticker: str, quantity: str, price: str) -> str:
    body = {
        "trade_date": day,
        "ticker": ticker,
        "side": "buy",
        "quantity": quantity,
        "unit_price": price,
        "fees": "0",
        "currency": "BRL",
    }
    response = api.post("/trades", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_an_old_price_is_also_compared_with_the_week_of_the_trade(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    wrong = add_trade(api, "2020-03-18", "PETR4", "10", "1480.00")
    add_trade(api, "2020-03-19", "PETR4", "10", "14.00")  # 40% acima: folga do antigo

    items = issues(api, "quotes=true")["items"]

    old = [item for item in items if item["trade_date"] == "2020-03-18"]  # type: ignore[attr-defined]
    assert [(i["kind"], i["trade_id"], i["close"]) for i in old] == [
        ("price_outlier", wrong, "10.00")
    ]
    assert not [i for i in items if i["trade_date"] == "2020-03-19"]  # type: ignore[attr-defined]


def test_a_huge_trade_is_listed_without_quotes_and_once_with_them(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    for day in ("2026-01-13", "2026-01-14", "2026-01-15"):
        add_trade(api, day, "ITSA4", "100", "10.00")
    huge = add_trade(api, "2020-03-18", "PETR4", "2640000", "10.00")
    both = add_trade(api, "2026-01-16", "VALE3", "10000", "100.00")

    without = issues(api)["items"]
    with_quotes = issues(api, "quotes=true")["items"]

    sizes = [i for i in without if i["kind"] == "value_outlier"]  # type: ignore[attr-defined]
    assert [(i["trade_id"], i["price"], i["quantity"]) for i in sizes] == [
        (huge, "26400000", "2640000"),
        (both, "1000000", "10000"),
    ]
    flagged = [(i["kind"], i["trade_id"]) for i in with_quotes]  # type: ignore[attr-defined]
    assert ("value_outlier", huge) in flagged
    assert ("price_outlier", both) in flagged
    assert ("value_outlier", both) not in flagged


def wrong_price_trade(api: TestClient) -> str:
    trades = api.get("/trades", headers=WEB).json()
    return str(next(t["id"] for t in trades if t["unit_price"].startswith("100")))


def test_a_checked_trade_leaves_the_price_alert_until_unchecked(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    wrong = wrong_price_trade(api)

    checked = api.post(f"/trades/{wrong}/checked", headers=WEB)

    assert checked.status_code == 204, checked.text
    assert issues(api, "quotes=true")["items"] == []
    [row] = [t for t in api.get("/trades", headers=WEB).json() if t["id"] == wrong]
    assert row["checked_at"] is not None
    assert api.delete(f"/trades/{wrong}/checked", headers=WEB).status_code == 204
    assert [i["trade_id"] for i in issues(api, "quotes=true")["items"]] == [wrong]  # type: ignore[union-attr]


def test_editing_a_checked_trade_brings_the_alert_back(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    wrong = wrong_price_trade(api)
    assert api.post(f"/trades/{wrong}/checked", headers=WEB).status_code == 204
    body = {
        "trade_date": "2026-02-12",
        "ticker": "ITSA4",
        "side": "buy",
        "quantity": "10",
        "unit_price": "200.00",
        "fees": "0",
        "currency": "BRL",
    }

    assert api.put(f"/trades/{wrong}", json=body, headers=WEB).status_code == 200

    assert [i["trade_id"] for i in issues(api, "quotes=true")["items"]] == [wrong]  # type: ignore[union-attr]


def test_a_checked_huge_trade_leaves_only_its_own_value_alert(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    for day in ("2026-01-13", "2026-01-14", "2026-01-15"):
        add_trade(api, day, "ITSA4", "100", "10.00")
    huge = add_trade(api, "2020-03-18", "PETR4", "2640000", "10.00")
    other = add_trade(api, "2026-01-16", "VALE3", "10000", "100.00")

    assert api.post(f"/trades/{huge}/checked", headers=WEB).status_code == 204

    sizes = [i["trade_id"] for i in issues(api)["items"] if i["kind"] == "value_outlier"]  # type: ignore[union-attr,index]
    assert sizes == [other]


def test_another_person_cannot_check_my_trade(api: TestClient, history: FakeHistory) -> None:
    login(api, "ana@example.com")
    wrong = wrong_price_trade(api)
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert api.post(f"/trades/{wrong}/checked", headers=WEB).status_code == 404
    assert api.delete(f"/trades/{wrong}/checked", headers=WEB).status_code == 404

    login(api, "carla@example.com")
    assert api.post("/trades/not-an-id/checked", headers=WEB).status_code == 404
    assert api.post(f"/trades/{wrong}/checked").status_code == 403


def test_checking_a_trade_of_another_portfolio_is_not_found(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    wrong = wrong_price_trade(api)
    created = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB)
    assert created.status_code == 201, created.text
    other = created.json()["id"]

    response = api.post(
        f"/trades/{wrong}/checked", headers={**WEB, "x-carteira-portfolio": str(other)}
    )

    assert response.status_code == 404


def test_a_change_outside_the_edit_form_also_brings_the_alert_back(
    api: TestClient, history: FakeHistory
) -> None:
    # Nota de corretagem, data do pregão de outra fonte ou troca de código mudam a linha sem
    # passar pela edição: a confirmação só vale para a versão conferida.
    login(api)
    wrong = wrong_price_trade(api)
    assert api.post(f"/trades/{wrong}/checked", headers=WEB).status_code == 204
    alias = api.put("/assets/aliases", json={"old": "ITSA4", "new": "ITSX4"}, headers=WEB)
    assert alias.status_code == 200, alias.text

    assert [i["trade_id"] for i in issues(api, "quotes=true")["items"]] == [wrong]  # type: ignore[union-attr]
    [row] = [t for t in api.get("/trades", headers=WEB).json() if t["id"] == wrong]
    assert row["checked_at"] is None
