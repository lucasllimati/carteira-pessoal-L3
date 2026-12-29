"""De onde saiu o dinheiro: ordem, exceção, totais iguais, exportação e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import PASSWORD, WEB, flow, sign_up, spend

pytestmark = pytest.mark.integration

SALARY, PROFITS = "Salário", "Lucros e dividendos da empresa"


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def told(api: TestClient, month: str = "2026-12") -> list[tuple[str, str, str]]:
    body: Any = api.get(f"/finance/funding?month={month}", headers=WEB).json()
    names = {t["id"]: t["description"] for t in body["transactions"]}
    return [
        (
            names.get(f["source_id"], f["source"]),
            names.get(f["target_id"], f["target"]),
            f["amount"],
        )
        for f in body["flows"]
    ]


def choose(api: TestClient, expense: str, income: str | None) -> int:
    url = f"/finance/entries/{expense}/paid-by"
    return api.put(url, json={"income_id": income}, headers=WEB).status_code


def test_order_exception_and_totals_do_not_change(api: TestClient) -> None:
    account = sign_up(api)
    profits = spend(api, account, "900.00", "Lucros", PROFITS, day="2026-12-01")
    spend(api, account, "1000.00", "Salario", SALARY, day="2026-12-20")
    rent = spend(api, account, "-800.00", "Aluguel", "Moradia", day="2026-12-02")
    spend(api, account, "-300.00", "Mercado", "Mercado", day="2026-12-03")
    before = flow(api)

    assert told(api) == [
        ("Salario", "Aluguel", "800.00"),
        ("Salario", "Mercado", "200.00"),
        ("Lucros", "Mercado", "100.00"),
        ("Lucros", "left", "800.00"),
    ]

    assert choose(api, rent, profits) == 204
    assert told(api) == [
        ("Lucros", "Aluguel", "800.00"),
        ("Salario", "Mercado", "300.00"),
        ("Salario", "left", "700.00"),
        ("Lucros", "left", "100.00"),
    ]
    entry = api.get(f"/finance/entries/{rent}/paid-by", headers=WEB).json()
    assert entry["chosen_id"] == profits
    assert {o["description"] for o in entry["options"]} == {"Lucros", "Salario"}
    assert flow(api) == before
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert exported["finance"]["paid_by"] == [{"expense_id": rent, "income_id": profits}]

    # Apagar a entrada só desfaz a escolha.
    assert api.delete(f"/finance/transactions/{profits}", headers=WEB).status_code == 204
    assert api.get(f"/finance/entries/{rent}/paid-by", headers=WEB).json()["chosen_id"] is None


def test_the_person_changes_the_order(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "100.00", "Lucros", PROFITS, day="2026-12-10")
    spend(api, account, "100.00", "Salario", SALARY, day="2026-12-10")
    spend(api, account, "-100.00", "Mercado", "Mercado", day="2026-12-10")
    ids = categories(api)
    order = [ids[PROFITS], ids[SALARY]]
    url = "/finance/funding/order"
    assert api.put(url, json={"category_ids": order}, headers=WEB).status_code == 204
    assert told(api)[0] == ("Lucros", "Mercado", "100.00")
    listed = api.get("/finance/funding?month=2026-12", headers=WEB).json()["order"]
    assert listed[:2] == order

    twice = {"category_ids": [order[0], order[0]]}
    assert api.put(url, json=twice, headers=WEB).status_code == 422
    wrong = {"category_ids": [ids["Mercado"]]}
    assert api.put(url, json=wrong, headers=WEB).status_code == 409
    assert api.put(url, json={"category_ids": []}, headers=WEB).status_code == 204
    assert told(api)[0] == ("Salario", "Mercado", "100.00")


def test_last_month_income_and_what_cannot_be_chosen(api: TestClient) -> None:
    account = sign_up(api)
    november = spend(api, account, "500.00", "Salario nov", SALARY, day="2026-11-30")
    october = spend(api, account, "500.00", "Salario out", SALARY, day="2026-10-30")
    rent = spend(api, account, "-200.00", "Aluguel", "Moradia", day="2026-12-02")
    market = spend(api, account, "-50.00", "Mercado", "Mercado", day="2026-12-02")
    assert choose(api, rent, november) == 204
    assert told(api) == [("Salario nov", "Aluguel", "200.00"), ("before", "Mercado", "50.00")]
    assert told(api, "2026-11") == [
        ("Salario nov", "Aluguel", "200.00"),
        ("Salario nov", "left", "300.00"),
    ]
    assert choose(api, rent, october) == 409
    assert choose(api, rent, market) == 409
    assert choose(api, november, november) == 409


def test_other_person_is_404(api: TestClient) -> None:
    account = sign_up(api)
    income = spend(api, account, "100.00", "Salario", SALARY, day="2026-12-10")
    expense = spend(api, account, "-10.00", "Mercado", "Mercado", day="2026-12-10")
    category = categories(api)[SALARY]
    api.cookies.clear()
    other = sign_up(api, "outra@example.com")
    mine = spend(api, other, "-10.00", "Feira", "Mercado", day="2026-12-10")
    assert choose(api, expense, None) == 404
    assert choose(api, mine, income) == 404
    assert api.get(f"/finance/entries/{expense}/paid-by", headers=WEB).status_code == 404
    order = {"category_ids": [category]}
    assert api.put("/finance/funding/order", json=order, headers=WEB).status_code == 404
    assert told(api) == [("before", "Feira", "10.00")]


def attach(api: TestClient, income: str, *, add: list[str], remove: list[str]) -> int:
    url = f"/finance/incomes/{income}/expenses"
    return api.put(url, json={"add": add, "remove": remove}, headers=WEB).status_code


def test_one_income_gets_many_expenses_at_once(api: TestClient) -> None:
    account = sign_up(api)
    salary = spend(api, account, "1000.00", "Salario", SALARY, day="2026-12-20")
    profits = spend(api, account, "900.00", "Lucros", PROFITS, day="2026-12-01")
    rent = spend(api, account, "-800.00", "Aluguel", "Moradia", day="2026-12-02")
    market = spend(api, account, "-50.00", "Mercado", "Mercado", day="2026-12-03")
    before = flow(api)

    assert attach(api, profits, add=[rent, market], remove=[]) == 204
    assert told(api) == [
        ("Lucros", "Aluguel", "800.00"),
        ("Lucros", "Mercado", "50.00"),
        ("Salario", "left", "1000.00"),
        ("Lucros", "left", "50.00"),
    ]
    assert flow(api) == before

    # Marcar em outra renda muda de lugar; tirar só desfaz o que é desta renda.
    assert attach(api, salary, add=[market], remove=[rent]) == 204
    assert told(api)[:2] == [("Lucros", "Aluguel", "800.00"), ("Salario", "Mercado", "50.00")]
    assert attach(api, profits, add=[], remove=[rent]) == 204
    assert told(api)[1] == ("Salario", "Aluguel", "800.00")


def test_attach_is_all_or_nothing(api: TestClient) -> None:
    account = sign_up(api)
    salary = spend(api, account, "1000.00", "Salario", SALARY, day="2026-12-20")
    profits = spend(api, account, "900.00", "Lucros", PROFITS, day="2026-12-01")
    market = spend(api, account, "-50.00", "Mercado", "Mercado", day="2026-12-03")
    old = spend(api, account, "-10.00", "Feira", "Mercado", day="2026-11-03")

    assert attach(api, profits, add=[market, old], remove=[]) == 409  # gasto de antes da renda
    assert attach(api, profits, add=[market, salary], remove=[]) == 409  # não é gasto
    assert attach(api, market, add=[market], remove=[]) == 409  # não é renda
    assert attach(api, profits, add=[market], remove=[market]) == 422
    assert told(api)[0] == ("Salario", "Mercado", "50.00")


def keep_apart(api: TestClient) -> None:
    """A categoria Investimentos, fora dos totais."""
    new = {"kind": "expense", "name": "Investimentos"}
    made = api.post("/finance/categories", json=new, headers=WEB).json()["id"]
    url = f"/finance/categories/{made}/neutral"
    assert api.put(url, json={"neutral": True}, headers=WEB).status_code == 204


def test_the_person_says_which_income_was_invested(api: TestClient) -> None:
    account = sign_up(api)
    keep_apart(api)
    salary = spend(api, account, "1000.00", "Salario", SALARY, day="2026-12-20")
    spend(api, account, "900.00", "Lucros", PROFITS, day="2026-12-01")
    cdb = spend(api, account, "-300.00", "Aplicacao", "Investimentos", day="2026-12-21")
    spend(api, account, "-800.00", "Aluguel", "Moradia", day="2026-12-02")
    before = flow(api)
    assert ("Lucros", "Aplicacao", "300.00") in told(api)

    assert attach(api, salary, add=[cdb], remove=[]) == 204
    assert told(api) == [
        ("Salario", "Aplicacao", "300.00"),
        ("Salario", "Aluguel", "700.00"),
        ("Lucros", "Aluguel", "100.00"),
        ("Lucros", "left", "800.00"),
    ]
    assert flow(api) == before


def paid(api: TestClient, expense: str) -> Any:
    return api.get(f"/finance/entries/{expense}/paid-by", headers=WEB).json()


def test_the_withdrawal_pays_first_and_can_be_chosen(api: TestClient) -> None:
    account = sign_up(api)
    keep_apart(api)
    salary = spend(api, account, "1000.00", "Salario", SALARY, day="2026-12-20")
    match = spend(api, account, "40.00", "Resgate A", "Investimentos", day="2026-12-10")
    other = spend(api, account, "300.00", "Resgate B", "Investimentos", day="2026-12-20")
    rent = spend(api, account, "-800.00", "Aluguel", "Moradia", day="2026-12-02")
    hair = spend(api, account, "-40.00", "Cabeleireiro", "Mercado", day="2026-12-10")
    before = flow(api)

    # Sozinho: o resgate do valor da compra paga a compra; o outro sai antes do salário.
    assert told(api) == [
        ("Resgate A", "Cabeleireiro", "40.00"),
        ("Resgate B", "Aluguel", "300.00"),
        ("Salario", "Aluguel", "500.00"),
        ("Salario", "left", "500.00"),
    ]
    entry = paid(api, rent)
    assert {o["description"] for o in entry["options"]} == {"Salario", "Resgate A", "Resgate B"}
    groups = {g["kind"]: set(g["ids"]) for g in entry["groups"]}
    assert groups["taken"] == {match, other}
    assert (entry["chosen_id"], entry["invoice"]) == (None, None)

    # Trocar de resgate, depois para o salário, e voltar ao automático.
    assert choose(api, hair, other) == 204
    assert paid(api, hair)["chosen_id"] == other
    assert ("Resgate B", "Cabeleireiro", "40.00") in told(api)
    used = api.get("/finance/box-uses?month=2026-12", headers=WEB).json()["items"]
    linked = {i["withdrawal"]["id"]: [e["id"] for e in i["expenses"]] for i in used}
    assert linked[other] == [hair]  # a mesma ligação de "Pago com a caixinha"
    assert choose(api, hair, salary) == 204
    assert ("Salario", "Cabeleireiro", "40.00") in told(api)
    assert choose(api, hair, None) == 204
    assert ("Resgate A", "Cabeleireiro", "40.00") in told(api)

    # Vários de uma vez num resgate; tirar só desfaz o que é dele.
    assert attach(api, other, add=[rent, hair], remove=[]) == 204
    assert ("Resgate B", "Aluguel", "300.00") in told(api) or paid(api, rent)["chosen_id"] == other
    assert attach(api, match, add=[], remove=[rent]) == 204
    assert paid(api, rent)["chosen_id"] == other
    assert attach(api, other, add=[], remove=[rent, hair]) == 204
    assert paid(api, rent)["chosen_id"] is None
    assert flow(api) == before


def new_card(api: TestClient, **dates: int) -> str:
    body = {
        "name": "Roxo",
        "institution": "nubank",
        "kind": "credit_card",
        "currency": "BRL",
        "opening_balance": "0.00",
        "opening_date": "2026-01-01",
        **dates,
    }
    created = api.post("/finance/accounts", json=body, headers=WEB)
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def test_a_card_purchase_is_paid_in_the_month_of_its_invoice(api: TestClient) -> None:
    account = sign_up(api)
    keep_apart(api)
    card = new_card(api, closing_day=28, due_day=5)
    december = spend(api, account, "500.00", "Salario dez", SALARY, day="2026-12-20")
    spend(api, account, "500.00", "Salario jan", SALARY, day="2027-01-20")
    back = spend(api, account, "33.00", "Resgate", "Investimentos", day="2027-01-04")
    # Depois do fechamento de novembro: vence em 5 de janeiro, dois meses adiante.
    spend(api, card, "-60.00", "Cinema", "Lazer", day="2026-11-29")
    game = spend(api, card, "-40.00", "Jogo", "Lazer", day="2026-12-10")
    before = flow(api, "2026-12")

    assert told(api) == [("Salario dez", "left", "500.00")]
    body = api.get("/finance/funding?month=2026-12", headers=WEB).json()
    assert body["later"] == "40.00"
    assert told(api, "2027-01") == [
        ("Resgate", "Cinema", "33.00"),
        ("Salario jan", "Cinema", "27.00"),
        ("Salario jan", "Jogo", "40.00"),
        ("Salario jan", "left", "433.00"),
    ]
    assert paid(api, game)["invoice"] == "2027-01"

    # O resgate paga a compra no cartão, e a renda do mês anterior também pode.
    assert choose(api, game, back) == 204
    assert paid(api, game)["chosen_id"] == back
    assert ("Resgate", "Jogo", "33.00") in told(api, "2027-01")
    assert choose(api, game, december) == 204
    assert told(api) == [("Salario dez", "Jogo", "40.00"), ("Salario dez", "left", "460.00")]
    assert flow(api, "2026-12") == before


def test_attach_of_other_person_is_404(api: TestClient) -> None:
    account = sign_up(api)
    income = spend(api, account, "100.00", "Salario", SALARY, day="2026-12-10")
    expense = spend(api, account, "-10.00", "Mercado", "Mercado", day="2026-12-10")
    api.cookies.clear()
    other = sign_up(api, "outra@example.com")
    my_income = spend(api, other, "100.00", "Salario", SALARY, day="2026-12-10")
    my_expense = spend(api, other, "-10.00", "Feira", "Mercado", day="2026-12-10")
    assert attach(api, income, add=[my_expense], remove=[]) == 404
    assert attach(api, my_income, add=[expense], remove=[]) == 404
    assert attach(api, my_income, add=[], remove=[expense]) == 404


def test_the_withdrawal_of_other_person_is_404(api: TestClient) -> None:
    account = sign_up(api)
    keep_apart(api)
    taken = spend(api, account, "40.00", "Resgate", "Investimentos", day="2026-12-10")
    api.cookies.clear()
    other = sign_up(api, "outra@example.com")
    mine = spend(api, other, "-40.00", "Feira", "Mercado", day="2026-12-10")
    assert choose(api, mine, taken) == 404
    assert attach(api, taken, add=[mine], remove=[]) == 404
    assert taken not in [o["id"] for o in paid(api, mine)["options"]]


def set_invoice(api: TestClient, purchase: str, month: str | None) -> int:
    url = f"/finance/transactions/{purchase}/invoice"
    return api.put(url, json={"month": month}, headers=WEB).status_code


def test_the_person_moves_a_purchase_to_the_neighbour_invoice(api: TestClient) -> None:
    account = sign_up(api)
    card = new_card(api, closing_day=28, due_day=5)
    movie = spend(api, card, "-60.00", "Cinema", "Lazer", day="2026-12-27")
    parcel = spend(api, card, "-10.00", "TV PARCELA 1/3", "Lazer", day="2026-12-28")
    in_bank = spend(api, account, "-5.00", "Feira", "Mercado", day="2026-12-27")

    def bill(month: str) -> tuple[str, list[str], list[int]]:
        body = api.get(f"/finance/cards/{card}/invoice?month={month}", headers=WEB).json()
        names = sorted(e["description"] for e in body["entries"])
        return body["total"], names, [p["number"] for p in body["projected"]]

    def upcoming() -> list[tuple[str, str]]:
        url = f"/finance/cards/{card}/upcoming?month=2027-01"
        rows = api.get(url, headers=WEB).json()
        return [(r["purchases"], r["installments"]) for r in rows[:3]]

    assert bill("2027-01") == ("60.00", ["Cinema"], [])
    assert bill("2027-02") == ("10.00", ["TV PARCELA 1/3"], [])
    before = flow(api, "2026-12")

    # A loja demorou a cobrar: o cinema caiu na seguinte, e a parcela, na de antes.
    assert set_invoice(api, movie, "2027-02") == 204
    assert set_invoice(api, parcel, "2027-01") == 204
    assert bill("2027-01") == ("10.00", ["TV PARCELA 1/3"], [])
    assert bill("2027-02") == ("60.00", ["Cinema"], [2])
    assert upcoming() == [("10.00", "0.00"), ("60.00", "10.00"), ("0.00", "10.00")]
    assert ("before", "Cinema", "60.00") in told(api, "2027-02")
    assert paid(api, movie)["invoice"] == "2027-02"
    listed = api.get("/finance/transactions?month=2026-12", headers=WEB).json()
    assert {t["id"]: t["invoice"] for t in listed}[movie] == "2027-02-01"
    assert flow(api, "2026-12") == before  # o gasto continua no mês da compra
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert {"transaction_id": movie, "month": "2027-02"} in exported["finance"]["chosen_invoices"]

    assert set_invoice(api, movie, None) == 204
    assert set_invoice(api, parcel, "2027-02") == 204  # a do fechamento: some a escolha
    assert bill("2027-01") == ("60.00", ["Cinema"], [])
    assert set_invoice(api, movie, "2027-03") == 409
    assert set_invoice(api, movie, "2027-13") == 422
    assert set_invoice(api, in_bank, "2027-01") == 409
    api.cookies.clear()
    sign_up(api, "outra@example.com")
    assert set_invoice(api, movie, "2027-02") == 404


def test_the_withdrawal_that_paid_the_invoice_pays_its_purchases(api: TestClient) -> None:
    account = sign_up(api)
    keep_apart(api)
    card = new_card(api, closing_day=28, due_day=5)
    spend(api, account, "-40.00", "Mercado", "Mercado", day="2027-01-02")
    spend(api, card, "-60.00", "Cinema", "Lazer", day="2026-12-10")
    back = spend(api, account, "60.00", "Resgate", "Investimentos", day="2027-01-05")
    pay = {"from_account_id": account, "amount": "60.00", "posted_on": "2027-01-05"}
    paid_bill = api.post(f"/finance/cards/{card}/payments", json=pay, headers=WEB)
    assert paid_bill.status_code in {200, 201, 204}, paid_bill.text
    assert back
    assert told(api, "2027-01") == [("Resgate", "Cinema", "60.00"), ("before", "Mercado", "40.00")]


def test_one_choice_pays_the_whole_invoice(api: TestClient) -> None:
    account = sign_up(api)
    made = api.post(
        "/finance/accounts",
        json={
            "name": "Azul",
            "institution": "outra",
            "opening_date": "2026-01-01",
            "kind": "credit_card",
            "currency": "BRL",
            "closing_day": 8,
            "due_day": 15,
        },
        headers=WEB,
    )
    assert made.status_code == 201, made.text
    card = made.json()["id"]
    game = spend(api, card, "-40.00", "Jogo", "Lazer", day="2026-12-10")
    book = spend(api, card, "-60.00", "Livro", "Lazer", day="2026-12-20")
    spend(api, card, "-9.00", "Lanche", "Lazer", day="2026-12-02")  # fatura de dezembro
    salary = spend(api, account, "500.00", "Salario", SALARY, day="2026-12-20")
    old = spend(api, account, "500.00", "Antigo", SALARY, day="2026-10-20")
    url = f"/finance/cards/{card}/invoice/paid-by?month=2027-01"
    before = flow(api)

    found = api.get(url, headers=WEB).json()
    assert (found["purchases"], found["chosen"], found["chosen_id"]) == (2, 0, None)
    assert choose(api, game, salary) == 204
    found = api.get(url, headers=WEB).json()
    assert (found["chosen"], found["chosen_id"]) == (1, None)  # uma só: não é a fatura toda

    assert api.put(url, json={"income_id": salary}, headers=WEB).status_code == 204
    found = api.get(url, headers=WEB).json()
    assert (found["chosen"], found["chosen_id"]) == (2, salary)
    assert [(f["source_id"], f["amount"]) for f in found["flows"]] == [(salary, "100.00")]
    assert flow(api) == before

    assert api.put(url, json={"income_id": old}, headers=WEB).status_code == 409
    assert api.put(url, json={"income_id": None}, headers=WEB).status_code == 204
    paid_by = api.get(f"/finance/entries/{book}/paid-by", headers=WEB).json()
    assert paid_by["chosen_id"] is None
    wrong = f"/finance/cards/{account}/invoice/paid-by?month=2027-01"
    assert api.get(wrong, headers=WEB).status_code == 404


def test_what_was_returned_comes_apart_from_the_flows(api: TestClient) -> None:
    account = sign_up(api)
    bill = spend(api, account, "-79.90", "Internet", "Contas da casa", day="2026-12-07")
    pix = spend(api, account, "80.00", "Pix de Bia", None, day="2026-12-07")
    assert flow(api, "2026-12")[1] == "79.90"
    linked = api.put(
        f"/finance/entries/{bill}",
        json={"category_id": categories(api)["Contas da casa"], "links": [{"other_id": pix}]},
        headers=WEB,
    )
    assert linked.status_code == 204, linked.text
    assert flow(api, "2026-12")[1] == "0.00"  # era todo de outra pessoa
    body = api.get("/finance/funding?month=2026-12", headers=WEB).json()
    assert [(r["income_id"], r["expense_id"], r["amount"]) for r in body["returned"]] == [
        (pix, bill, "79.90")
    ]
    assert {bill, pix} <= {t["id"] for t in body["transactions"]}
    assert bill not in {f["target_id"] for f in body["flows"]}
    assert api.get("/finance/funding?month=2026-11", headers=WEB).json()["returned"] == []


def test_a_card_refund_shows_in_the_month_of_the_invoice(api: TestClient) -> None:
    account = sign_up(api)
    card = new_card(api, closing_day=28, due_day=5)
    gym = spend(api, card, "-120.00", "Academia", "Lazer", day="2026-11-10")
    pix = spend(api, account, "70.00", "Pix de Bia", None, day="2026-11-12")
    linked = api.put(
        f"/finance/entries/{gym}",
        json={"category_id": categories(api)["Lazer"], "links": [{"other_id": pix}]},
        headers=WEB,
    )
    assert linked.status_code == 204, linked.text

    def returned(month: str) -> list[str]:
        body = api.get(f"/finance/funding?month={month}", headers=WEB).json()
        return [r["amount"] for r in body["returned"]]

    assert returned("2026-11") == []
    assert returned("2026-12") == ["70.00"]
