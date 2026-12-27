"""Sugestões pelo histórico (Finanças): gastos que voltam, regras, isolamento e trava."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.domain.calendar import YearMonth

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 12, 2)
NOW = YearMonth.from_date(TODAY)


@pytest.fixture(autouse=True)
def _fixed_today(api: TestClient) -> object:
    api.app.dependency_overrides[today] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient, name: str = "Conta Inter") -> str:
    body = {"name": name, "institution": "inter", "opening_date": "2024-01-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def spend(
    api: TestClient, account_id: str, month: YearMonth, amount: str, text: str, *, day: int = 1
) -> str:
    body = {
        "account_id": account_id,
        "posted_on": f"{month}-{day:02d}",
        "amount": amount,
        "description": text,
    }
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def suggestions(api: TestClient) -> dict[str, Any]:
    response = api.get("/finance/suggestions", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_a_monthly_charge_is_suggested_as_a_forecast(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    fun = categories(api)["Lazer"]
    for i in range(4):
        tx = spend(api, bank, NOW.shift(-i), "-55.90", "NETFLIX.COM")
        api.patch(f"/finance/transactions/{tx}", json={"category_id": fun}, headers=WEB)

    [found] = suggestions(api)["recurring"]

    assert found == {
        "pattern": "NETFLIX.COM",
        "category_id": fun,
        "amount": "55.90",
        "every_months": 1,
        "last": str(NOW),
        "next": str(NOW.shift(1)),
        "count": 4,
        "day": 1,
        "account_id": bank,
    }


def netflix(api: TestClient, bank: str, count: int = 4, day: int = 1) -> str:
    """Um gasto mensal categorizado em Lazer; devolve o id da categoria."""
    fun = categories(api)["Lazer"]
    for i in range(count):
        tx = spend(api, bank, NOW.shift(-i), "-55.90", "NETFLIX.COM", day=day)
        api.patch(f"/finance/transactions/{tx}", json={"category_id": fun}, headers=WEB)
    return fun


def recurring(api: TestClient, bank: str, **extra: object) -> int:
    body: dict[str, object] = {
        "description": "Netflix.com",
        "account_id": bank,
        "amount": "-55.90",
        "day": 5,
        "every_months": 1,
        "start": str(NOW),
        **extra,
    }
    return api.post("/finance/recurring", json=body, headers=WEB).status_code


def test_the_suggestion_brings_the_usual_day_and_the_account_to_create_a_recurring(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    netflix(api, bank, day=12)

    [found] = suggestions(api)["recurring"]

    assert (found["day"], found["account_id"]) == (12, bank)


def test_an_archived_account_leaves_no_account_to_create_a_recurring(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    netflix(api, bank)
    body = {
        "name": "Conta arquivada",
        "institution": "inter",
        "opening_date": "2024-01-01",
        "archived": True,
    }
    assert api.put(f"/finance/accounts/{bank}", json=body, headers=WEB).status_code == 204

    [found] = suggestions(api)["recurring"]

    assert found["account_id"] is None


def test_a_recurring_created_from_the_suggestion_removes_it(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    fun = netflix(api, bank)
    [found] = suggestions(api)["recurring"]
    # O que a tela envia: o nome legível do texto, o valor com sinal e o dia sugerido.
    assert recurring(api, bank, category_id=fun, day=found["day"]) == 201

    assert suggestions(api)["recurring"] == []


def test_a_recurring_with_the_same_name_removes_it_whatever_its_category(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    netflix(api, bank)

    assert recurring(api, bank, amount="-10.00", every_months=12) == 201

    assert suggestions(api)["recurring"] == []


def test_a_recurring_in_the_same_category_and_amount_range_removes_it(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    fun = netflix(api, bank)

    assert recurring(api, bank, description="Streaming", category_id=fun, amount="-60.00") == 201

    assert suggestions(api)["recurring"] == []


def test_recurrings_that_do_not_cover_it_leave_the_suggestion(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    fun = netflix(api, bank)
    earlier = str(NOW.shift(-3))
    ended = {"description": "Antigo", "start": str(NOW.shift(-6)), "end": earlier}
    # saída já encerrada, entrada com o mesmo nome, outra categoria e valor distante
    assert recurring(api, bank, category_id=fun, **ended) == 201
    assert recurring(api, bank, description="Netflix.com", amount="55.90") == 201
    assert recurring(api, bank, description="Outra", category_id=None, amount="-55.90") == 201
    assert recurring(api, bank, description="Cara", category_id=fun, amount="-300.00") == 201

    assert len(suggestions(api)["recurring"]) == 1


def screen_name(pattern: str) -> str:
    """O nome que a tela manda ao criar o recorrente (`suggestionName` do web)."""
    lower = pattern.lower().strip()
    return (lower[:1].upper() + lower[1:])[:80]


@pytest.mark.parametrize(
    "text",
    [
        "DEB AUT CLARO/NET - FATURA & CIA 12345",
        "ASSINATURA ANUAL DO SERVICO DE ARMAZENAMENTO EM NUVEM PREMIUM FAMILIA COMPLETO",
        "Café São João (padaria)",
    ],
)
def test_the_name_the_screen_sends_covers_the_suggestion_for_awkward_texts(
    api: TestClient, text: str
) -> None:
    sign_up(api)
    bank = account(api)
    for i in range(4):
        spend(api, bank, NOW.shift(-i), "-55.90", text)
    [found] = suggestions(api)["recurring"]
    name = screen_name(str(found["pattern"]))

    # Só o nome pode cobrir: outro valor, intervalo e sem categoria.
    status = recurring(api, bank, description=name, amount="-1.00", every_months=12)

    assert status == 201
    assert suggestions(api)["recurring"] == []


def test_a_day_at_the_end_of_the_month_can_become_a_recurring(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    netflix(api, bank, day=30)
    [found] = suggestions(api)["recurring"]

    assert found["day"] == 30
    assert recurring(api, bank, day=found["day"]) == 201


def test_the_account_is_the_one_of_the_latest_charge(api: TestClient) -> None:
    sign_up(api)
    first = account(api)
    second = account(api, "Conta Nova")
    for i in range(1, 4):
        spend(api, first, NOW.shift(-i), "-55.90", "NETFLIX.COM")
    spend(api, second, NOW, "-55.90", "NETFLIX.COM")

    [found] = suggestions(api)["recurring"]

    assert found["account_id"] == second


def test_a_recurring_whose_account_was_archived_no_longer_covers_it(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    netflix(api, bank)
    other = account(api, "Conta Nova")
    assert recurring(api, other) == 201
    assert suggestions(api)["recurring"] == []
    body = {
        "name": "Conta Nova",
        "institution": "inter",
        "opening_date": "2024-01-01",
        "archived": True,
    }
    assert api.put(f"/finance/accounts/{other}", json=body, headers=WEB).status_code == 204

    assert len(suggestions(api)["recurring"]) == 1


def test_another_persons_recurring_does_not_hide_my_suggestion(api: TestClient) -> None:
    sign_up(api, "bia@example.com")
    bia_bank = account(api)
    assert recurring(api, bia_bank) == 201
    sign_up(api, "ana@example.com")
    bank = account(api)
    netflix(api, bank)

    assert len(suggestions(api)["recurring"]) == 1


def test_a_forecast_that_covers_it_removes_the_suggestion(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    fun = categories(api)["Lazer"]
    for i in range(3):
        tx = spend(api, bank, NOW.shift(-i), "-55.90", "NETFLIX.COM")
        api.patch(f"/finance/transactions/{tx}", json={"category_id": fun}, headers=WEB)
    body = {
        "name": "Netflix",
        "category_id": fun,
        "amount": "55.90",
        "start": str(NOW),
        "every_months": 1,
    }
    assert api.post("/finance/forecasts", json=body, headers=WEB).status_code == 201

    assert suggestions(api)["recurring"] == []


def test_a_repeated_text_without_a_rule_is_suggested_as_a_rule(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    for i in range(3):
        spend(api, bank, NOW.shift(-i), f"-{20 + i}.00", "UBER TRIP")

    rules = suggestions(api)["rules"]

    assert rules == [{"pattern": "UBER TRIP", "category_id": None, "count": 3}]


def test_another_person_sees_nothing_of_my_history(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    bank = account(api)
    for i in range(3):
        spend(api, bank, NOW.shift(-i), "-55.90", "NETFLIX.COM")
    sign_up(api, "bia@example.com")
    bia_bank = account(api)
    found = suggestions(api)
    assert (found["recurring"], found["rules"]) == ([], [])
    assert (found["price_rises"], found["repeated"]) == ([], [])
    for i in range(3):
        spend(api, bia_bank, NOW.shift(-i), "-39.90", "NETFLIX.COM")

    [mine] = suggestions(api)["recurring"]

    assert (mine["amount"], mine["count"]) == ("39.90", 3)


def test_one_suggestion_read_per_person_at_a_time(api: TestClient) -> None:
    from carteira.api.report_gate import (  # noqa: PLC0415
        ReportBusyError,
        get_finance_suggestions_gate,
    )

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    sign_up(api)
    api.app.dependency_overrides[get_finance_suggestions_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.get("/finance/suggestions", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_finance_suggestions_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429


def test_charges_to_check_come_with_the_suggestions_and_stay_private(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    for i, amount in enumerate(("-44.90", "-39.90", "-39.90", "-39.90")):
        spend(api, bank, NOW.shift(-i), amount, "STREAMING")
        spend(api, bank, NOW.shift(-i), "-99.00", "ACADEMIA")
    spend(api, bank, NOW, "-99.00", "ACADEMIA", day=2)
    spend(api, bank, NOW, "-30.00", "TARIFA PACOTE DE SERVICOS")
    spend(api, bank, NOW, "-3.50", "IOF COMPRA INTERNACIONAL")

    found = suggestions(api)

    assert found["price_rises"] == [
        {
            "pattern": "STREAMING",
            "category_id": None,
            "usual": "39.90",
            "amount": "44.90",
            "every_months": 1,
            "month": str(NOW),
        }
    ]
    assert found["repeated"] == [
        {
            "pattern": "ACADEMIA",
            "category_id": None,
            "amount": "99.00",
            "count": 2,
            "month": str(NOW),
            "days": [1, 2],
            "refunded": 0,
        }
    ]
    top = found["fees"].pop("top")
    assert found["fees"] == {
        "year": 2026,
        "fees": "30.00",
        "iof": "3.50",
        "interest": "0.00",
        "count": 2,
    }
    assert (top[0]["name"], top[0]["amount"]) == ("TARIFA PACOTE DE SERVICOS", "30.00")

    sign_up(api, "bia@example.com")
    account(api)
    other = suggestions(api)
    assert (other["price_rises"], other["repeated"]) == ([], [])
    assert other["fees"] == {
        "year": 2026,
        "fees": "0.00",
        "iof": "0.00",
        "interest": "0.00",
        "count": 0,
        "top": [],
    }
