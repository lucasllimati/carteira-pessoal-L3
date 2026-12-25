"""Dívidas e financiamentos: cadastro, situação de hoje, amortização, exportação e isolamento."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from carteira.application.finance.loans import MAX_LOANS, due_date, paid_until
from carteira.domain.calendar import YearMonth

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
NOW = YearMonth.from_date(TODAY)


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def contract(**changes: object) -> dict[str, object]:
    """SAC de 12 parcelas de R$ 1.000 + 1% ao mês; as duas primeiras já venceram."""
    return {
        "name": "Carro",
        "method": "sac",
        "amount": "12000.00",
        "rate_pct": "1",
        "rate_period": "month",
        "months": 12,
        "first_due": str(NOW.shift(-1).first_day()),
        **changes,
    }


def create(api: TestClient, **changes: object) -> dict[str, object]:
    response = api.post("/finance/loans", json=contract(**changes), headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_a_contract_shows_where_it_stands_today(api: TestClient) -> None:
    sign_up(api)

    loan = create(api)

    assert (loan["paid"], loan["balance"]) == (2, "10000.00")
    assert (loan["interest_paid"], loan["interest_left"]) == ("230.00", "550.00")
    assert (loan["next_payment"], loan["next_due"]) == ("1100.00", str(NOW.shift(1).first_day()))
    assert (loan["last_due"], loan["yearly_pct"]) == (str(NOW.shift(10).first_day()), "12.68")
    assert api.get("/finance/loans", headers=WEB).json() == [loan]


def test_the_balance_of_the_bank_replaces_the_calculated_one(api: TestClient) -> None:
    sign_up(api)

    loan = create(api, balance="9500.00", balance_on=str(TODAY))

    assert (loan["balance"], loan["next_payment"]) == ("9500.00", "1045.00")


def test_the_whole_table_ends_at_zero(api: TestClient) -> None:
    sign_up(api)
    loan = create(api, method="price")

    rows = api.get(f"/finance/loans/{loan['id']}/installments", headers=WEB).json()

    assert len(rows) == 12
    assert (rows[0]["number"], rows[0]["due"]) == (1, str(NOW.shift(-1).first_day()))
    assert (rows[0]["interest"], rows[-1]["balance"]) == ("120.00", "0.00")


def test_the_simulation_compares_both_ways_and_saves_nothing(api: TestClient) -> None:
    sign_up(api)
    loan = create(api)
    url = f"/finance/loans/{loan['id']}/simulate"

    found = api.post(url, json={"extra": "2000.00"}, headers=WEB).json()

    # Sobram 8.000 a 1.000 por mês: juros de 360; ou 800 por mês em 10 vezes: 440.
    assert found["shorter"] == {
        "months": 8,
        "payment": "1080.00",
        "interest": "360.00",
        "interest_saved": "190.00",
    }
    assert (found["lighter"]["months"], found["lighter"]["interest_saved"]) == (10, "110.00")
    assert api.get("/finance/loans", headers=WEB).json() == [loan]
    assert api.post(url, json={"extra": "10000.01"}, headers=WEB).status_code == 422


def test_a_finished_loan_goes_last_and_cannot_be_simulated(api: TestClient) -> None:
    sign_up(api)
    old = create(api, name="Antiga", first_due=str(NOW.shift(-20).first_day()))
    create(api, name="Nova")

    assert (old["next_payment"], old["next_due"], old["balance"]) == (None, None, "0.00")
    names = [item["name"] for item in api.get("/finance/loans", headers=WEB).json()]
    assert names == ["Nova", "Antiga"]
    url = f"/finance/loans/{old['id']}/simulate"
    assert api.post(url, json={"extra": "1.00"}, headers=WEB).status_code == 422


def test_editing_deleting_and_the_export(api: TestClient) -> None:
    sign_up(api)
    url = f"/finance/loans/{create(api)['id']}"

    edited = api.put(url, json=contract(name="Moto", rate_pct="1.250000"), headers=WEB).json()
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert (edited["name"], edited["rate_pct"]) == ("Moto", "1.25")
    [row] = exported["finance"]["loans"]
    assert (row["name"], row["amount"], row["method"]) == ("Moto", "12000.00", "sac")
    assert api.delete(url, headers=WEB).status_code == 204
    assert api.get("/finance/loans", headers=WEB).json() == []


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": "0"},
        {"months": 481},
        {"rate_pct": "-1"},
        {"method": "outro"},
        {"name": "   "},
        {"balance": "100.00"},  # sem a data
        {"balance": "100.00", "balance_on": "2099-01-01"},
        {"first_due": "2020-01-01", "balance": "100.00", "balance_on": "2022-01-01"},  # já acabou
    ],
)
def test_an_invalid_contract_is_refused(api: TestClient, changes: dict[str, object]) -> None:
    sign_up(api)

    response = api.post("/finance/loans", json=contract(**changes), headers=WEB)

    assert response.status_code == 422


def test_the_loan_of_someone_else_does_not_exist(api: TestClient) -> None:
    sign_up(api)
    url = f"/finance/loans/{create(api)['id']}"
    sign_up(api, "bia@example.com")

    assert api.get("/finance/loans", headers=WEB).json() == []
    assert api.put(url, json=contract(), headers=WEB).status_code == 404
    assert api.delete(url, headers=WEB).status_code == 404
    assert api.get(f"{url}/installments", headers=WEB).status_code == 404
    assert api.post(f"{url}/simulate", json={"extra": "1.00"}, headers=WEB).status_code == 404


def test_the_loans_need_the_web_header(api: TestClient) -> None:
    sign_up(api)

    assert api.get("/finance/loans").status_code == 403


def test_there_is_a_limit_per_person(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert MAX_LOANS == 50
    monkeypatch.setattr("carteira.application.finance.loans.MAX_LOANS", 1)
    sign_up(api)
    create(api)

    assert api.post("/finance/loans", json=contract(), headers=WEB).status_code == 422


def test_due_dates_stop_at_the_end_of_short_months() -> None:
    first = datetime(2026, 1, 31, tzinfo=ZoneInfo("UTC")).date()

    assert [str(due_date(first, i)) for i in (0, 1, 2)] == [
        "2026-01-31",
        "2026-02-28",
        "2026-03-31",
    ]
    assert paid_until(first, 12, due_date(first, 1)) == 2
    assert paid_until(first, 12, first.replace(day=30)) == 0
    assert paid_until(first, 2, due_date(first, 9)) == 2
