"""Previsão e lançamentos recorrentes: o recorrente entra na projeção em coluna própria e, no
mês em que cobre uma previsão (mesma categoria, até 30% de diferença), ela deixa de contar.
Só gasto em reais de conta ativa; pulado fica de fora. Dados sintéticos."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today as today_dependency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 12, 2)


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Any:
    api.app.dependency_overrides[today_dependency] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today_dependency, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient, name: str = "Conta Inter", **extra: object) -> str:
    body = {"name": name, "institution": "inter", "opening_date": "2026-01-01", **extra}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def recurring(api: TestClient, account_id: str, **extra: Any) -> str:
    """Um recorrente mensal (dia 5, desde 2026-10); `extra` troca o que quiser."""
    body: dict[str, Any] = {
        "description": "Aluguel",
        "account_id": account_id,
        "amount": "-1500.00",
        "day": 5,
        "every_months": 1,
        "start": "2026-10",
    } | extra
    response = api.post("/finance/recurring", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def forecast(api: TestClient, **body: object) -> dict[str, Any]:
    response = api.post("/finance/forecasts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def projection(api: TestClient, month: str = "2026-12") -> dict[str, Any]:
    response = api.get("/finance/forecast", params={"month": month}, headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def totals(result: dict[str, Any]) -> list[tuple[str, str]]:
    """(previsto, recorrentes) de cada um dos 12 meses."""
    return [(m["forecast"], m["recurring"]) for m in result["months"]]


def test_recurring_expenses_have_their_own_column_by_month_and_category(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    home = categories(api)["Moradia"]
    recurring(api, bank, category_id=home)
    recurring(api, bank, description="Internet", amount="-100.00")

    result = projection(api)

    assert len(result["months"]) == 12
    assert all(
        (m["forecast"], m["installments"], m["recurring"]) == ("0.00", "0.00", "1600.00")
        for m in result["months"]
    )
    by_category = {c["category_id"]: c for c in result["months"][0]["categories"]}
    assert by_category[home] == {
        "category_id": home,
        "forecast": "0.00",
        "installments": "0.00",
        "recurring": "1500.00",
    }
    assert by_category[None]["recurring"] == "100.00"


def test_a_forecast_the_recurring_covers_is_left_out_and_says_who_covers_it(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    home = categories(api)["Moradia"]
    recurring(api, bank, category_id=home, end="2027-02")
    rent = forecast(
        api,
        name="Aluguel previsto",
        category_id=home,
        amount="1450.00",
        start="2026-12",
        every_months=1,
    )

    result = projection(api)

    # Dezembro a fevereiro: só o recorrente conta; de março em diante, sem ele, a previsão volta.
    assert totals(result)[:4] == [
        ("0.00", "1500.00"),
        ("0.00", "1500.00"),
        ("0.00", "1500.00"),
        ("1450.00", "0.00"),
    ]
    [occurrence] = result["occurrences"]
    assert occurrence["forecast_id"] == rent["id"]
    assert (occurrence["covered_by"], occurrence["realized"]) == ("Aluguel", None)


def test_other_category_far_amount_or_no_category_does_not_cover(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    names = categories(api)
    # 1.000 previsto contra 1.500 recorrente: 50% de diferença.
    recurring(api, bank, category_id=names["Moradia"])
    # Mesmo valor, mas o recorrente não tem categoria.
    recurring(api, bank, description="Mensalidade", amount="-800.00")
    forecast(api, name="Casa", category_id=names["Moradia"], amount="1000.00", start="2026-12")
    forecast(api, name="Escola", category_id=names["Educação"], amount="800.00", start="2026-12")

    result = projection(api)

    assert totals(result)[0] == ("1800.00", "2300.00")
    assert [o["covered_by"] for o in result["occurrences"]] == [None, None]


def test_a_skipped_month_leaves_the_recurring_out_and_the_forecast_counts_again(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    home = categories(api)["Moradia"]
    rent = recurring(api, bank, category_id=home)
    forecast(
        api,
        name="Aluguel previsto",
        category_id=home,
        amount="1450.00",
        start="2026-12",
        every_months=1,
    )
    skipped = api.post(f"/finance/recurring/{rent}/skip", json={"month": "2026-12"}, headers=WEB)
    assert skipped.status_code == 204, skipped.text

    result = projection(api)

    assert totals(result)[:2] == [("1450.00", "0.00"), ("0.00", "1500.00")]
    assert result["occurrences"][0]["covered_by"] is None


def test_only_expenses_in_reais_on_active_accounts_count_or_cover(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    dollars = account(api, "Conta dólar", currency="USD")
    old = account(api, "Conta velha")
    home = categories(api)["Moradia"]
    # Uma previsão "tentadora" para cada recorrente que não pode contar: mesma categoria e valor.
    for name, amount in (("Bônus", "5000.00"), ("Streaming", "50.00"), ("Apólice", "300.00")):
        forecast(api, name=name, category_id=home, amount=amount, start="2026-12", every_months=1)
    recurring(api, bank, description="Salário", amount="5000.00", category_id=home)
    recurring(api, dollars, description="Assinatura", amount="-50.00", category_id=home)
    recurring(api, old, description="Seguro", amount="-300.00", category_id=home)
    archived = api.put(
        f"/finance/accounts/{old}",
        json={
            "name": "Conta velha",
            "institution": "inter",
            "opening_date": "2026-01-01",
            "archived": True,
        },
        headers=WEB,
    )
    assert archived.status_code == 204, archived.text

    result = projection(api)
    assert totals(result) == [("5350.00", "0.00")] * 12
    assert [o["covered_by"] for o in result["occurrences"]] == [None, None, None]


def test_a_posted_occurrence_still_counts_and_realizes_the_forecast_it_covers(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    home = categories(api)["Moradia"]
    rent = recurring(api, bank, category_id=home, day=1, start="2026-12")
    forecast(
        api,
        name="Aluguel previsto",
        category_id=home,
        amount="1450.00",
        start="2026-12",
        every_months=1,
    )
    posted = api.post(f"/finance/recurring/{rent}/post", json={"month": "2026-12"}, headers=WEB)
    assert posted.status_code == 201, posted.text

    result = projection(api)

    assert totals(result)[0] == ("0.00", "1500.00")
    [occurrence] = result["occurrences"]
    assert (occurrence["realized"], occurrence["covered_by"]) == ("1500.00", "Aluguel")


def move(
    api: TestClient,
    account_id: str,
    day: str,
    amount: str,
    *,
    text: str,
    category: str | None = None,
) -> None:
    """Um lançamento à mão; sem `category`, fica sem categoria."""
    body = {"account_id": account_id, "posted_on": day, "amount": amount, "description": text}
    created = api.post("/finance/transactions", json=body, headers=WEB)
    assert created.status_code == 201, created.text
    if category is not None:
        url = f"/finance/transactions/{created.json()['id']}"
        assert api.patch(url, json={"category_id": category}, headers=WEB).status_code == 204


def with_history(api: TestClient) -> tuple[str, dict[str, str]]:
    """Três meses fechados de salário (5000) e gasto (4000): médias 5000 e 4000, saldo 4000."""
    bank = account(api, opening_balance="1000.00")
    names = categories(api)
    for month in ("2026-09", "2026-10", "2026-11"):
        for day, amount, text, category in (
            ("05", "5000.00", "SALARIO", names["Salário"]),
            ("10", "-4000.00", "GASTOS", names["Moradia"]),
        ):
            move(api, bank, f"{month}-{day}", amount, text=text, category=category)
    return bank, names


def yearly(api: TestClient, bank: str, **extra: Any) -> str:
    """Um recorrente de R$ 6.000 uma vez por ano, só em janeiro dentro dos 12 meses."""
    return recurring(api, bank, amount="-6000.00", start="2027-01", every_months=12, **extra)


def test_the_balance_counts_the_recurring_like_a_forecast(api: TestClient) -> None:
    sign_up(api)
    bank, names = with_history(api)
    # Passa a média de gasto em janeiro.
    yearly(api, bank, description="IPVA", category_id=names["Transporte"])

    balance = projection(api)["balance"]

    assert (balance["start"], balance["income"], balance["expense"]) == (
        "4000.00",
        "5000.00",
        "4000.00",
    )
    # dez: +5000 - 4000; jan: +5000 - 6000 (o recorrente passa a média); fev: +5000 - 4000.
    assert balance["balances"][:3] == ["5000.00", "4000.00", "5000.00"]


def test_what_already_moved_this_month_is_not_counted_twice(api: TestClient) -> None:
    """O salário e parte do gasto de dezembro já estão no saldo de hoje: do mês, só falta
    chegar à média."""
    sign_up(api)
    bank, names = with_history(api)
    move(api, bank, "2026-12-01", "5000.00", text="SALARIO", category=names["Salário"])
    move(api, bank, "2026-12-02", "-2500.00", text="GASTOS", category=names["Moradia"])

    balance = projection(api)["balance"]

    assert balance["start"] == "6500.00"
    assert (balance["income_left"], balance["expense_left"]) == ("0.00", "1500.00")
    # Dezembro: só os 1500 que faltam; janeiro: as médias cheias.
    assert balance["balances"][:2] == ["5000.00", "6000.00"]


def test_a_recurring_still_open_is_expected_until_it_is_paid(api: TestClient) -> None:
    sign_up(api)
    bank, names = with_history(api)
    move(
        api, bank, "2026-12-01", "-4500.00", text="VIAGEM", category=names["Compras"]
    )  # já passou da média
    rent = recurring(api, bank, category_id=names["Moradia"], day=1, start="2026-12")

    waiting = projection(api)["balance"]
    api.post(f"/finance/recurring/{rent}/post", json={"month": "2026-12"}, headers=WEB)
    paid = projection(api)["balance"]

    assert (waiting["expense_left"], paid["expense_left"]) == ("1500.00", "0.00")
    # Pagar o que já era esperado não muda o saldo do fim do mês.
    assert waiting["balances"][0] == paid["balances"][0] == "3000.00"


def test_a_recurring_the_statement_already_brought_is_not_expected_again(api: TestClient) -> None:
    sign_up(api)
    bank, names = with_history(api)
    recurring(api, bank, amount="-6000.00", category_id=names["Moradia"], start="2026-12")
    move(api, bank, "2026-12-01", "-6000.00", text="ALUGUEL DEZ", category=names["Moradia"])

    balance = projection(api)["balance"]

    assert (balance["start"], balance["expense_left"]) == ("-2000.00", "0.00")


def test_a_forecast_is_expected_until_a_spending_realizes_it(api: TestClient) -> None:
    sign_up(api)
    bank, names = with_history(api)
    move(api, bank, "2026-12-01", "-4500.00", text="VIAGEM", category=names["Compras"])
    forecast(api, name="IPTU", category_id=names["Moradia"], amount="900.00", start="2026-12")
    waiting = projection(api)["balance"]

    move(api, bank, "2026-12-02", "-880.00", text="IPTU", category=names["Moradia"])
    paid = projection(api)["balance"]

    assert (waiting["expense_left"], paid["expense_left"]) == ("900.00", "0.00")


def test_an_installment_that_has_not_arrived_is_expected(api: TestClient) -> None:
    sign_up(api)
    bank, names = with_history(api)
    card = account(api, "Cartão", kind="credit_card", closing_day=1, due_day=8)
    move(api, card, "2026-11-10", "-300.00", text="LOJA X PARCELA 1/3", category=names["Compras"])
    move(api, bank, "2026-12-01", "-4500.00", text="VIAGEM", category=names["Compras"])

    assert projection(api)["balance"]["expense_left"] == "300.00"


def test_an_unlinked_invoice_payment_does_not_raise_the_average_income(api: TestClient) -> None:
    """Saiu da conta e entrou no cartão, os dois sem categoria: no caixa, um anula o outro."""
    sign_up(api)
    bank = account(api, opening_balance="1000.00")
    names = categories(api)
    card = account(api, "Cartão", kind="credit_card", closing_day=1, due_day=8)
    move(api, bank, "2026-11-05", "5000.00", text="SALARIO", category=names["Salário"])
    move(api, card, "2026-11-06", "-1200.00", text="COMPRAS", category=names["Compras"])
    move(api, bank, "2026-11-08", "-1200.00", text="PAG FATURA")
    move(api, card, "2026-11-08", "1200.00", text="PAGAMENTO RECEBIDO")

    balance = projection(api)["balance"]

    assert (balance["income"], balance["expense"]) == ("5000.00", "1200.00")


def test_a_covered_forecast_does_not_weigh_on_the_balance_twice(api: TestClient) -> None:
    sign_up(api)
    bank, names = with_history(api)
    transport = names["Transporte"]
    yearly(api, bank, description="IPVA", category_id=transport)
    forecast(
        api,
        name="IPVA previsto",
        category_id=transport,
        amount="6000.00",
        start="2027-01",
        every_months=12,
    )

    balance = projection(api)["balance"]

    # Sem a cobertura, janeiro comprometeria 12000 e o saldo cairia para -2000.
    assert balance["balances"][:3] == ["5000.00", "4000.00", "5000.00"]


def test_a_one_time_forecast_is_covered_too(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    home = categories(api)["Moradia"]
    recurring(api, bank, category_id=home)
    # Sem `every_months`: só uma vez, em dezembro.
    forecast(api, name="Aluguel previsto", category_id=home, amount="1450.00", start="2026-12")

    result = projection(api)

    assert totals(result)[:2] == [("0.00", "1500.00"), ("0.00", "1500.00")]
    assert [o["covered_by"] for o in result["occurrences"]] == ["Aluguel"]


def test_a_neutral_or_income_category_leaves_the_column_but_weighs_on_the_balance(
    api: TestClient,
) -> None:
    sign_up(api)
    bank, names = with_history(api)
    created = api.post(
        "/finance/categories", json={"kind": "expense", "name": "Investimentos"}, headers=WEB
    )
    assert created.status_code == 201, created.text
    invest = created.json()["id"]
    neutral = api.put(f"/finance/categories/{invest}/neutral", json={"neutral": True}, headers=WEB)
    assert neutral.status_code == 204, neutral.text
    yearly(api, bank, description="Aporte", category_id=invest)
    recurring(
        api,
        bank,
        description="Estorno",
        amount="-150.00",
        category_id=names["Salário"],
        start="2026-12",
        every_months=12,
    )

    result = projection(api)

    # Nenhum dos dois é gasto previsto: a coluna fica zerada em todos os meses...
    assert totals(result) == [("0.00", "0.00")] * 12
    # ...mas o aporte saiu da conta em janeiro, como na média de caixa.
    assert result["balance"]["balances"][:3] == ["5000.00", "4000.00", "5000.00"]


def test_another_persons_recurring_does_not_touch_my_projection(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    ana_bank = account(api)
    ana_home = categories(api)["Moradia"]
    recurring(api, ana_bank, category_id=ana_home)
    forecast(api, name="Casa", category_id=ana_home, amount="1450.00", start="2026-12")
    assert totals(projection(api))[0] == ("0.00", "1500.00")

    sign_up(api, "bia@example.com")
    bia_bank = account(api)
    bia_home = categories(api)["Moradia"]
    bia_forecast = forecast(
        api, name="Casa da Bia", category_id=bia_home, amount="1450.00", start="2026-12"
    )

    # A Bia não tem recorrente: a previsão dela conta inteira e nada a cobre.
    mine = projection(api)
    assert totals(mine)[0] == ("1450.00", "0.00")
    assert [(o["forecast_id"], o["covered_by"]) for o in mine["occurrences"]] == [
        (bia_forecast["id"], None)
    ]
    # O recorrente dela, longe de 30% da previsão, só aparece na coluna dela.
    recurring(api, bia_bank, description="Prestação", category_id=bia_home, amount="-900.00")
    assert totals(projection(api))[0] == ("1450.00", "900.00")
    # O recorrente da Bia está mais perto da previsão da Ana (1450 contra 1500) e, se vazasse,
    # ganharia dele: a previsão da Ana segue coberta só pelo recorrente dela.
    recurring(api, bia_bank, description="Aluguel da Bia", category_id=bia_home, amount="-1450.00")
    login = api.post(
        "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )
    assert login.status_code == 200, login.text
    ana = projection(api)
    assert totals(ana)[0] == ("0.00", "1500.00")
    assert [o["covered_by"] for o in ana["occurrences"]] == ["Aluguel"]
