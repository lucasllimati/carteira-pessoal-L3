"""`GET /portfolio/issues`: a central de inconsistências da carteira em uso."""

import io
from collections.abc import Iterator, Mapping
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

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

    assert issues(api, "quotes=true") == {"items": [], "prices_checked": True, "confirmed": 0}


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


def _huge_trade(api: TestClient) -> str:
    for day in ("2026-01-13", "2026-01-14", "2026-01-15"):
        add_trade(api, day, "ITSA4", "100", "10.00")
    return add_trade(api, "2020-03-18", "PETR4", "2640000", "10.00")


def _confirm(
    api: TestClient, item: dict[str, object], headers: dict[str, str] | None = None
) -> int:
    body = {"kind": item["kind"], "ref_id": item["trade_id"], "fingerprint": item["fingerprint"]}
    return api.post("/portfolio/issues/confirm", json=body, headers=headers or WEB).status_code


def _values(api: TestClient) -> list[dict[str, object]]:
    items = issues(api)["items"]
    return [i for i in items if i["kind"] == "value_outlier"]  # type: ignore[index,union-attr]


def test_a_confirmed_value_goes_away_until_the_trade_changes(api: TestClient) -> None:
    """A pessoa conferiu na nota: o valor está certo. O aviso some; editar a negociação
    (outra quantidade) muda a impressão e ele volta."""
    login(api)
    huge = _huge_trade(api)
    (item,) = _values(api)
    assert item["trade_id"] == huge
    assert item["fingerprint"]

    assert _confirm(api, item) == 204
    assert _values(api) == []
    assert issues(api)["confirmed"] == 1

    body = {
        "trade_date": "2020-03-18",
        "ticker": "PETR4",
        "side": "buy",
        "quantity": "2640001",
        "unit_price": "10.00",
        "fees": "0",
        "currency": "BRL",
    }
    edited = api.put(f"/trades/{huge}", json=body, headers=WEB)
    assert edited.status_code == 200, edited.text
    assert [i["trade_id"] for i in _values(api)] == [huge]


def test_undoing_the_confirmations_brings_the_alerts_back(api: TestClient) -> None:
    login(api)
    _huge_trade(api)
    (item,) = _values(api)
    _confirm(api, item)

    response = api.delete("/portfolio/issues/confirmations", headers=WEB)

    assert response.status_code == 204
    assert len(_values(api)) == 1
    assert issues(api)["confirmed"] == 0


def test_nobody_confirms_an_alert_of_another_person(api: TestClient) -> None:
    login(api)
    _huge_trade(api)
    (item,) = _values(api)
    login(api, "bia@example.com")

    assert _confirm(api, item) == 404


def test_another_portfolio_never_confirms_my_alert(api: TestClient) -> None:
    login(api)
    _huge_trade(api)
    (item,) = _values(api)
    created = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB)
    assert created.status_code == 201, created.text
    other = {**WEB, "x-carteira-portfolio": str(created.json()["id"])}

    assert _confirm(api, item, other) == 404
    assert len(_values(api)) == 1


def test_the_new_routes_need_login_and_the_web_header(api: TestClient) -> None:
    body = {"kind": "value_outlier", "ref_id": "00000000-0000-0000-0000-000000000001"}
    body["fingerprint"] = "value_outlier|PETR4"
    assert api.post("/portfolio/issues/confirm", json=body, headers=WEB).status_code == 401
    assert api.delete("/portfolio/issues/confirmations", headers=WEB).status_code == 401
    login(api)

    assert api.post("/portfolio/issues/confirm", json=body).status_code == 403
    assert api.delete("/portfolio/issues/confirmations").status_code == 403


def test_undoing_never_touches_another_person(api: TestClient) -> None:
    login(api)
    _huge_trade(api)
    (item,) = _values(api)
    assert _confirm(api, item) == 204
    ana = dict(api.cookies)

    login(api, "bia@example.com")
    assert api.delete("/portfolio/issues/confirmations", headers=WEB).status_code == 204

    api.cookies.clear()
    for name, value in ana.items():
        api.cookies.set(name, value)
    assert _values(api) == []
    assert issues(api)["confirmed"] == 1


