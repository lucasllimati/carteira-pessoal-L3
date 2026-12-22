"""Lançamentos recorrentes: o valor sugerido em "outro valor" (média dos últimos lançamentos que
o próprio modelo criou, no mesmo sentido), só para ocorrência em aberto ou que já veio. Dados
sintéticos; hoje fixo em 22/12/2026."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.finance import FinanceRepository
from carteira.api.deps import today as today_dependency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
URL = "/finance/recurring"
TODAY = date(2026, 12, 22)


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Any:
    api.app.dependency_overrides[today_dependency] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today_dependency, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient) -> str:
    body = {"name": "Conta Inter", "institution": "inter", "opening_date": "2026-01-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def bill(api: TestClient, bank: str, **extra: Any) -> str:
    """A conta de luz: R$ 300 por mês, dia 10, desde maio de 2026."""
    body: dict[str, Any] = {
        "description": "Luz",
        "account_id": bank,
        "amount": "-300.00",
        "day": 10,
        "every_months": 1,
        "start": "2026-05",
    } | extra
    response = api.post(URL, json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def post(api: TestClient, recurring_id: str, month: str, amount: str | None = None) -> str:
    body: dict[str, Any] = {"month": month} | ({} if amount is None else {"amount": amount})
    response = api.post(f"{URL}/{recurring_id}/post", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["transaction_id"])


def month_of(api: TestClient, month: str) -> dict[str, Any]:
    """A única ocorrência do mês."""
    response = api.get(f"{URL}/due", params={"month": month}, headers=WEB)
    assert response.status_code == 200, response.text
    (item,) = response.json()
    return dict(item)


def suggestion(item: dict[str, Any]) -> tuple[str | None, int]:
    return item["suggested_amount"], item["suggested_count"]


def test_the_suggestion_is_the_average_of_the_last_three_postings(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    luz = bill(api, bank)
    for month, amount in (("2026-07", "-310.00"), ("2026-08", "-330.00"), ("2026-09", "-350.00")):
        post(api, luz, month, amount)
    post(api, luz, "2026-10", "-390.00")

    # novembro: out, set e ago (jul fica de fora); -1070 / 3 = -356,67
    assert suggestion(month_of(api, "2026-11")) == ("-356.67", 3)
    # o valor do modelo continua o mesmo
    assert month_of(api, "2026-11")["amount"] == "-300.00"


def test_only_postings_before_the_month_count(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    luz = bill(api, bank)
    for month, amount in (("2026-07", "-310.00"), ("2026-08", "-330.00")):
        post(api, luz, month, amount)

    assert suggestion(month_of(api, "2026-10")) == ("-320.00", 2)

    post(api, luz, "2026-11", "-900.00")  # depois de outubro: não muda a sugestão dele
    assert suggestion(month_of(api, "2026-10")) == ("-320.00", 2)


def test_the_history_looks_back_six_months(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    luz = bill(api, bank)
    post(api, luz, "2026-05", "-310.00")
    post(api, luz, "2026-06", "-330.00")

    # novembro olha de maio a outubro; dezembro, de junho a novembro
    assert suggestion(month_of(api, "2026-11")) == ("-320.00", 2)
    assert suggestion(month_of(api, "2026-12")) == ("-330.00", 1)
    # janeiro de 2027 olha de julho a dezembro: nada
    assert suggestion(month_of(api, "2027-01")) == (None, 0)


def test_nothing_is_suggested_without_history_or_when_the_average_is_the_models(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    luz = bill(api, bank)

    assert suggestion(month_of(api, "2026-11")) == (None, 0)

    post(api, luz, "2026-09")  # no valor do modelo
    post(api, luz, "2026-10")
    assert suggestion(month_of(api, "2026-11")) == (None, 0)


def test_posted_and_skipped_occurrences_carry_no_suggestion(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    luz = bill(api, bank)
    post(api, luz, "2026-08", "-330.00")
    post(api, luz, "2026-09", "-350.00")
    post(api, luz, "2026-10", "-390.00")
    skipped = api.post(f"{URL}/{luz}/skip", json={"month": "2026-11"}, headers=WEB)
    assert skipped.status_code == 204

    assert suggestion(month_of(api, "2026-10")) == (None, 0)  # lançada
    assert suggestion(month_of(api, "2026-11")) == (None, 0)  # pulada
    # dezembro: out, set e ago; o novembro pulado não conta (1070 / 3 = 356,67)
    assert suggestion(month_of(api, "2026-12")) == ("-356.67", 3)


def test_an_arrived_occurrence_still_gets_the_suggestion(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    luz = bill(api, bank)
    post(api, luz, "2026-09", "-330.00")
    post(api, luz, "2026-10", "-350.00")
    arrived = api.post(
        "/finance/transactions",
        json={
            "account_id": bank,
            "posted_on": "2026-11-12",
            "amount": "-320.00",
            "description": "LUZ",
        },
        headers=WEB,
    )
    assert arrived.status_code == 201, arrived.text

    item = month_of(api, "2026-11")

    assert item["state"] == "arrived"
    assert suggestion(item) == ("-340.00", 2)


def test_deleting_a_posted_transaction_takes_it_out_of_the_average(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    luz = bill(api, bank)
    post(api, luz, "2026-09", "-330.00")
    gone = post(api, luz, "2026-10", "-390.00")
    assert suggestion(month_of(api, "2026-11")) == ("-360.00", 2)

    assert api.delete(f"/finance/transactions/{gone}", headers=WEB).status_code == 204

    assert suggestion(month_of(api, "2026-11")) == ("-330.00", 1)


def test_an_income_model_averages_in_its_own_direction(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    salary = bill(api, bank, description="Salário", amount="5000.00", day=5)
    post(api, salary, "2026-09", "5200.00")
    post(api, salary, "2026-10", "5300.00")

    assert suggestion(month_of(api, "2026-11")) == ("5250.00", 2)


def test_another_persons_postings_never_feed_my_suggestion(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    ana_bank = account(api)
    ana_luz = bill(api, ana_bank)
    post(api, ana_luz, "2026-09", "-330.00")
    post(api, ana_luz, "2026-10", "-390.00")

    sign_up(api, "bia@example.com")
    bia_bank = account(api)
    bill(api, bia_bank)  # mesma conta de luz, mesmo valor, sem histórico

    assert suggestion(month_of(api, "2026-11")) == (None, 0)

    api.cookies.clear()
    login = api.post(
        "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )
    assert login.status_code == 200, login.text
    assert suggestion(month_of(api, "2026-11")) == ("-360.00", 2)


def test_the_query_itself_filters_by_user(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    """A defesa em profundidade, fora da rota: mesmo com o id do modelo de outra pessoa na mão,
    a consulta só devolve o que é de quem pergunta."""
    sign_up(api, "ana@example.com")
    ana_luz = uuid.UUID(bill(api, account(api)))
    post(api, str(ana_luz), "2026-10", "-330.00")
    sign_up(api, "bia@example.com")

    with session_factory() as session:
        ana = session.scalar(text("SELECT user_id FROM finance_recurring_months"))
        bia = session.scalar(text("SELECT id FROM users WHERE id <> :ana"), {"ana": ana})
        repo = FinanceRepository(session)
        window = {"since": date(2026, 5, 1), "before": date(2026, 12, 1)}

        assert repo.posted_amounts(ana, [ana_luz], **window) == {ana_luz: [Decimal("-330.00")]}
        assert repo.posted_amounts(bia, [ana_luz], **window) == {}
