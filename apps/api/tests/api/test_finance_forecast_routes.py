"""Previsão de gastos (Finanças F3b): cadastro, projeção de 12 meses, realizado e isolamento."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient, **extra: object) -> str:
    body = {"name": "Conta Inter", "institution": "inter", "opening_date": "2026-01-01", **extra}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def spend(
    api: TestClient, account_id: str, day: str, amount: str, *, text: str, category: str
) -> None:
    body = {"account_id": account_id, "posted_on": day, "amount": amount, "description": text}
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    url = f"/finance/transactions/{response.json()['id']}"
    assert api.patch(url, json={"category_id": category}, headers=WEB).status_code == 204


def forecast(api: TestClient, **body: object) -> dict[str, object]:
    response = api.post("/finance/forecasts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def projection(api: TestClient, month: str) -> dict[str, list[dict[str, object]]]:
    response = api.get("/finance/forecast", params={"month": month}, headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_a_forecast_is_listed_with_its_next_month(api: TestClient) -> None:
    sign_up(api)
    account(api)
    car = categories(api)["Transporte"]

    created = forecast(
        api, name="IPVA", category_id=car, amount="1500.00", start="2020-01", every_months=12
    )

    assert api.get("/finance/forecasts", headers=WEB).json() == [created]
    assert (created["name"], created["amount"], created["every_months"]) == ("IPVA", "1500.00", 12)
    assert str(created["next"]).endswith("-01")


def test_the_projection_has_twelve_months_with_forecasts_installments_and_budget(
    api: TestClient,
) -> None:
    sign_up(api)
    account(api)
    card = account(
        api, name="Cartão", institution="nubank", kind="credit_card", closing_day=1, due_day=8
    )
    names = categories(api)
    home, school = names["Moradia"], names["Educação"]
    forecast(api, name="Gás", category_id=home, amount="120.00", start="2026-12", every_months=2)
    forecast(api, name="Matrícula", category_id=school, amount="800.00", start="2027-02")
    spend(api, card, "2026-11-10", "-300.00", text="LOJA X PARCELA 1/3", category=names["Compras"])
    api.put(f"/finance/budgets/{home}", json={"amount": "2000.00"}, headers=WEB)

    months = projection(api, "2026-12")["months"]

    assert len(months) == 12
    by = {m["month"]: m for m in months}
    assert (by["2026-12"]["forecast"], by["2026-12"]["installments"]) == ("120.00", "300.00")
    assert (by["2027-01"]["forecast"], by["2027-01"]["installments"]) == ("0.00", "300.00")
    assert by["2027-02"]["forecast"] == "920.00"
    assert by["2027-03"]["installments"] == "0.00"
    assert all(m["budget"] == "2000.00" for m in months)
    shopping = [
        c
        for c in by["2026-12"]["categories"]  # type: ignore[attr-defined]
        if c["category_id"] == names["Compras"]
    ]
    assert shopping == [
        {
            "category_id": names["Compras"],
            "forecast": "0.00",
            "installments": "300.00",
            "recurring": "0.00",
        }
    ]


def test_budgeted_is_the_planned_spending_of_the_categories_with_a_budget(
    api: TestClient,
) -> None:
    sign_up(api)
    account(api)
    card = account(
        api, name="Cartão", institution="nubank", kind="credit_card", closing_day=1, due_day=8
    )
    names = categories(api)
    home, school, shop = names["Moradia"], names["Educação"], names["Compras"]
    forecast(api, name="Gás", category_id=home, amount="120.00", start="2026-12", every_months=1)
    forecast(api, name="Escola", category_id=school, amount="800.00", start="2026-12")
    spend(api, card, "2026-11-10", "-300.00", text="LOJA X PARCELA 1/3", category=shop)
    api.put(f"/finance/budgets/{home}", json={"amount": "2000.00"}, headers=WEB)
    # Orçamento só de fevereiro para a Educação, sem nada previsto lá: soma ao orçamento,
    # não ao previsto.
    put = api.put(
        f"/finance/budgets/{school}", json={"amount": "500.00", "month": "2027-02"}, headers=WEB
    )
    assert put.status_code == 204

    by = {m["month"]: m for m in projection(api, "2026-12")["months"]}

    # dez/26: previsto 120 (Moradia) + 800 (Educação) + parcela 300 (Compras); só a Moradia tem
    # orçamento, então só ela conta contra os R$ 2.000,00.
    assert by["2026-12"]["budgeted"] == "120.00"
    assert by["2026-12"]["budget"] == "2000.00"
    assert by["2027-01"]["budgeted"] == "120.00"
    assert by["2027-02"]["budget"] == "2500.00"
    assert by["2027-02"]["budgeted"] == "120.00"


def test_installments_and_recurring_of_a_category_with_a_budget_count(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    card = account(
        api, name="Cartão", institution="nubank", kind="credit_card", closing_day=1, due_day=8
    )
    names = categories(api)
    home, shop, school = names["Moradia"], names["Compras"], names["Educação"]
    spend(api, card, "2026-11-10", "-300.00", text="LOJA X PARCELA 1/3", category=shop)
    rent = {
        "description": "Aluguel",
        "account_id": bank,
        "category_id": home,
        "amount": "-1500.00",
        "day": 5,
        "every_months": 1,
        "start": "2026-10",
    }
    assert api.post("/finance/recurring", json=rent, headers=WEB).status_code == 201
    # Previsto do aluguel (dentro de 30%) é coberto pelo recorrente: não conta em dobro.
    forecast(
        api, name="Aluguel", category_id=home, amount="1450.00", start="2026-12", every_months=1
    )
    # Sem orçamento: fica fora de `budgeted`, mas conta no total.
    forecast(
        api, name="Escola", category_id=school, amount="800.00", start="2026-12", every_months=1
    )
    api.put(f"/finance/budgets/{home}", json={"amount": "2000.00"}, headers=WEB)
    api.put(f"/finance/budgets/{shop}", json={"amount": "1000.00"}, headers=WEB)

    by = {m["month"]: m for m in projection(api, "2026-12")["months"]}

    # dez/26: recorrente 1.500 (Moradia) + parcela 300 (Compras); a Educação não tem orçamento.
    assert (by["2026-12"]["budget"], by["2026-12"]["budgeted"]) == ("3000.00", "1800.00")
    # mar/27: acabaram as parcelas; só resta o recorrente.
    assert (by["2027-03"]["budget"], by["2027-03"]["budgeted"]) == ("3000.00", "1500.00")


def test_a_category_with_a_budget_only_in_one_month_counts_only_there(api: TestClient) -> None:
    sign_up(api)
    account(api)
    school = categories(api)["Educação"]
    forecast(
        api, name="Escola", category_id=school, amount="800.00", start="2026-12", every_months=1
    )
    api.put(
        f"/finance/budgets/{school}", json={"amount": "500.00", "month": "2027-02"}, headers=WEB
    )

    by = {m["month"]: m for m in projection(api, "2026-12")["months"]}

    assert (by["2027-01"]["budget"], by["2027-01"]["budgeted"]) == ("0.00", "0.00")
    assert (by["2027-02"]["budget"], by["2027-02"]["budgeted"]) == ("500.00", "800.00")


def test_a_spending_close_to_the_forecast_realizes_it(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    home = categories(api)["Moradia"]
    gas = forecast(
        api, name="Gás", category_id=home, amount="120.00", start="2026-12", every_months=1
    )
    rent = forecast(
        api, name="Aluguel", category_id=home, amount="2000.00", start="2026-12", every_months=1
    )
    spend(api, bank, "2026-12-03", "-131.50", text="COMPANHIA DE GAS", category=home)

    found = {o["forecast_id"]: o for o in projection(api, "2026-12")["occurrences"]}

    assert found[gas["id"]]["realized"] == "131.50"
    assert found[rent["id"]]["realized"] is None


def test_editing_and_deleting_a_forecast(api: TestClient) -> None:
    sign_up(api)
    account(api)
    home = categories(api)["Moradia"]
    created = forecast(
        api, name="Gás", category_id=home, amount="120.00", start="2026-12", every_months=2
    )
    body = {
        "name": "Gás",
        "category_id": home,
        "amount": "140.00",
        "start": "2026-12",
        "every_months": 2,
        "end": "2027-06",
    }

    updated = api.put(f"/finance/forecasts/{created['id']}", json=body, headers=WEB)
    deleted = api.delete(f"/finance/forecasts/{created['id']}", headers=WEB)

    assert updated.status_code == 200
    assert (updated.json()["amount"], updated.json()["end"]) == ("140.00", "2027-06")
    assert deleted.status_code == 204
    assert api.get("/finance/forecasts", headers=WEB).json() == []


def test_bad_forecasts_are_refused(api: TestClient) -> None:
    sign_up(api)
    account(api)
    names = categories(api)
    base = {"name": "Gás", "category_id": names["Moradia"], "amount": "120.00", "start": "2026-12"}

    def status(**change: object) -> int:
        return api.post("/finance/forecasts", json={**base, **change}, headers=WEB).status_code

    assert status(category_id=names["Salário"]) == 422
    assert status(amount="0") == 422
    assert status(amount="1.001") == 422
    assert status(every_months=61) == 422
    assert status(every_months=1, end="2026-11") == 422
    assert status(name="   ") == 422
    assert status(start="1900-01") == 422
    too_far = api.get("/finance/forecast", params={"month": "9999-12"}, headers=WEB)
    assert too_far.status_code == 422


def test_deleting_the_category_moves_the_forecast_to_the_fallback(api: TestClient) -> None:
    sign_up(api)
    account(api)
    new = {"kind": "expense", "name": "Academia"}
    gym = api.post("/finance/categories", json=new, headers=WEB).json()["id"]
    forecast(api, name="Academia", category_id=gym, amount="90.00", start="2026-12", every_months=1)

    assert api.delete(f"/finance/categories/{gym}", headers=WEB).status_code == 204

    [moved] = api.get("/finance/forecasts", headers=WEB).json()
    assert moved["category_id"] == categories(api)["Outros"]


def test_another_person_cannot_see_or_touch_my_forecasts(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    account(api)
    ana_home = categories(api)["Moradia"]
    created = forecast(
        api, name="Aluguel", category_id=ana_home, amount="2000.00", start="2026-12", every_months=1
    )
    sign_up(api, "bia@example.com")
    account(api)
    body = {
        "name": "X",
        "category_id": categories(api)["Moradia"],
        "amount": "1.00",
        "start": "2026-12",
    }
    url = f"/finance/forecasts/{created['id']}"

    assert api.put(url, json=body, headers=WEB).status_code == 404
    assert api.delete(url, headers=WEB).status_code == 404
    with_ana_category = {**body, "category_id": ana_home}
    assert api.post("/finance/forecasts", json=with_ana_category, headers=WEB).status_code == 404
    assert api.get("/finance/forecasts", headers=WEB).json() == []
    assert projection(api, "2026-12")["occurrences"] == []


def test_another_persons_budget_does_not_count_in_my_budgeted(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    account(api)
    ana_home = categories(api)["Moradia"]
    forecast(
        api, name="Aluguel", category_id=ana_home, amount="2000.00", start="2026-12", every_months=1
    )
    api.put(f"/finance/budgets/{ana_home}", json={"amount": "1500.00"}, headers=WEB)
    sign_up(api, "bia@example.com")
    account(api)
    forecast(
        api,
        name="Aluguel",
        category_id=categories(api)["Moradia"],
        amount="700.00",
        start="2026-12",
        every_months=1,
    )

    months = projection(api, "2026-12")["months"]

    # A Bia não tem orçamento: o da Ana não aparece nem faz o previsto dela entrar na conta.
    assert {(m["budget"], m["budgeted"]) for m in months} == {("0.00", "0.00")}

    # Com orçamento próprio, só o previsto dela conta (não os R$ 2.000,00 da Ana).
    own = categories(api)["Moradia"]
    api.put(f"/finance/budgets/{own}", json={"amount": "1000.00"}, headers=WEB)
    months = projection(api, "2026-12")["months"]
    assert {(m["budget"], m["budgeted"]) for m in months} == {("1000.00", "700.00")}


def test_the_export_carries_the_forecasts(api: TestClient) -> None:
    sign_up(api)
    account(api)
    car = categories(api)["Transporte"]
    forecast(api, name="IPVA", category_id=car, amount="1500.00", start="2027-01", every_months=12)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 57
    assert body["finance"]["forecasts"] == [
        {
            "name": "IPVA",
            "category_id": car,
            "amount": "1500.00",
            "start": "2027-01",
            "every_months": 12,
            "end": None,
            "saved": "0.00",
            "saved_for": None,
        }
    ]


def test_forecasts_need_the_web_client_header(api: TestClient) -> None:
    sign_up(api)

    assert api.get("/finance/forecasts").status_code == 403


def test_one_projection_per_person_at_a_time(api: TestClient) -> None:
    from carteira.api.report_gate import ReportBusyError, get_finance_gate  # noqa: PLC0415

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    sign_up(api)
    api.app.dependency_overrides[get_finance_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.get("/finance/forecast", params={"month": "2026-12"}, headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_finance_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429


def test_the_balance_is_projected_from_today_with_the_averages(api: TestClient) -> None:
    from datetime import date  # noqa: PLC0415

    from carteira.api.deps import today  # noqa: PLC0415

    api.app.dependency_overrides[today] = lambda: date(2026, 12, 2)  # type: ignore[attr-defined]
    try:
        sign_up(api)
        bank = account(api, opening_balance="1000.00")
        names = categories(api)
        for month in ("2026-09", "2026-10", "2026-11"):
            spend(api, bank, f"{month}-05", "5000.00", text="SALARIO", category=names["Salário"])
            spend(api, bank, f"{month}-10", "-4000.00", text="GASTOS", category=names["Moradia"])
        forecast(
            api, name="IPVA", category_id=names["Transporte"], amount="6000.00", start="2027-01"
        )

        balance = projection(api, "2026-12")["balance"]
        later = projection(api, "2027-01")["balance"]
    finally:
        api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]

    assert isinstance(balance, dict)
    assert (balance["start"], balance["income"], balance["expense"], balance["months_used"]) == (
        "4000.00",
        "5000.00",
        "4000.00",
        3,
    )
    # dez: +5000 - 4000; jan: +5000 - 6000 (o IPVA passa a média); fev: +5000 - 4000.
    assert balance["balances"][:3] == ["5000.00", "4000.00", "5000.00"]
    assert later is None


def test_the_projection_averages_the_12_closed_months(api: TestClient) -> None:
    """A mesma janela do gasto médio das outras telas: um mês de 7 meses atrás conta."""
    from datetime import date  # noqa: PLC0415

    from carteira.api.deps import today  # noqa: PLC0415

    api.app.dependency_overrides[today] = lambda: date(2026, 12, 2)  # type: ignore[attr-defined]
    try:
        sign_up(api)
        bank = account(api, opening_balance="1000.00")
        names = categories(api)
        for month in ("2026-05", "2026-11"):
            spend(api, bank, f"{month}-05", "5000.00", text="SALARIO", category=names["Salário"])
            spend(api, bank, f"{month}-10", "-4000.00", text="GASTOS", category=names["Moradia"])

        balance = projection(api, "2026-12")["balance"]
    finally:
        api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]

    assert isinstance(balance, dict)
    assert balance["months_used"] == 2
