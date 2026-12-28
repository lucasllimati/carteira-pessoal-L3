"""Lançamentos recorrentes (AUVP): modelo, ocorrências do mês, lançar, pular e isolamento."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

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


def sign_in(api: TestClient, email: str) -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/login", json=body, headers=WEB).status_code == 200


def account(api: TestClient, name: str = "Conta Inter") -> str:
    body = {"name": name, "institution": "inter", "opening_date": "2026-01-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def archive(api: TestClient, account_id: str) -> None:
    body = {
        "name": "Conta arquivada",
        "institution": "inter",
        "opening_date": "2026-01-01",
        "archived": True,
    }
    assert api.put(f"/finance/accounts/{account_id}", json=body, headers=WEB).status_code == 204


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def model(account_id: str, **extra: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "description": "Aluguel",
        "account_id": account_id,
        "amount": "-1500.00",
        "day": 5,
        "every_months": 1,
        "start": "2026-10",
    }
    return body | extra


def create(api: TestClient, body: dict[str, Any]) -> Any:
    return api.post(URL, json=body, headers=WEB)


def due(api: TestClient, month: str) -> list[dict[str, Any]]:
    response = api.get(f"{URL}/due", params={"month": month}, headers=WEB)
    assert response.status_code == 200, response.text
    return list(response.json())


def post(api: TestClient, recurring_id: str, month: str, **extra: Any) -> Any:
    return api.post(f"{URL}/{recurring_id}/post", json={"month": month} | extra, headers=WEB)


def transactions(api: TestClient, month: str) -> list[dict[str, Any]]:
    response = api.get("/finance/transactions", params={"month": month}, headers=WEB)
    assert response.status_code == 200, response.text
    return list(response.json())


# --- O modelo --------------------------------------------------------------------------


def test_a_model_is_created_listed_changed_and_deleted(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    market = categories(api)["Mercado"]

    made = create(api, model(bank, category_id=market, end="2027-03"))
    assert made.status_code == 201, made.text
    assert made.json() == {
        "id": made.json()["id"],
        "description": "Aluguel",
        "account_id": bank,
        "category_id": market,
        "amount": "-1500.00",
        "day": 5,
        "every_months": 1,
        "start": "2026-10",
        "end": "2027-03",
    }
    assert api.get(URL, headers=WEB).json() == [made.json()]

    changed = api.put(
        f"{URL}/{made.json()['id']}",
        json=model(bank, description="Aluguel novo", amount="-1600.00", day=10),
        headers=WEB,
    )
    assert changed.status_code == 200, changed.text
    assert (changed.json()["description"], changed.json()["amount"], changed.json()["day"]) == (
        "Aluguel novo",
        "-1600.00",
        10,
    )
    assert changed.json()["category_id"] is None

    assert api.delete(f"{URL}/{made.json()['id']}", headers=WEB).status_code == 204
    assert api.get(URL, headers=WEB).json() == []


def test_an_invalid_model_is_refused(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)

    assert create(api, model(bank, amount="0.00")).status_code == 422
    assert create(api, model(bank, amount="-10.005")).status_code == 422
    assert create(api, model(bank, day=0)).status_code == 422
    assert create(api, model(bank, day=32)).status_code == 422
    assert create(api, model(bank, every_months=0)).status_code == 422
    assert create(api, model(bank, every_months=61)).status_code == 422
    assert create(api, model(bank, description="")).status_code == 422
    assert create(api, model(bank, start="2026-13")).status_code == 422
    ended_before = create(api, model(bank, start="2026-10", end="2026-09"))
    assert ended_before.status_code == 422
    assert api.get(URL, headers=WEB).json() == []


def test_the_model_needs_an_account_of_mine_that_is_not_archived(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    archived = account(api, "Antiga")
    archive(api, archived)

    assert create(api, model(archived)).status_code == 404
    assert create(api, model("00000000-0000-0000-0000-000000000000")).status_code == 404
    assert (
        create(api, model(bank, category_id="00000000-0000-0000-0000-000000000000")).status_code
        == 404
    )


def test_the_number_of_models_is_capped(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from carteira.application.finance import recurring  # noqa: PLC0415

    monkeypatch.setattr(recurring, "MAX_RECURRING", 2)
    sign_up(api)
    bank = account(api)

    assert create(api, model(bank, description="Um")).status_code == 201
    assert create(api, model(bank, description="Dois")).status_code == 201
    assert create(api, model(bank, description="Três")).status_code == 422


def test_deleting_a_category_moves_the_model_to_the_fallback_one(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    names = categories(api)
    made = create(api, model(bank, category_id=names["Mercado"])).json()

    assert api.delete(f"/finance/categories/{names['Mercado']}", headers=WEB).status_code == 204

    (item,) = api.get(URL, headers=WEB).json()
    assert item["id"] == made["id"]
    assert item["category_id"] == categories(api)["Outros"]


def test_deleting_the_account_deletes_the_model(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank)).json()
    assert post(api, made["id"], "2026-11").status_code == 201

    word = {"confirmation": "APAGAR"}
    deleted = api.request("DELETE", f"/finance/accounts/{bank}", json=word, headers=WEB)

    assert deleted.status_code == 204, deleted.text
    assert api.get(URL, headers=WEB).json() == []


# --- O mês -------------------------------------------------------------------------------


def test_the_month_lists_the_occurrences_of_the_schedule(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    create(api, model(bank))  # mensal desde outubro, dia 5
    create(
        api,
        model(bank, description="Gás", amount="-90.00", day=20, every_months=2, start="2026-11"),
    )

    november = due(api, "2026-11")
    assert [(o["description"], o["date"], o["state"]) for o in november] == [
        ("Aluguel", "2026-11-05", "open"),
        ("Gás", "2026-11-20", "open"),
    ]
    assert november[0]["amount"] == "-1500.00"
    # dezembro: o gás não (a cada 2 meses), e antes de outubro nada
    assert [o["description"] for o in due(api, "2026-12")] == ["Aluguel"]
    assert due(api, "2026-09") == []
    assert [o["description"] for o in due(api, "2027-01")] == ["Aluguel", "Gás"]


def test_a_short_month_uses_the_last_day(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    create(api, model(bank, day=31, start="2026-01"))

    assert [o["date"] for o in due(api, "2027-02")] == ["2027-02-28"]


def test_the_occurrences_of_an_archived_account_are_hidden(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    create(api, model(bank))
    archive(api, bank)

    assert due(api, "2026-11") == []


# --- Lançar ------------------------------------------------------------------------------


def test_posting_creates_the_transaction_on_the_planned_day(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent = categories(api)["Moradia"]
    made = create(api, model(bank, category_id=rent)).json()

    posted = post(api, made["id"], "2026-11")

    assert posted.status_code == 201, posted.text
    (item,) = [
        t for t in transactions(api, "2026-11") if t["id"] == posted.json()["transaction_id"]
    ]
    assert (item["posted_on"], item["amount"], item["description"]) == (
        "2026-11-05",
        "-1500.00",
        "Aluguel",
    )
    assert (item["category_id"], item["account_id"], item["origin"]) == (rent, bank, "manual")
    (occurrence,) = due(api, "2026-11")
    assert (occurrence["state"], occurrence["transaction_id"]) == ("posted", item["id"])


def test_the_same_month_is_never_posted_twice(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank)).json()
    assert post(api, made["id"], "2026-11").status_code == 201

    again = post(api, made["id"], "2026-11")

    assert again.status_code == 409
    assert len([t for t in transactions(api, "2026-11") if t["description"] == "Aluguel"]) == 1


def test_posting_can_use_another_amount_with_the_same_direction(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank, description="Luz", amount="-300.00", day=10)).json()

    assert post(api, made["id"], "2026-11", amount="300.00").status_code == 422  # sentido trocado
    assert post(api, made["id"], "2026-11", amount="0.00").status_code == 422
    posted = post(api, made["id"], "2026-11", amount="-342.50")

    assert posted.status_code == 201, posted.text
    (item,) = [
        t for t in transactions(api, "2026-11") if t["id"] == posted.json()["transaction_id"]
    ]
    assert item["amount"] == "-342.50"
    (occurrence,) = due(api, "2026-11")
    assert occurrence["amount"] == "-300.00"  # o modelo não muda


def test_only_from_the_planned_day_and_only_in_the_schedule(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank, day=28, start="2026-10")).json()  # hoje é 22/12

    assert post(api, made["id"], "2026-12").status_code == 422  # dia 28 ainda não chegou
    assert post(api, made["id"], "2027-01").status_code == 422
    assert post(api, made["id"], "2026-09").status_code == 422  # antes de começar
    assert post(api, made["id"], "2026-11").status_code == 201  # mês passado vale


def test_deleting_the_posted_transaction_reopens_the_occurrence(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank)).json()
    created = post(api, made["id"], "2026-11").json()["transaction_id"]

    assert api.delete(f"/finance/transactions/{created}", headers=WEB).status_code == 204

    assert [o["state"] for o in due(api, "2026-11")] == ["open"]
    assert post(api, made["id"], "2026-11").status_code == 201  # pode lançar de novo


def test_a_posted_transaction_does_not_count_as_arrived_for_another_model(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    first = create(api, model(bank, description="Aluguel A")).json()
    create(api, model(bank, description="Aluguel B"))
    post(api, first["id"], "2026-11")

    states = {o["description"]: o["state"] for o in due(api, "2026-11")}

    assert states == {"Aluguel A": "posted", "Aluguel B": "open"}


# --- Pular e reabrir ---------------------------------------------------------------------


def test_skipping_and_reopening_a_month(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank)).json()

    skip = api.post(f"{URL}/{made['id']}/skip", json={"month": "2026-11"}, headers=WEB)
    assert skip.status_code == 204, skip.text
    assert [o["state"] for o in due(api, "2026-11")] == ["skipped"]
    assert transactions(api, "2026-11") == []
    # pular de novo não muda nada
    assert (
        api.post(f"{URL}/{made['id']}/skip", json={"month": "2026-11"}, headers=WEB).status_code
        == 204
    )

    reopen = api.delete(f"{URL}/{made['id']}/skip", params={"month": "2026-11"}, headers=WEB)
    assert reopen.status_code == 204, reopen.text
    assert [o["state"] for o in due(api, "2026-11")] == ["open"]
    # reabrir um mês em aberto também é inofensivo
    assert (
        api.delete(f"{URL}/{made['id']}/skip", params={"month": "2026-11"}, headers=WEB).status_code
        == 204
    )


def test_a_skipped_month_can_still_be_posted(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank)).json()
    api.post(f"{URL}/{made['id']}/skip", json={"month": "2026-11"}, headers=WEB)

    assert post(api, made["id"], "2026-11").status_code == 201

    assert [o["state"] for o in due(api, "2026-11")] == ["posted"]


def test_a_posted_month_cannot_be_skipped_or_reopened(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank)).json()
    post(api, made["id"], "2026-11")

    skip = api.post(f"{URL}/{made['id']}/skip", json={"month": "2026-11"}, headers=WEB)
    reopen = api.delete(f"{URL}/{made['id']}/skip", params={"month": "2026-11"}, headers=WEB)

    assert (skip.status_code, reopen.status_code) == (409, 409)
    assert [o["state"] for o in due(api, "2026-11")] == ["posted"]


def test_skipping_a_month_outside_the_schedule_is_refused(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank, every_months=2, start="2026-10")).json()

    assert (
        api.post(f"{URL}/{made['id']}/skip", json={"month": "2026-11"}, headers=WEB).status_code
        == 422
    )


# --- Já veio no extrato ------------------------------------------------------------------


def entry(api: TestClient, bank: str, day: str, amount: str, description: str = "Pix") -> str:
    body = {"account_id": bank, "posted_on": day, "amount": amount, "description": description}
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_a_close_transaction_of_the_month_shows_the_occurrence_arrived(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    create(api, model(bank))
    found = entry(api, bank, "2026-11-06", "-1520.00")

    (occurrence,) = due(api, "2026-11")

    assert (occurrence["state"], occurrence["transaction_id"]) == ("arrived", found)


def test_other_account_direction_amount_or_month_does_not_count_as_arrived(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    other = account(api, "Outra")
    create(api, model(bank))
    entry(api, other, "2026-11-05", "-1500.00")  # outra conta
    entry(api, bank, "2026-11-05", "1500.00")  # entrada
    entry(api, bank, "2026-11-05", "-2000.00")  # valor longe
    entry(api, bank, "2026-10-05", "-1500.00")  # outro mês

    assert [o["state"] for o in due(api, "2026-11")] == ["open"]


def test_an_arrived_occurrence_can_still_be_posted_or_skipped(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank)).json()
    entry(api, bank, "2026-11-06", "-1520.00")

    assert post(api, made["id"], "2026-11").status_code == 201
    assert [o["state"] for o in due(api, "2026-11")] == ["posted"]


def test_a_transfer_leg_is_not_taken_as_arrived(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    other = account(api, "Outra")
    create(api, model(bank))
    out = entry(api, bank, "2026-11-05", "-1500.00", "Para a outra")
    into = entry(api, other, "2026-11-05", "1500.00", "Da outra")
    link = api.post("/finance/transfers", json={"outgoing": out, "incoming": into}, headers=WEB)
    assert link.status_code in (200, 201), link.text

    assert [o["state"] for o in due(api, "2026-11")] == ["open"]


# --- Isolamento e acesso -----------------------------------------------------------------


def test_another_person_cannot_see_or_touch_my_models(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    ana_bank = account(api)
    ana_market = categories(api)["Mercado"]
    mine = create(api, model(ana_bank)).json()["id"]
    assert post(api, mine, "2026-11").status_code == 201

    sign_up(api, "bia@example.com")
    bia_bank = account(api)

    assert api.get(URL, headers=WEB).json() == []
    assert due(api, "2026-11") == []
    assert api.put(f"{URL}/{mine}", json=model(bia_bank), headers=WEB).status_code == 404
    assert api.delete(f"{URL}/{mine}", headers=WEB).status_code == 404
    assert post(api, mine, "2026-12").status_code == 404
    assert api.post(f"{URL}/{mine}/skip", json={"month": "2026-12"}, headers=WEB).status_code == 404
    assert (
        api.delete(f"{URL}/{mine}/skip", params={"month": "2026-12"}, headers=WEB).status_code
        == 404
    )
    # nem usar a conta ou a categoria dela no meu modelo
    assert create(api, model(ana_bank)).status_code == 404
    assert create(api, model(bia_bank, category_id=ana_market)).status_code == 404
    own = create(api, model(bia_bank)).json()["id"]
    assert api.put(f"{URL}/{own}", json=model(ana_bank), headers=WEB).status_code == 404
    assert (
        api.put(
            f"{URL}/{own}", json=model(bia_bank, category_id=ana_market), headers=WEB
        ).status_code
        == 404
    )

    sign_in(api, "ana@example.com")
    (item,) = api.get(URL, headers=WEB).json()
    assert (item["id"], item["description"], item["amount"]) == (mine, "Aluguel", "-1500.00")
    assert [o["state"] for o in due(api, "2026-11")] == ["posted"]
    assert [o["state"] for o in due(api, "2026-12")] == ["open"]


def test_the_routes_need_session_and_web_header(api: TestClient) -> None:
    assert api.get(URL, headers=WEB).status_code == 401
    assert api.get(f"{URL}/due", params={"month": "2026-11"}, headers=WEB).status_code == 401
    sign_up(api)
    assert api.get(URL).status_code == 403
    assert api.post(URL, json={}).status_code == 403
    assert api.get(f"{URL}/due", params={"month": "2026-11"}).status_code == 403
    assert api.post(f"{URL}/{'0' * 32}/post", json={"month": "2026-11"}).status_code == 403


def test_a_malformed_id_or_month_is_not_found_or_invalid(api: TestClient) -> None:
    sign_up(api)
    account(api)

    assert api.delete(f"{URL}/nao-e-id", headers=WEB).status_code == 404
    assert api.get(f"{URL}/due", params={"month": "2026-13"}, headers=WEB).status_code == 422
    assert api.get(f"{URL}/due", params={"month": "1850-01"}, headers=WEB).status_code == 422


# --- Exportação --------------------------------------------------------------------------


def test_the_export_carries_the_models_and_their_months(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    made = create(api, model(bank)).json()
    posted = post(api, made["id"], "2026-11").json()["transaction_id"]
    api.post(f"{URL}/{made['id']}/skip", json={"month": "2026-12"}, headers=WEB)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 81
    assert body["finance"]["recurring"] == [
        {
            "id": made["id"],
            "description": "Aluguel",
            "account_id": bank,
            "category_id": None,
            "amount": "-1500.00",
            "day": 5,
            "every_months": 1,
            "start": "2026-10",
            "end": None,
        }
    ]
    assert body["finance"]["recurring_months"] == [
        {
            "recurring_id": made["id"],
            "month": "2026-11",
            "status": "posted",
            "transaction_id": posted,
        },
        {
            "recurring_id": made["id"],
            "month": "2026-12",
            "status": "skipped",
            "transaction_id": None,
        },
    ]


def test_a_person_without_finance_exports_empty_lists(api: TestClient) -> None:
    sign_up(api)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["finance"]["recurring"] == []
    assert body["finance"]["recurring_months"] == []


def test_posting_into_an_account_archived_after_the_model_is_refused(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    recurring_id = create(api, model(bank)).json()["id"]
    archive(api, bank)

    assert due(api, "2026-11") == []  # a lista esconde
    response = post(api, recurring_id, "2026-11")  # mas o id direto também não lança
    assert response.status_code == 409
    assert transactions(api, "2026-11") == []


def test_posting_refuses_an_amount_out_of_range_or_with_three_decimals(api: TestClient) -> None:
    sign_up(api)
    recurring_id = create(api, model(account(api))).json()["id"]

    assert post(api, recurring_id, "2026-11", amount="-10.123").status_code == 422
    assert post(api, recurring_id, "2026-11", amount="-10000000000000.00").status_code == 422
    assert post(api, recurring_id, "2026-11", amount="0.00").status_code == 422
    assert due(api, "2026-11")[0]["state"] == "open"


def test_the_audit_trail_never_holds_the_description(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    bank = account(api)
    recurring_id = create(api, model(bank, description="Aluguel apto 12")).json()["id"]
    assert (
        api.put(
            f"{URL}/{recurring_id}", json=model(bank, description="Aluguel apto 12B"), headers=WEB
        ).status_code
        == 200
    )
    assert post(api, recurring_id, "2026-11").status_code == 201
    assert (
        api.post(f"{URL}/{recurring_id}/skip", json={"month": "2026-12"}, headers=WEB).status_code
        == 204
    )

    with session_factory() as session:
        rows = session.execute(
            text("SELECT action, detail FROM audit_events WHERE action LIKE 'finance.recurring_%'")
        ).all()
    assert {action for action, _ in rows} == {
        "finance.recurring_created",
        "finance.recurring_changed",
        "finance.recurring_posted",
        "finance.recurring_skipped",
    }
    assert all("Aluguel" not in detail and "1500" not in detail for _, detail in rows)


def test_the_database_itself_refuses_a_second_mark_for_the_same_month(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    """A rede de segurança de "o mesmo mês nunca lança duas vezes", fora da aplicação."""
    sign_up(api)
    recurring_id = create(api, model(account(api))).json()["id"]
    assert post(api, recurring_id, "2026-11").status_code == 201

    with session_factory() as session, pytest.raises(IntegrityError) as caught:
        session.execute(
            text(
                "INSERT INTO finance_recurring_months (id, user_id, recurring_id, month, status) "
                "SELECT gen_random_uuid(), user_id, recurring_id, month, 'skipped' "
                "FROM finance_recurring_months"
            )
        )
    assert "uq_finance_recurring_months__user_id_recurring_id_month" in str(caught.value)


# --- A conta que não veio -----------------------------------------------------------------


def pay(api: TestClient, account_id: str, day: str, amount: str = "-20.00") -> None:
    body = {
        "account_id": account_id,
        "posted_on": day,
        "amount": amount,
        "description": "Padaria",
    }
    assert api.post("/finance/transactions", json=body, headers=WEB).status_code == 201


def test_a_bill_is_missing_only_when_the_statement_went_past_its_day(api: TestClient) -> None:
    sign_up(api)
    inter = account(api)
    other = account(api, "Conta Nu")
    assert create(api, model(inter, day=10)).status_code == 201
    pay(api, other, "2026-12-15")
    pay(api, inter, "2026-12-10")  # no próprio dia: o extrato pode não ter terminado
    assert [item["missing"] for item in due(api, "2026-12")] == [False]

    pay(api, inter, "2026-12-11")
    assert [item["missing"] for item in due(api, "2026-12")] == [True]


def test_a_recent_skipped_or_arrived_bill_is_not_missing(api: TestClient) -> None:
    sign_up(api)
    inter = account(api)
    create(api, model(inter, description="Recente", day=20))  # hoje é 22: ainda dentro do prazo
    skipped = create(api, model(inter, description="Pulada", day=3)).json()["id"]
    create(api, model(inter, description="Veio", day=4, amount="-80.00"))
    skip = api.post(f"{URL}/{skipped}/skip", json={"month": "2026-12"}, headers=WEB)
    assert skip.status_code == 204
    pay(api, inter, "2026-12-05", "-80.00")
    pay(api, inter, "2026-12-21")
    assert not any(item["missing"] for item in due(api, "2026-12"))