def test_undoing_in_another_portfolio_keeps_the_main_one(api: TestClient) -> None:
    login(api)
    _huge_trade(api)
    (item,) = _values(api)
    assert _confirm(api, item) == 204
    created = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB)
    assert created.status_code == 201, created.text
    other = {**WEB, "x-carteira-portfolio": str(created.json()["id"])}

    assert api.delete("/portfolio/issues/confirmations", headers=other).status_code == 204
    assert _values(api) == []
    assert issues(api)["confirmed"] == 1


def test_a_fingerprint_of_another_kind_is_refused(api: TestClient) -> None:
    login(api)
    _huge_trade(api)
    (item,) = _values(api)

    assert _confirm(api, {**item, "fingerprint": "price_outlier|PETR4"}) == 404
    assert _confirm(api, {**item, "kind": "cost_pending"}) == 422


def test_the_export_carries_the_confirmations(api: TestClient) -> None:
    login(api)
    _huge_trade(api)
    (item,) = _values(api)
    _confirm(api, item)

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert [(c["kind"], c["ref_id"]) for c in exported["issue_confirmations"]] == [
        ("value_outlier", item["trade_id"])
    ]


LOAN = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "12/01/2026;PETR4;compra;50;30,00;0;BRL",
        "10/02/2026;PETR4;venda;50;35,00;0;BRL",
        "20/03/2026;PETR4;compra;50;35,00;0;BRL",
    ]
).encode()


def round_trip(api: TestClient) -> dict[str, str]:
    body = issues(api)
    [found] = [i for i in body["items"] if i["kind"] == "round_trip"]  # type: ignore[attr-defined]
    return found  # type: ignore[no-any-return]


def with_loan(api: TestClient) -> dict[str, str]:
    login(api)
    sent = api.post("/imports", files={"file": ("e.csv", LOAN, "text/csv")}, headers=WEB)
    assert sent.status_code == 201, sent.text
    return round_trip(api)


def petr(api: TestClient) -> list[tuple[str, str]]:
    return sorted(
        (t["trade_date"], t["side"])
        for t in api.get("/trades", headers=WEB).json()
        if t["ticker"] == "PETR4"
    )


def test_a_loan_leaves_with_both_trades_and_does_not_come_back(
    api: TestClient, history: FakeHistory
) -> None:
    found = with_loan(api)
    assert (found["trade_date"], found["back_on"], found["quantity"], found["price"]) == (
        "2026-02-10",
        "2026-03-20",
        "50",
        "35",
    )
    assert len(petr(api)) == 3  # nada muda sem a pessoa

    body = {"sale_id": found["trade_id"], "purchase_id": found["other_id"]}
    assert api.post("/trades/loan", json=body).status_code == 403
    assert api.post("/trades/loan", json=body, headers=WEB).status_code == 204
    assert petr(api) == [("2026-01-12", "buy")]

    api.post("/imports", files={"file": ("e2.csv", LOAN + b"\n", "text/csv")}, headers=WEB)
    assert petr(api) == [("2026-01-12", "buy")]


def test_a_real_sale_and_purchase_is_confirmed_once(api: TestClient, history: FakeHistory) -> None:
    found = with_loan(api)
    body = {
        "kind": "round_trip",
        "ref_id": found["trade_id"],
        "fingerprint": found["fingerprint"],
    }
    assert api.post("/portfolio/issues/confirm", json=body, headers=WEB).status_code == 204
    after = issues(api)
    assert all(i["kind"] != "round_trip" for i in after["items"])  # type: ignore[attr-defined]
    assert after["confirmed"] == 1
    assert len(petr(api)) == 3


