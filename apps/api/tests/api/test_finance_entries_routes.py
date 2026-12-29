"""O lançamento por inteiro: partes, pessoas, ligações, parcelas, repetição e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import PASSWORD, WEB, category, flow, sign_up, spend

pytestmark = pytest.mark.integration

URL = "/finance/entries"
DAY = "2026-11-10"


def base(account: str, amount: str, text: str = "Mercado", day: str = DAY) -> dict[str, str]:
    return {"account_id": account, "posted_on": day, "amount": amount, "description": text}


def create(api: TestClient, body: dict[str, object]) -> str:
    made = api.post(URL, json=body, headers=WEB)
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


def save(api: TestClient, entry: str, **body: object) -> Any:
    return api.put(f"{URL}/{entry}", json=body, headers=WEB)


def read(api: TestClient, entry: str) -> Any:
    found = api.get(f"{URL}/{entry}", headers=WEB)
    assert found.status_code == 200, found.text
    return found.json()


def totals(api: TestClient, month: str = "2026-11") -> dict[str, str]:
    names = {c["id"]: c["name"] for c in api.get("/finance/categories", headers=WEB).json()}
    found = api.get(f"/finance/summary?month={month}", headers=WEB).json()["totals"]
    return {names[c["category_id"]]: c["total"] for c in found}


def subcategory(api: TestClient, of: str, name: str, **more: object) -> str:
    body = {"category_id": category(api, of), "name": name, **more}
    made = api.post("/finance/subcategories", json=body, headers=WEB)
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


def new_card(api: TestClient) -> str:
    body = {
        "name": "Cartão",
        "institution": "nubank",
        "kind": "credit_card",
        "opening_balance": "0.00",
        "opening_date": "2026-01-01",
        "closing_day": 5,
        "due_day": 12,
    }
    return str(api.post("/finance/accounts", json=body, headers=WEB).json()["id"])


def import_card(api: TestClient, card: str, lines: list[tuple[str, str, str]]) -> Any:
    rows = "".join(
        f"<STMTTRN><DTPOSTED>{day}<TRNAMT>{amount}<FITID>{day}{amount}{text[-4:]}<MEMO>{text}"
        "</STMTTRN>"
        for day, amount, text in lines
    )
    content = f"<OFX><CCSTMTRS><CURDEF>BRL{rows}</CCSTMTRS></OFX>".encode()
    done = api.post(
        "/finance/imports",
        data={"account_id": card},
        files={"file": ("fatura.ofx", content)},
        headers=WEB,
    )
    assert done.status_code in {200, 201}, done.text
    return done.json()


def test_one_purchase_in_several_categories_counts_in_each(api: TestClient) -> None:
    account = sign_up(api)
    wine = subcategory(api, "Lazer", "Vinho", is_fixed=False)
    entry = create(
        api,
        {
            "base": base(account, "-200.00"),
            "category_id": category(api, "Mercado"),
            "parts": [
                {"category_id": category(api, "Lazer"), "subcategory_id": wine, "amount": "50.00"},
                {"category_id": category(api, "Pets"), "amount": "30.00"},
            ],
        },
    )
    assert totals(api) == {"Mercado": "120.00", "Lazer": "50.00", "Pets": "30.00"}
    assert flow(api) == ("0.00", "200.00")
    parts = read(api, entry)["transaction"]["parts"]
    assert [(p["amount"], p["subcategory_id"]) for p in parts] == [("50.00", wine), ("30.00", None)]
    # A busca por categoria acha a compra pela parte.
    pets = category(api, "Pets")
    listed = api.get(f"/finance/transactions?month=2026-11&category_id={pets}", headers=WEB).json()
    assert [t["id"] for t in listed] == [entry]
    # Apagar a categoria leva a parte para a de sobra; a soma não muda.
    assert api.delete(f"/finance/categories/{pets}", headers=WEB).status_code == 204
    assert totals(api) == {"Mercado": "120.00", "Lazer": "50.00", "Outros": "30.00"}


def test_the_parts_shrink_with_my_share_and_never_lose_a_cent(api: TestClient) -> None:
    account = sign_up(api)
    entry = create(
        api,
        {
            "base": base(account, "-100.00"),
            "category_id": category(api, "Mercado"),
            "parts": [
                {"category_id": category(api, "Lazer"), "amount": "33.33"},
                {"category_id": category(api, "Pets"), "amount": "33.33"},
            ],
            "people": [
                {"who": "Bia", "amount": "33.35", "remind_on": "2026-12-01"},
                {"who": "Caio", "amount": "33.32", "remind_on": "2026-12-02"},
            ],
        },
    )
    found = totals(api)
    assert found == {"Mercado": "11.11", "Lazer": "11.11", "Pets": "11.11"}
    assert flow(api) == ("0.00", "33.33")
    assert [(p["who"], p["amount"]) for p in read(api, entry)["people"]] == [
        ("Bia", "33.35"),
        ("Caio", "33.32"),
    ]


def test_each_person_pays_their_own_part(api: TestClient) -> None:
    account = sign_up(api)
    people = [
        {"who": "Bia", "amount": "40.00", "remind_on": "2026-12-01"},
        {"who": "Caio", "amount": "60.00", "remind_on": "2026-12-02"},
    ]
    create(api, {"base": base(account, "-150.00", "Jantar"), "people": people})
    owed = api.get("/finance/receivables", headers=WEB).json()["open"]
    assert [(o["who"], o["amount"]) for o in owed] == [("Bia", "40.00"), ("Caio", "60.00")]
    # A Bia manda mais do que deve: só a parte dela é ligada ao jantar.
    pix = spend(api, account, "100.00", "Pix", day="2026-11-12")
    url = f"/finance/receivables/{owed[0]['id']}/received"
    assert api.put(url, json={"income_id": pix}, headers=WEB).status_code == 204
    [caio] = api.get("/finance/receivables", headers=WEB).json()["open"]
    assert (caio["who"], caio["amount"]) == ("Caio", "60.00")
    assert flow(api) == ("60.00", "50.00")
    # Desistir do Caio devolve só a parte dele ao gasto, e dá para voltar atrás.
    given = f"/finance/receivables/{caio['id']}/given-up"
    gone = api.put(given, headers=WEB)
    assert gone.status_code == 204, gone.text
    assert flow(api) == ("60.00", "110.00")
    assert api.delete(given, headers=WEB).status_code == 204
    assert flow(api) == ("60.00", "50.00")


def test_several_links_at_once_in_both_directions(api: TestClient) -> None:
    account = sign_up(api)
    dinner = spend(api, account, "-300.00", "Jantar", "Lazer")
    one, two = (spend(api, account, "100.00", f"Pix {n}") for n in ("Bia", "Caio"))
    links = [{"other_id": one, "amount": "100.00"}, {"other_id": two, "amount": "50.00"}]
    assert save(api, dinner, category_id=category(api, "Lazer"), links=links).status_code == 204
    assert flow(api) == ("50.00", "150.00")
    assert {(k["other"]["id"], k["amount"]) for k in read(api, dinner)["links"]} == {
        (one, "100.00"),
        (two, "50.00"),
    }
    # Pelo outro lado: a mesma entrada paga também o táxi; a ligação do jantar continua.
    taxi = spend(api, account, "-50.00", "Táxi", "Transporte")
    both = [{"other_id": dinner, "amount": "50.00"}, {"other_id": taxi, "amount": None}]
    assert save(api, two, links=both).status_code == 204
    assert flow(api) == ("0.00", "150.00")
    # Sem `links`, nada muda; lista vazia desfaz.
    assert save(api, two).status_code == 204
    assert len(read(api, two)["links"]) == 2
    assert save(api, two, links=[]).status_code == 204
    assert read(api, two)["links"] == []


def test_a_refused_change_saves_nothing(api: TestClient) -> None:
    account = sign_up(api)
    entry = spend(api, account, "-100.00", "Mercado", "Mercado")
    home, fun = category(api, "Mercado"), category(api, "Lazer")
    too_much = [{"category_id": fun, "amount": "100.00"}]
    refused = save(api, entry, title="Feira", category_id=home, parts=too_much)
    assert refused.status_code == 422
    assert read(api, entry)["transaction"]["title"] is None
    ok = [{"category_id": fun, "amount": "10.00"}]
    assert save(api, entry, parts=ok).status_code == 422  # falta a do resto
    income = [{"category_id": category(api, "Salário"), "amount": "10.00"}]
    assert save(api, entry, category_id=home, parts=income).status_code == 422
    other = subcategory(api, "Lazer", "Cinema")
    assert save(api, entry, category_id=home, subcategory_id=other).status_code == 409


def test_the_amount_of_a_typed_entry_changes_with_its_parts_and_people(api: TestClient) -> None:
    account = sign_up(api)
    home, fun = category(api, "Mercado"), category(api, "Lazer")
    entry = create(
        api,
        {
            "base": base(account, "-100.00"),
            "category_id": home,
            "parts": [{"category_id": fun, "amount": "90.00"}],
            "people": [{"who": "Bia", "amount": "50.00", "remind_on": "2026-12-01"}],
        },
    )
    done = save(
        api,
        entry,
        base=base(account, "-40.00"),
        category_id=home,
        parts=[{"category_id": fun, "amount": "10.00"}],
        people=[{"who": "Bia", "amount": "20.00", "remind_on": "2026-12-01"}],
    )
    assert done.status_code == 204, done.text
    assert totals(api) == {"Mercado": "15.00", "Lazer": "5.00"}


def test_a_transfer_takes_the_parts_away(api: TestClient) -> None:
    account = sign_up(api)
    other = {"name": "Outra", "institution": "itau", "kind": "checking"}
    other |= {"opening_balance": "0.00", "opening_date": "2026-01-01"}
    second = api.post("/finance/accounts", json=other, headers=WEB).json()["id"]
    out = create(
        api,
        {
            "base": base(account, "-100.00", "Pix"),
            "category_id": category(api, "Mercado"),
            "parts": [{"category_id": category(api, "Lazer"), "amount": "10.00"}],
        },
    )
    back = spend(api, second, "100.00", "Pix")
    body = {"outgoing": out, "incoming": back}
    linked = api.post("/finance/transfers", json=body, headers=WEB)
    assert linked.status_code == 201, linked.text
    assert read(api, out)["transaction"]["parts"] == []
    assert flow(api) == ("0.00", "0.00")


def test_card_installments_are_projected_and_the_invoice_does_not_repeat_them(
    api: TestClient,
) -> None:
    sign_up(api)
    card = new_card(api)
    entry = create(
        api,
        {
            "base": base(card, "-100.00", "Aspirador"),
            "repeat": {"kind": "installments", "count": 3},
        },
    )
    found = read(api, entry)["transaction"]
    assert (found["title"], found["amount"], found["installment"]) == (
        "Aspirador",
        "-33.34",
        {"number": 1, "total": 3},
    )

    def january() -> list[str]:
        url = f"/finance/cards/{card}/invoice?month=2027-01"
        return [p["amount"] for p in api.get(url, headers=WEB).json()["projected"]]

    assert len(january()) == 1
    # A fatura traz a 1ª com outro texto: é a mesma compra, e a projeção segue uma só.
    lines = [("20261111", "-33.34", "MAGAZINE XYZ PARC 01/03"), ("20261112", "-9.90", "PADARIA")]
    done = import_card(api, card, lines)
    assert (done["inserted"], done["recurring_skipped"]) == (1, 1)
    assert len(january()) == 1
    # A 2ª entra e ocupa o lugar da prevista.
    done = import_card(api, card, [("20261210", "-33.33", "MAGAZINE XYZ PARC 02/03")])
    assert done["inserted"] == 1
    assert january() == []
    assert read(api, entry)["transaction"]["title"] == "Aspirador"


def test_an_invoice_that_starts_at_the_second_installment(api: TestClient) -> None:
    sign_up(api)
    card = new_card(api)
    body = {"base": base(card, "-90.00", "Tênis"), "repeat": {"kind": "installments", "count": 3}}
    create(api, body)
    import_card(api, card, [("20261210", "-30.00", "LOJA 02/03")])
    url = f"/finance/cards/{card}/invoice?month=2027-02"
    projected = api.get(url, headers=WEB).json()["projected"]
    assert [(p["number"], p["amount"]) for p in projected] == [(3, "-30.00")]


def test_installments_outside_a_card_become_a_model_with_an_end(api: TestClient) -> None:
    account = sign_up(api)
    create(
        api,
        {
            "base": base(account, "-1000.00", "Curso"),
            "repeat": {"kind": "installments", "count": 10, "number": 4},
        },
    )
    [model] = api.get("/finance/recurring", headers=WEB).json()
    assert (model["amount"], model["start"], model["end"]) == ("-100.00", "2026-11", "2027-05")


def test_every_month_starts_with_this_one_already_posted(api: TestClient) -> None:
    account = sign_up(api)
    entry = create(
        api,
        {
            "base": base(account, "-39.90", "Streaming"),
            "category_id": category(api, "Assinaturas"),
            "is_fixed": True,
            "repeat": {"kind": "every", "months": 1},
        },
    )
    assert read(api, entry)["transaction"]["is_fixed"] is True
    month = api.get("/finance/recurring/due?month=2026-11", headers=WEB).json()
    assert [(o["state"], o["transaction_id"]) for o in month] == [("posted", entry)]


def test_a_typed_purchase_is_not_imported_again(api: TestClient) -> None:
    sign_up(api)
    card = new_card(api)
    spend(api, card, "-50.00", "Farmácia", "Saúde")
    lines = [("20261111", "-50.00", "DROGARIA 123"), ("20261111", "-50.01", "OUTRA LOJA")]
    done = import_card(api, card, lines)
    assert (done["inserted"], done["recurring_skipped"]) == (1, 1)


def test_subcategories_and_what_each_category_is_for(api: TestClient) -> None:
    account = sign_up(api)
    found = {c["name"]: c["nature"] for c in api.get("/finance/categories", headers=WEB).json()}
    assert (found["Mercado"], found["Lazer"], found["Salário"]) == ("essential", "lifestyle", None)
    food = category(api, "Alimentação")
    url = f"/finance/categories/{food}/nature"
    assert api.put(url, json={"nature": "essential"}, headers=WEB).status_code == 204
    salary = f"/finance/categories/{category(api, 'Salário')}/nature"
    assert api.put(salary, json={"nature": "essential"}, headers=WEB).status_code == 409

    sub = subcategory(api, "Alimentação", "Entrega", nature="lifestyle")
    again = {"category_id": food, "name": "ENTREGA"}
    assert api.post("/finance/subcategories", json=again, headers=WEB).status_code == 409
    entry = spend(api, account, "-30.00", "Lanche", "Alimentação")
    assert save(api, entry, category_id=food, subcategory_id=sub).status_code == 204
    # Trocar a categoria pela lista tira a subcategoria, que era da outra.
    moved = {"category_id": category(api, "Lazer")}
    api.patch(f"/finance/transactions/{entry}", json=moved, headers=WEB)
    assert read(api, entry)["transaction"]["subcategory_id"] is None
    assert save(api, entry, category_id=food, subcategory_id=sub).status_code == 204
    assert api.delete(f"/finance/subcategories/{sub}", headers=WEB).status_code == 204
    now = read(api, entry)["transaction"]
    assert (now["category_id"], now["subcategory_id"]) == (food, None)


def test_the_export_has_the_parts_and_the_subcategories(api: TestClient) -> None:
    account = sign_up(api)
    subcategory(api, "Lazer", "Cinema")
    body = {
        "base": base(account, "-100.00"),
        "category_id": category(api, "Mercado"),
        "parts": [{"category_id": category(api, "Lazer"), "amount": "10.00"}],
        "people": [{"who": "Bia", "amount": "20.00", "remind_on": "2026-12-01"}],
    }
    create(api, body)
    out = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()["finance"]
    assert out["transactions"][0]["parts"][0]["amount"] == "10.00"
    assert (out["subcategories"][0]["name"], out["receivables"][0]["share"]) == ("Cinema", "20.00")


def test_several_entries_change_at_once_or_not_at_all(api: TestClient) -> None:
    account = sign_up(api)
    one = spend(api, account, "-10.00", "Pão", "Mercado")
    two = spend(api, account, "-20.00", "Suco")
    api.put(f"/finance/transactions/{one}/marks", json={"tags": ["casa"]}, headers=WEB)
    sub = subcategory(api, "Lazer", "Cinema")
    fun = category(api, "Lazer")

    def change(ids: list[str], **body: object) -> int:
        url = f"{URL}/several"
        return api.put(url, json={"ids": ids, **body}, headers=WEB).status_code

    assert change([one, two], category_id=fun, subcategory_id=sub, add_tags=["Viagem"]) == 204
    first, second = (read(api, e)["transaction"] for e in (one, two))
    assert (first["category_id"], first["subcategory_id"]) == (fun, sub)
    assert (first["tags"], second["tags"]) == (["casa", "Viagem"], ["Viagem"])
    # O que não foi pedido fica como estava.
    assert (first["reconciled"], first["is_fixed"]) == (False, None)
    assert change([one, two], reconciled=True, is_fixed=True) == 204
    assert read(api, two)["transaction"]["category_id"] == fun

    # Uma recusa desfaz todas: 5 etiquetas é o teto, e a subcategoria precisa da categoria dela.
    assert change([two, one], add_tags=["a", "b", "c", "d"]) == 422
    assert read(api, two)["transaction"]["tags"] == ["Viagem"]
    assert change([one], category_id=category(api, "Mercado"), subcategory_id=sub) == 409
    assert change([one], subcategory_id=sub) == 422
    income = spend(api, account, "5.00", "Pix")
    assert change([one, income], category_id=fun) == 409
    assert change([one]) == 422
    assert change([]) == 422

    sign_up(api, "bia@example.com")
    assert change([one], reconciled=False) == 404


BEFORE = ("id", "category_id", "category_source", "subcategory_id", "is_fixed", "reconciled")


def before(api: TestClient, *entries: str) -> list[dict[str, object]]:
    found = [read(api, entry)["transaction"] for entry in entries]
    return [{key: item[key] for key in (*BEFORE, "tags", "title")} for item in found]


def test_the_last_change_can_be_undone(api: TestClient) -> None:
    account = sign_up(api)
    one = spend(api, account, "-10.00", "Pão", "Mercado")
    two = spend(api, account, "-20.00", "Suco")
    old = before(api, one, two)
    body = {
        "ids": [one, two],
        "category_id": category(api, "Lazer"),
        "subcategory_id": subcategory(api, "Lazer", "Cinema"),
        "add_tags": ["Viagem"],
        "is_fixed": True,
        "reconciled": True,
    }
    assert api.put(f"{URL}/several", json=body, headers=WEB).status_code == 204
    assert before(api, one, two) != old

    def undo(items: list[dict[str, object]]) -> int:
        return api.put(f"{URL}/fields", json={"items": items}, headers=WEB).status_code

    changed = before(api, one, two)
    # Subcategoria de outra categoria: nada muda, nem o que vinha antes na lista.
    wrong = {**old[1], "category_id": old[0]["category_id"]}
    assert undo([old[0], {**wrong, "subcategory_id": body["subcategory_id"]}]) == 409
    assert before(api, one, two) == changed
    assert undo(old) == 204
    assert before(api, one, two) == old

    sign_up(api, "bia@example.com")
    assert undo(old) == 404


def test_each_entry_says_what_it_is_linked_to(api: TestClient) -> None:
    account = sign_up(api)
    other = {
        "name": "Outra",
        "institution": "nubank",
        "kind": "checking",
        "opening_balance": "0.00",
        "opening_date": "2026-01-01",
    }
    second = str(api.post("/finance/accounts", json=other, headers=WEB).json()["id"])
    expense = spend(api, account, "-100.00", "Mercado", "Mercado")
    income = spend(api, account, "60.00", "Pix", day="2026-12-02")
    out = spend(api, account, "-30.00", "Envio")
    into = spend(api, second, "30.00", "Recebido")
    links = [{"other_id": income, "amount": "40.00"}]
    home = category(api, "Mercado")
    assert save(api, expense, category_id=home, links=links).status_code == 204
    pair = {"outgoing": out, "incoming": into}
    assert api.post("/finance/transfers", json=pair, headers=WEB).status_code == 201

    def links_of(query: str) -> set[tuple[str, str, str, str]]:
        found = api.get(f"/finance/entry-links?{query}", headers=WEB)
        assert found.status_code == 200, found.text
        return {
            (i["transaction_id"], i["kind"], i["other"]["id"], i["amount"]) for i in found.json()
        }

    november = {
        (expense, "refund", income, "40.00"),
        (out, "transfer", into, "30.00"),
        (into, "transfer", out, "30.00"),
    }
    assert links_of("month=2026-11") == november
    december = {(income, "refund", expense, "40.00")}
    assert links_of("month=2026-12") == december
    assert links_of("month=2026-11&whole_year=true") == november | december

    sign_up(api, "bia@example.com")
    assert links_of("month=2026-11&whole_year=true") == set()


def test_another_person_sees_and_changes_nothing(api: TestClient) -> None:
    account = sign_up(api)
    entry = spend(api, account, "-100.00", "Mercado", "Mercado")
    sub = subcategory(api, "Lazer", "Cinema")
    theirs = category(api, "Lazer")
    mine = sign_up(api, "bia@example.com")
    assert api.get(f"{URL}/{entry}", headers=WEB).status_code == 404
    assert save(api, entry).status_code == 404
    assert api.post(URL, json={"base": base(account, "-1.00")}, headers=WEB).status_code == 404
    assert (
        api.put(f"/finance/subcategories/{sub}", json={"name": "x"}, headers=WEB).status_code == 404
    )
    assert api.delete(f"/finance/subcategories/{sub}", headers=WEB).status_code == 404
    url = f"/finance/categories/{theirs}/nature"
    assert api.put(url, json={"nature": None}, headers=WEB).status_code == 404
    own = spend(api, mine, "-10.00", "Pão", "Mercado")
    home = category(api, "Mercado")
    part = [{"category_id": theirs, "amount": "1.00"}]
    assert save(api, own, category_id=home, parts=part).status_code == 404
    assert save(api, own, category_id=home, subcategory_id=sub).status_code == 404
    link = [{"other_id": entry, "amount": None}]
    assert save(api, own, category_id=home, links=link).status_code == 404


def test_who_owed_everything_paid_a_little_more(api: TestClient) -> None:
    """79,90 pagos por alguém e 80,00 de volta: quita a dívida, e os 0,10 são troco."""
    account = sign_up(api)
    person = {"who": "Bia", "amount": "79.90", "remind_on": "2026-12-01"}
    bill = create(api, {"base": base(account, "-79.90", "Internet"), "people": [person]})
    pix = create(api, {"base": base(account, "80.00", "Pix de Bia")})
    link = {"other_id": pix, "amount": "79.90", "who": "Bia"}
    assert save(api, bill, links=[link], people=[]).status_code == 204

    found = read(api, bill)
    assert found["people"] == []
    assert [x["amount"] for x in found["links"]] == ["79.90"]
    assert api.get("/finance/receivables", headers=WEB).json()["open"] == []
