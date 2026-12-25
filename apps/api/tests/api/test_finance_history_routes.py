"""Gasto por categoria mês a mês e calendário do mês (Finanças): somas, isolamento."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient, currency: str = "BRL") -> str:
    body = {
        "name": f"Conta {currency}",
        "institution": "inter",
        "opening_date": "2026-01-01",
        "currency": currency,
    }
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def add(api: TestClient, account_id: str, day: str, amount: str, category: str | None) -> None:
    body = {"account_id": account_id, "posted_on": day, "amount": amount, "description": "X"}
    tx = api.post("/finance/transactions", json=body, headers=WEB).json()["id"]
    if category:
        api.patch(f"/finance/transactions/{tx}", json={"category_id": category}, headers=WEB)


def test_spending_by_category_month_by_month_with_refunds_and_average(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    dollars = account(api, "USD")
    names = categories(api)
    market, fun = names["Mercado"], names["Lazer"]
    add(api, bank, "2026-10-05", "-400.00", market)
    add(api, bank, "2026-11-05", "-600.00", market)
    add(api, bank, "2026-11-06", "100.00", market)  # estorno
    add(api, bank, "2026-11-07", "-50.00", fun)
    add(api, bank, "2026-11-08", "-30.00", None)  # sem categoria
    add(api, bank, "2026-11-09", "5000.00", names["Salário"])  # receita fica de fora
    add(api, dollars, "2026-11-10", "-999.00", market)  # dólar fica de fora

    body = api.get("/finance/spending-history", params={"month": "2026-11"}, headers=WEB).json()

    assert len(body["months"]) == 12
    assert (body["months"][0], body["months"][-1]) == ("2025-12", "2026-11")
    rows = {r["category_id"]: r for r in body["rows"]}
    assert [r["category_id"] for r in body["rows"]] == [market, fun, None]
    assert rows[market]["values"][-2:] == ["400.00", "500.00"]
    assert (rows[market]["total"], rows[market]["average"]) == ("900.00", "450.00")
    assert rows[None]["values"][-1] == "30.00"


def test_the_calendar_brings_income_and_spending_per_day(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    names = categories(api)
    add(api, bank, "2026-11-05", "-40.00", names["Mercado"])
    add(api, bank, "2026-11-05", "-10.00", None)
    add(api, bank, "2026-11-10", "3000.00", names["Salário"])
    add(api, bank, "2026-12-01", "-99.00", None)  # outro mês

    days = api.get("/finance/days", params={"month": "2026-11"}, headers=WEB).json()

    assert days == [
        {"day": "2026-11-05", "income": "0.00", "expense": "50.00"},
        {"day": "2026-11-10", "income": "3000.00", "expense": "0.00"},
    ]


def test_another_person_sees_nothing(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    bank = account(api)
    add(api, bank, "2026-11-05", "-40.00", categories(api)["Mercado"])
    sign_up(api, "bia@example.com")
    account(api)

    history = api.get("/finance/spending-history", params={"month": "2026-11"}, headers=WEB)
    days = api.get("/finance/days", params={"month": "2026-11"}, headers=WEB)

    assert history.json()["rows"] == []
    assert days.json() == []
    trends = api.get("/finance/trends", params={"month": "2026-11"}, headers=WEB).json()
    assert (trends["month"]["rows"], trends["year"]["rows"]) == ([], [])
    assert (trends["lifestyle"], trends["rhythm"]) == (None, None)


def test_months_outside_the_calendar_are_refused(api: TestClient) -> None:
    sign_up(api)

    for path in ("/finance/spending-history", "/finance/days", "/finance/trends"):
        assert api.get(path, params={"month": "9999-12"}, headers=WEB).status_code == 422


def test_the_average_leaves_the_current_month_out(api: TestClient) -> None:
    from datetime import date  # noqa: PLC0415

    from carteira.api.deps import today  # noqa: PLC0415

    sign_up(api)
    bank = account(api)
    market = categories(api)["Mercado"]
    add(api, bank, "2026-10-05", "-400.00", market)
    add(api, bank, "2026-11-02", "-10.00", market)  # mês em curso
    api.app.dependency_overrides[today] = lambda: date(2026, 11, 3)  # type: ignore[attr-defined]
    try:
        body = api.get("/finance/spending-history", params={"month": "2026-11"}, headers=WEB).json()
    finally:
        api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]

    assert (body["rows"][0]["total"], body["rows"][0]["average"]) == ("410.00", "400.00")


def test_what_was_paid_for_others_stays_out_of_the_calendar_and_history(
    api: TestClient,
) -> None:
    # Decisão D1: "Para terceiros" não é gasto da pessoa (o cartão "Te devem" mostra).
    sign_up(api)
    bank = account(api)
    names = categories(api)
    owed = names["Para terceiros (a receber)"]
    add(api, bank, "2026-11-05", "-40.00", names["Mercado"])
    add(api, bank, "2026-11-05", "-200.00", owed)
    add(api, bank, "2026-11-06", "-80.00", owed)

    days = api.get("/finance/days", params={"month": "2026-11"}, headers=WEB).json()
    body = api.get("/finance/spending-history", params={"month": "2026-11"}, headers=WEB).json()

    assert days == [{"day": "2026-11-05", "income": "0.00", "expense": "40.00"}]
    assert [r["category_id"] for r in body["rows"]] == [names["Mercado"]]


def test_trends_compare_with_last_year_and_leave_out_other_money(api: TestClient) -> None:
    from datetime import date  # noqa: PLC0415

    from carteira.api.deps import today  # noqa: PLC0415

    sign_up(api)
    bank = account(api)
    names = categories(api)
    market, pay = names["Mercado"], names["Salário"]
    for month in ("2025-08", "2025-09", "2025-10"):
        add(api, bank, f"{month}-05", "5000.00", pay)
        add(api, bank, f"{month}-10", "-4000.00", market)
    for month in ("2026-08", "2026-09", "2026-10"):
        add(api, bank, f"{month}-05", "6000.00", pay)
        add(api, bank, f"{month}-10", "-4900.00", market)
    add(api, bank, "2026-11-03", "-100.00", market)
    add(api, bank, "2025-11-03", "-60.00", market)
    add(api, bank, "2025-11-04", "-999.00", market)  # depois do mesmo dia
    add(api, bank, "2026-11-02", "-500.00", names["Para terceiros (a receber)"])
    add(api, account(api, "USD"), "2026-11-02", "-70.00", market)
    api.app.dependency_overrides[today] = lambda: date(2026, 11, 3)  # type: ignore[attr-defined]
    try:
        body = api.get("/finance/trends", params={"month": "2026-11"}, headers=WEB).json()
        ahead = api.get("/finance/trends", params={"month": "2027-03"}, headers=WEB).json()
    finally:
        api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]

    assert ahead == body  # mês que ainda não começou: vale o mês em curso
    assert body["lifestyle"] == {
        "months": 3,
        "first": "2026-08",
        "last": "2026-10",
        "income_before": "5000.00",
        "income_now": "6000.00",
        "expense_before": "4000.00",
        "expense_now": "4900.00",
        "verdict": "absorbed",
    }
    assert (body["month"]["end"], body["month"]["before_end"]) == ("2026-11-03", "2025-11-03")
    assert body["month"]["rows"] == [
        {"kind": "expense", "category_id": market, "now": "100.00", "before": "60.00"}
    ]
    assert body["year"]["start"] == "2026-01-01"
    # 3 meses de R$ 4.900 no dia 10, em 12 meses fechados desde novembro de 2025.
    assert body["rhythm"]["days"][9] == "1225.00"


def import_ofx(api: TestClient, account_id: str, *days: str) -> None:
    body = "".join(
        f"<STMTTRN><DTPOSTED>{day}<TRNAMT>-10,00<FITID>F{day}<MEMO>Compra</STMTTRN>" for day in days
    )
    head = "<OFX><STMTRS><CURDEF>BRL<BANKTRANLIST>"
    content = f"{head}{body}</BANKTRANLIST></STMTRS></OFX>".encode()
    response = api.post(
        "/finance/imports",
        data={"account_id": account_id},
        files={"file": ("extrato.ofx", content, "application/octet-stream")},
        headers=WEB,
    )
    assert response.status_code == 201, response.text


def test_a_month_with_half_a_statement_is_marked_without_changing_the_numbers(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    typed = account(api, "USD")
    import_ofx(api, bank, "20261002", "20261030", "20261103")
    add(api, typed, "2026-10-20", "-5.00", None)  # conta toda digitada: sem extrato a cobrar

    def summary(month: str) -> dict[str, object]:
        response = api.get("/finance/summary", params={"month": month}, headers=WEB)
        assert response.status_code == 200, response.text
        return response.json()  # type: ignore[no-any-return]

    november = summary("2026-11")
    assert november["incomplete"] == [{"month": "2026-11", "accounts": ["Conta BRL"]}]
    assert summary("2026-10")["incomplete"] == []
    closed = {(f["month"], f["currency"]): f["expense"] for f in november["closed"]}  # type: ignore[attr-defined]
    assert closed["2026-10", "BRL"] == "20.00"

    body = {
        "name": "Conta BRL",
        "institution": "inter",
        "opening_date": "2026-01-01",
        "archived": True,
    }
    archived = api.put(f"/finance/accounts/{bank}", json=body, headers=WEB)
    assert archived.is_success, archived.text
    assert summary("2026-11")["incomplete"] == []

    sign_up(api, "bia@example.com")
    assert summary("2026-11")["incomplete"] == []
