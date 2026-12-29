"""O outro lado que falta: a compra criada junto, separada da fatura, e a data de referência."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_entries_routes import base, create, new_card, read, save, totals
from test_finance_reconciliation_routes import WEB, category, flow, link, sign_up, spend

pytestmark = pytest.mark.integration

INVOICE, PIX = "-2000.00", "900.00"


def missing(account: str, **more: object) -> dict[str, object]:
    return {
        "account_id": account,
        "posted_on": "2026-11-20",
        "amount": "900.00",
        "description": "Supermercado",
        "link": "900.00",
        **more,
    }


def balance(api: TestClient, account: str) -> str:
    found = api.get("/finance/accounts", headers=WEB).json()
    return str(next(a["balance"] for a in found if a["id"] == account))


def paid_invoice(api: TestClient) -> tuple[str, str, str]:
    """A fatura de dezembro, com um Pix que devolveu uma compra de novembro."""
    account = sign_up(api)
    payment = spend(api, account, INVOICE, "Fatura do cartao", "Outros", day="2026-12-09")
    pix = spend(api, account, PIX, "Pix recebido", day="2026-12-10")
    assert link(api, payment, pix).status_code == 201
    return account, payment, pix


def separate(api: TestClient, pix: str, account: str, payment: str, **more: object) -> Any:
    new = missing(account, payment_id=payment, category_id=category(api, "Mercado"), **more)
    return save(api, pix, links=[], missing=[new])


def test_a_purchase_leaves_the_invoice_and_nothing_counts_twice(api: TestClient) -> None:
    account, payment, pix = paid_invoice(api)
    card = new_card(api)
    before = balance(api, account)
    assert flow(api, "2026-12") == ("0.00", "1100.00")

    done = separate(api, pix, card, payment, who="Bia", note="com nota")

    assert done.status_code == 204, done.text
    # O pagamento conta o resto; a compra, já devolvida, não conta.
    assert flow(api, "2026-12") == ("0.00", "1100.00")
    assert flow(api, "2026-11") == ("0.00", "0.00")
    assert (balance(api, account), balance(api, card)) == (before, "0.00")
    [found] = read(api, pix)["links"]
    bought = read(api, found["other"]["id"])
    assert bought["transaction"]["posted_on"] == "2026-11-20"
    assert bought["transaction"]["note"] == "com nota"
    assert bought["payment"]["id"] == payment
    # Desfeita a devolução, a compra é gasto de novembro, e o pagamento segue só com o resto.
    assert save(api, pix, links=[]).status_code == 204
    assert totals(api) == {"Mercado": "900.00"}
    assert flow(api, "2026-12") == ("900.00", "1100.00")


def test_without_the_purchase_the_payment_counts_whole_again(api: TestClient) -> None:
    account, payment, pix = paid_invoice(api)
    separate(api, pix, account, payment)
    bought = read(api, pix)["links"][0]["other"]["id"]
    [line] = read(api, payment)["links"]
    alone = api.delete(f"/finance/transactions/{line['other']['id']}", headers=WEB)
    assert alone.status_code == 409

    assert api.delete(f"/finance/transactions/{bought}", headers=WEB).status_code == 204

    assert read(api, payment)["links"] == []
    assert flow(api, "2026-12") == ("900.00", "2000.00")


def test_taking_the_link_off_the_payment_undoes_the_separation(api: TestClient) -> None:
    account, payment, pix = paid_invoice(api)
    separate(api, pix, account, payment)
    # Limpar os vínculos do mês não mexe nela: não é uma devolução.
    body = {"month": "2026-12", "kinds": ["refund"]}
    assert api.post("/finance/month-links/clear", json=body, headers=WEB).json() == {"cleared": 1}
    assert flow(api, "2026-12") == ("900.00", "1100.00")

    assert save(api, payment, links=[]).status_code == 204

    # Nenhuma linha solta vira renda.
    assert flow(api, "2026-11") == ("0.00", "900.00")
    assert flow(api, "2026-12") == ("900.00", "2000.00")


def test_deleting_the_payment_keeps_the_purchase_alone(api: TestClient) -> None:
    account, payment, pix = paid_invoice(api)
    separate(api, pix, account, payment)

    assert api.delete(f"/finance/transactions/{payment}", headers=WEB).status_code == 204

    assert flow(api, "2026-11") == ("0.00", "0.00")
    assert flow(api, "2026-12") == ("0.00", "0.00")
    assert read(api, read(api, pix)["links"][0]["other"]["id"])["payment"] is None


def test_the_date_of_the_purchase_moves_its_line_and_the_value_does_not(api: TestClient) -> None:
    account, payment, pix = paid_invoice(api)
    separate(api, pix, account, payment)
    bought = read(api, pix)["links"][0]["other"]["id"]

    moved = save(api, bought, base=base(account, "-900.00", "Supermercado", "2026-10-03"))

    assert moved.status_code == 204, moved.text
    [line] = read(api, payment)["links"]
    assert line["other"]["posted_on"] == "2026-10-03"
    other = save(api, bought, base=base(account, "-800.00", "Supermercado", "2026-10-03"))
    assert other.status_code == 409
    assert "separada" in other.json()["detail"]


def test_the_invoice_alert_ignores_a_separated_purchase(api: TestClient) -> None:
    _, payment, pix = paid_invoice(api)
    card = new_card(api)
    separate(api, pix, card, payment)
    url = "/finance/bill-payments?month=2026-12"
    # Só a separada no cartão: o resto da fatura ainda só existe no pagamento.
    assert api.get(url, headers=WEB).json() == []
    spend(api, card, "-1100.00", "Loja", "Outros", day="2026-11-21")
    [found] = api.get(url, headers=WEB).json()
    assert found["transaction"]["id"] == payment

    done = api.put(f"/finance/bill-payments/{payment}", json={"card_id": card}, headers=WEB)

    assert done.status_code in {200, 201}, done.text
    assert flow(api, "2026-12") == ("0.00", "0.00")
    assert flow(api, "2026-11") == ("0.00", "1100.00")
    assert balance(api, card) == "0.00"


def test_what_did_not_come_back_stays_owed_by_the_person(api: TestClient) -> None:
    account = sign_up(api)
    pix = spend(api, account, "60.00", "Pix recebido")
    new = missing(account, amount="100.00", link="60.00", who="Bia", rest_on="2026-12-20")

    assert save(api, pix, missing=[new]).status_code == 204

    [owed] = api.get("/finance/receivables", headers=WEB).json()["open"]
    assert (owed["who"], owed["amount"], owed["remind_on"]) == ("Bia", "40.00", "2026-12-20")
    assert flow(api) == ("0.00", "0.00")


def test_an_expense_can_create_the_money_that_paid_it_back(api: TestClient) -> None:
    account = sign_up(api)
    entry = create(api, {"base": base(account, "-100.00")})
    cash = missing(account, amount="100.00", link="100.00", description="Dinheiro na mão")
    assert save(api, entry, missing=[cash]).status_code == 204
    assert flow(api) == ("0.00", "0.00")
    [found] = read(api, entry)["links"]
    assert found["other"]["amount"] == "100.00"


def test_wrong_values_change_nothing(api: TestClient) -> None:
    account, payment, pix = paid_invoice(api)
    entry = create(api, {"base": base(account, "-10.00")})
    before = len(api.get("/finance/transactions?month=2026-11", headers=WEB).json())

    big = missing(account, payment_id=payment, amount="2500.00")
    assert save(api, pix, links=[], missing=[big]).status_code == 409  # não cabe na fatura
    assert save(api, pix, links=[], missing=[missing(account, link="950.00")]).status_code == 422
    owed = missing(account, amount="950.00", rest_on="2026-12-20")
    assert save(api, pix, links=[], missing=[owed]).status_code == 422  # de quem?
    inside = missing(account, amount="5.00", link="5.00", payment_id=payment)
    assert save(api, entry, missing=[inside]).status_code == 422  # entrada não sai de fatura

    assert len(api.get("/finance/transactions?month=2026-11", headers=WEB).json()) == before
    assert read(api, pix)["links"][0]["other"]["id"] == payment


def test_another_persons_account_or_payment_is_not_found(api: TestClient) -> None:
    account, payment, _ = paid_invoice(api)
    mine = sign_up(api, "bia@example.com")
    pix = spend(api, mine, PIX, "Pix recebido")
    assert save(api, pix, missing=[missing(account)]).status_code == 404
    assert save(api, pix, missing=[missing(mine, payment_id=payment)]).status_code == 404
    assert read(api, pix)["links"] == []


def test_the_reference_date_is_kept_and_changes_no_total(api: TestClient) -> None:
    account = sign_up(api)
    entry = create(api, {"base": base(account, "-100.00"), "reference_on": "2026-08-03"})
    assert read(api, entry)["transaction"]["reference_on"] == "2026-08-03"
    assert flow(api) == ("0.00", "100.00")
    assert flow(api, "2026-08") == ("0.00", "0.00")

    assert save(api, entry, reference_on="2026-08-05").status_code == 204

    changes = api.get(f"/finance/transactions/{entry}/changes", headers=WEB).json()
    assert ("reference_on", "2026-08-03", "2026-08-05") in [
        (c["field"], c["before"], c["after"]) for c in changes
    ]
    assert save(api, entry).status_code == 204
    assert read(api, entry)["transaction"]["reference_on"] is None
    assert save(api, entry, reference_on="1800-01-01").status_code == 422