def test_only_the_owner_drops_a_loan_and_only_a_matching_pair(
    api: TestClient, history: FakeHistory
) -> None:
    found = with_loan(api)
    first = next(
        t["id"]
        for t in api.get("/trades", headers=WEB).json()
        if t["trade_date"] == "2026-01-12" and t["ticker"] == "PETR4"
    )
    wrong = {"sale_id": found["trade_id"], "purchase_id": first}
    assert api.post("/trades/loan", json=wrong, headers=WEB).status_code == 422
    assert len(petr(api)) == 3
    login(api, "bia@example.com")
    body = {"sale_id": found["trade_id"], "purchase_id": found["other_id"]}
    assert api.post("/trades/loan", json=body, headers=WEB).status_code == 404


LIQ = "Transferência - Liquidação"
HEADER = ["Entrada/Saída", "Data", "Movimentação", "Produto", "Quantidade", "Preço unitário"]
BUY = ["Credito", "12/01/2026", LIQ, "PETR4 - PETROBRAS", 50, 30, 1500]
OUT = ["Debito", "10/02/2026", LIQ, "PETR4 - PETROBRAS", 50, "-", "-"]
BACK = ["Credito", "20/03/2026", LIQ, "PETR4 - PETROBRAS", 50, 35, 1750]


def send_statement(api: TestClient, *rows: list[object]) -> dict[str, object]:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in ([*HEADER, "Valor da Operação"], *rows):
        sheet.append(row)
    content = io.BytesIO()
    book.save(content)
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    file = ("movimentacao.xlsx", content.getvalue(), kind)
    response = api.post("/imports", files={"file": file}, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def loan_return(api: TestClient) -> list[dict[str, str]]:
    items = issues(api)["items"]
    return [i for i in items if i["kind"] == "loan_return"]  # type: ignore[attr-defined]


def test_a_loan_that_left_in_one_file_and_came_back_in_another_is_asked(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    first = send_statement(api, BUY, OUT)
    assert any("empréstimo" in note for note in first["notes"])  # type: ignore[attr-defined]
    assert loan_return(api) == []
    send_statement(api, BACK)

    [found] = loan_return(api)
    assert (found["out_on"], found["trade_date"]) == ("2026-02-10", "2026-03-20")
    asked = api.post("/account/export", json={"password": PASSWORD}, headers=WEB)
    exported = asked.json()["loan_exits"]
    assert [(e["exit_date"], e["ticker"]) for e in exported] == [("2026-02-10", "PETR4")]

    body = {"purchase_id": found["trade_id"]}
    assert api.post("/trades/loan", json=body, headers=WEB).status_code == 204
    assert petr(api) == [("2026-01-12", "buy")]
    send_statement(api, BACK, BACK)  # reenviado: a volta excluída não reaparece sozinha
    assert ("2026-01-12", "buy") in petr(api)


def test_a_real_purchase_after_a_loan_is_confirmed_and_undoing_the_file_forgets_the_exit(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    first = send_statement(api, BUY, OUT)
    send_statement(api, BACK)
    [found] = loan_return(api)
    body = {
        "kind": "loan_return",
        "ref_id": found["trade_id"],
        "fingerprint": found["fingerprint"],
    }
    assert api.post("/portfolio/issues/confirm", json=body, headers=WEB).status_code == 204
    assert loan_return(api) == []
    api.delete("/portfolio/issues/confirmations", headers=WEB)
    assert len(loan_return(api)) == 1
    assert api.delete(f"/imports/{first['import_id']}", headers=WEB).status_code in {200, 204}
    assert loan_return(api) == []


def test_a_lone_purchase_without_an_exit_is_not_a_loan(
    api: TestClient, history: FakeHistory
) -> None:
    login(api)
    send_statement(api, BACK)
    [purchase] = [t for t in api.get("/trades", headers=WEB).json() if t["ticker"] == "PETR4"]
    body = {"purchase_id": purchase["id"]}
    assert api.post("/trades/loan", json=body, headers=WEB).status_code == 422
    login(api, "bia@example.com")
    assert api.post("/trades/loan", json=body, headers=WEB).status_code == 404
    assert loan_return(api) == []
