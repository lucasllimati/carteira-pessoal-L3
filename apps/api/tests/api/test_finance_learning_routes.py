"""Regras que aprendem (Finanças, etapa 5): o que a regra põe além da categoria, a tabela
colada, a categoria de sempre, a planilha da pessoa, somas e isolamento. Dados sintéticos."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def account(api: TestClient, name: str = "Conta Inter") -> str:
    body = {"name": name, "institution": "inter", "opening_date": "2026-01-01"}
    return str(ok(api.post("/finance/accounts", json=body, headers=WEB), 201)["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def spend(api: TestClient, bank: str, amount: str, text: str, on: str = "2026-11-05", **more: Any):  # type: ignore[no-untyped-def]
    body = {"account_id": bank, "posted_on": on, "amount": amount, "description": text} | more
    return str(ok(api.post("/finance/transactions", json=body, headers=WEB), 201)["id"])


def rows(api: TestClient, month: str = "2026-11") -> dict[str, dict[str, Any]]:
    found = ok(api.get("/finance/transactions", params={"month": month}, headers=WEB))
    return {t["id"]: t for t in found}


def rule(api: TestClient, **body: Any) -> dict[str, Any]:
    return ok(api.post("/finance/rules/manual", json=body, headers=WEB), 201)  # type: ignore[no-any-return]


def subcategory(api: TestClient, category: str, name: str) -> str:
    body = {"category_id": category, "name": name}
    return str(ok(api.post("/finance/subcategories", json=body, headers=WEB), 201)["id"])


def sheet(
    api: TestClient, bank: str, text: str, mapping: dict[str, Any], *, preview: bool, **form: str
) -> dict[str, Any]:
    url = "/finance/imports/preview" if preview else "/finance/imports"
    data = {"account_id": bank, "mapping": json.dumps(mapping)} | form
    files = {"file": ("compras.csv", text.encode(), "text/csv")}
    return ok(api.post(url, data=data, files=files, headers=WEB), 200 if preview else 201)  # type: ignore[no-any-return]


def ofx(*lines: tuple[str, str, str]) -> bytes:
    body = "".join(
        f"<STMTTRN><DTPOSTED>{day}<TRNAMT>{amount}<FITID>{day}{amount}{memo}<MEMO>{memo}</STMTTRN>"
        for day, amount, memo in lines
    )
    head = "<OFX><STMTRS><CURDEF>BRL<BANKACCTFROM><ACCTID>12345-6</BANKACCTFROM>"
    return f"{head}<BANKTRANLIST>{body}</BANKTRANLIST></STMTRS></OFX>".encode()


def statement(
    api: TestClient, bank: str, *lines: tuple[str, str, str], preview: bool = False
) -> dict[str, Any]:
    url = "/finance/imports/preview" if preview else "/finance/imports"
    files = {"file": ("e.ofx", ofx(*lines), "application/octet-stream")}
    response = api.post(url, data={"account_id": bank}, files=files, headers=WEB)
    return ok(response, 200 if preview else 201)  # type: ignore[no-any-return]


# --- O que a regra põe ------------------------------------------------------------------


def test_a_rule_also_names_tags_and_checks(api: TestClient) -> None:
    sign_up(api)
    bank, fun = account(api), categories(api)["Lazer"]
    games = subcategory(api, fun, "Jogos")
    old = spend(api, bank, "-30.00", "DL*GOOGLE PLAY")

    rule(
        api,
        pattern="dl*google",
        category_id=fun,
        subcategory_id=games,
        title="Google Play",
        tags=["jogos"],
        reconciled=True,
    )
    new = spend(api, bank, "-40.00", "DL*GOOGLE PLAY")
    statement(api, bank, ("20261110", "-50.00", "DL*GOOGLE PLAY"))

    found = rows(api)
    assert len(found) == 3
    for item in found.values():
        assert item["title"] == "Google Play"
        assert (item["category_id"], item["subcategory_id"]) == (fun, games)
        assert (item["tags"], item["reconciled"]) == (["jogos"], True)
    assert {old, new} <= set(found)


def test_what_the_person_wrote_stays(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    mine = spend(api, bank, "-30.00", "DL*GOOGLE PLAY", category_id=names["Compras"])
    url = f"/finance/transactions/{mine}"
    ok(api.put(f"{url}/title", json={"title": "Presente"}, headers=WEB), 204)
    ok(api.put(f"{url}/marks", json={"tags": ["Ana"], "reconciled": False}, headers=WEB), 204)

    rule(api, pattern="dl*google", category_id=names["Lazer"], title="Google", tags=["ana", "app"])

    item = rows(api)[mine]
    assert (item["title"], item["category_id"]) == ("Presente", names["Compras"])
    assert item["tags"] == ["Ana", "app"]


def test_a_new_name_replaces_only_the_one_the_rule_gave(api: TestClient) -> None:
    sign_up(api)
    bank, fun = account(api), categories(api)["Lazer"]
    given, own = spend(api, bank, "-1.00", "LOJA AZUL"), spend(api, bank, "-2.00", "LOJA AZUL")
    ok(api.put(f"/finance/transactions/{own}/title", json={"title": "Minha"}, headers=WEB), 204)
    made = rule(api, pattern="loja azul", category_id=fun, title="Azul")

    body = {"pattern": "loja azul", "category_id": fun, "title": "Loja Azul"}
    ok(api.put(f"/finance/rules/{made['rule_id']}", json=body, headers=WEB))

    found = rows(api)
    assert (found[given]["title"], found[own]["title"]) == ("Loja Azul", "Minha")


def test_the_subcategory_has_to_be_of_the_category(api: TestClient) -> None:
    sign_up(api)
    names = categories(api)
    account(api)
    games = subcategory(api, names["Lazer"], "Jogos")
    body = {"pattern": "loja", "category_id": names["Compras"], "subcategory_id": games}
    assert api.post("/finance/rules/manual", json=body, headers=WEB).status_code == 409

    rule(api, pattern="loja", category_id=names["Lazer"], subcategory_id=games)
    ok(api.delete(f"/finance/subcategories/{games}", headers=WEB), 204)
    [kept] = api.get("/finance/rules", headers=WEB).json()
    assert (kept["category_id"], kept["subcategory_id"]) == (names["Lazer"], None)


def test_apply_to_similar_takes_the_details_along(api: TestClient) -> None:
    sign_up(api)
    bank, fun = account(api), categories(api)["Lazer"]
    first, second = spend(api, bank, "-1.00", "LOJA AZUL"), spend(api, bank, "-2.00", "LOJA AZUL")
    ok(api.put(f"/finance/transactions/{first}/title", json={"title": "Azul"}, headers=WEB), 204)

    body = {"transaction_id": first, "category_id": fun, "details": True}
    ok(api.post("/finance/rules", json=body, headers=WEB), 201)

    assert rows(api)[second]["title"] == "Azul"


# --- A categoria de sempre --------------------------------------------------------------


def test_the_usual_category_comes_alone_and_can_be_undone(api: TestClient) -> None:
    sign_up(api)
    bank, food = account(api), categories(api)["Alimentação"]
    for day in ("2026-10-05", "2026-11-05"):
        spend(api, bank, "-20.00", "CANTINA DA ESQUINA", day, category_id=food)

    line = ("20261110", "-22.00", "CANTINA DA ESQUINA")
    [seen] = statement(api, bank, line, preview=True)["rows"]
    done = statement(api, bank, line)

    assert (seen["category_id"], seen["automatic"]) == (food, True)
    assert (done["categorized"], done["automatic"]) == (1, 1)
    [item] = [t for t in rows(api).values() if t["amount"] == "-22.00"]
    assert (item["category_id"], item["category_source"]) == (food, "auto")

    url = f"/finance/transactions/{item['id']}"
    ok(api.patch(url, json={"category_id": None}, headers=WEB), 204)
    after = rows(api)[item["id"]]
    assert (after["category_id"], after["category_source"]) == (None, None)


def test_the_app_does_not_guess_when_it_is_not_sure(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    spend(api, bank, "-1.00", "UMA VEZ SO", category_id=names["Lazer"])
    spend(api, bank, "-1.00", "ORA UM", category_id=names["Lazer"])
    spend(api, bank, "-1.00", "ORA UM", category_id=names["Compras"])
    for _ in range(3):
        spend(api, bank, "-1.00", "PIX ENVIADO", category_id=names["Lazer"])

    texts = ("UMA VEZ SO", "ORA UM", "PIX ENVIADO")
    done = statement(api, bank, *(("20261120", "-9.00", text) for text in texts))

    assert (done["inserted"], done["automatic"]) == (3, 0)


def test_a_rule_takes_the_place_of_the_usual_category(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    for _ in range(2):
        spend(api, bank, "-1.00", "CANTINA AZUL", category_id=names["Alimentação"])
    statement(api, bank, ("20261110", "-22.00", "CANTINA AZUL"))

    made = rule(api, pattern="cantina", category_id=names["Lazer"])

    [item] = [t for t in rows(api).values() if t["amount"] == "-22.00"]
    assert made["recategorized"] == 1
    assert (item["category_id"], item["category_source"]) == (names["Lazer"], "rule")


# --- A tabela colada --------------------------------------------------------------------

TABLE = "\n".join(
    [
        "Palavra-chave\tCategoria\tSubcategoria\tLoja\tEtiqueta",
        "uber\ttransporte\tAplicativo\tUber\tcarro",
        "petz\tBichos\t\t\t",
        "UBER\tLazer\t\t\t",
        "x\tLazer\t\t\t",
        "ifood\tAlimentação\t\t\t",
        "farol\t\t\t\t",
    ]
)


def test_a_pasted_table_becomes_rules(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    rule(api, pattern="ifood", category_id=names["Lazer"])
    trip = spend(api, bank, "-25.00", "UBER TRIP 123")
    pets = spend(api, bank, "-80.00", "PETZ LOJA 9")

    seen = ok(api.post("/finance/rules/table/preview", json={"text": TABLE}, headers=WEB))

    assert [line["status"] for line in seen["lines"]] == [
        "new_category",
        "new_category",
        "repeated",
        "invalid",
        "exists",
        "invalid",
    ]
    assert seen["new_categories"] == ["transporte / Aplicativo", "Bichos"]
    assert seen["changed"] == 2
    assert len(api.get("/finance/rules", headers=WEB).json()) == 1  # a prévia não grava

    made = ok(
        api.post(
            "/finance/rules/table", json={"text": TABLE, "create_categories": True}, headers=WEB
        ),
        201,
    )
    assert made == {"created": 2, "recategorized": 2}
    found = rows(api)
    assert (found[trip]["title"], found[trip]["tags"]) == ("Uber", ["carro"])
    assert found[trip]["category_id"] == names["Transporte"]
    assert found[trip]["subcategory_id"] is not None
    assert found[pets]["category_id"] == categories(api)["Bichos"]

    # De novo: nada muda.
    again = ok(api.post("/finance/rules/table", json={"text": TABLE}, headers=WEB), 201)
    assert again == {"created": 0, "recategorized": 0}


def test_without_the_ok_no_category_is_created(api: TestClient) -> None:
    sign_up(api)
    account(api)
    made = ok(api.post("/finance/rules/table", json={"text": "petz;Bichos"}, headers=WEB), 201)
    assert made["created"] == 0
    assert "Bichos" not in categories(api)
    for text in (" \n ", "a;Lazer\n" * 501):
        response = api.post("/finance/rules/table/preview", json={"text": text}, headers=WEB)
        assert response.status_code == 422


# --- A regra que envelheceu -------------------------------------------------------------


def test_the_screen_knows_when_the_choice_differs_from_the_rule(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    rule(api, pattern="mercado azul", category_id=names["Mercado"])
    first = spend(api, bank, "-1.00", "MERCADO AZUL", category_id=names["Pets"])
    assert api.get("/finance/rules/differences", headers=WEB).json() == []

    spend(api, bank, "-2.00", "MERCADO AZUL", category_id=names["Pets"])
    [found] = ok(api.get("/finance/rules/differences", headers=WEB))
    assert (found["category_id"], found["times"]) == (names["Pets"], 2)
    assert found["rule"]["pattern"] == "MERCADO AZUL"
    assert ok(api.get(f"/finance/entries/{first}", headers=WEB))["rule"] == found["rule"]


# --- A planilha da pessoa ---------------------------------------------------------------

MINE = {
    "date": "Data",
    "description": "Compra",
    "amount": "Valor",
    "invert": True,
    "category": "Categoria",
    "subcategory": "Sub",
    "title": "Loja",
    "installment": "Parcela",
    "installments": "Total",
}
SHEET = (
    "Data;Compra;Valor;Categoria;Sub;Loja;Parcela;Total\n"
    "05/11/2026;TENIS NOVO;100,00;compras;Roupas;Loja X;2;10\n"
    "06/11/2026;PADARIA;12,00;Alimentação;;Pão Quente;;\n"
    "07/11/2026;AQUARIO;50,00;Bichos;;;;\n"
)


def test_the_persons_sheet_brings_what_they_wrote(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)

    seen = sheet(api, bank, SHEET, MINE, preview=True)
    assert seen["new_categories"] == ["compras / Roupas", "Bichos"]
    assert [row["category_name"] for row in seen["rows"]] == ["", "", "Bichos"]
    assert "Bichos" not in categories(api)

    done = sheet(api, bank, SHEET, MINE, preview=False, create_categories="true")
    assert (done["inserted"], done["categorized"]) == (3, 3)
    found = {t["title"]: t for t in rows(api).values()}
    shoes = found["Loja X"]
    assert shoes["installment"] == {"number": 2, "total": 10}
    assert (shoes["category_id"], shoes["category_source"]) == (names["Compras"], "manual")
    assert shoes["subcategory_id"] is not None
    assert found[None]["category_id"] == categories(api)["Bichos"]
    # O mesmo arquivo com uma linha a mais: só ela entra.
    more = SHEET + "08/11/2026;CINEMA;30,00;Lazer;;;;\n"
    assert sheet(api, bank, more, MINE, preview=False)["inserted"] == 1


def test_what_is_already_there_is_completed_not_repeated(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    statement(
        api, bank, ("20261106", "-12.00", "PADARIA SP 01"), ("20261109", "-50.00", "AQUA LTDA")
    )

    done = sheet(api, bank, SHEET, MINE, preview=False)

    # O de 50,00 é de outro dia: pode ser outra compra, então entra.
    assert (done["inserted"], done["recurring_skipped"], done["completed"]) == (2, 1, 1)
    [bread] = [t for t in rows(api).values() if t["amount"] == "-12.00"]
    assert (bread["title"], bread["description"]) == ("Pão Quente", "PADARIA SP 01")
    assert (bread["category_id"], bread["category_source"]) == (names["Alimentação"], "manual")


def test_the_statement_after_the_sheet_does_not_repeat_either(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    sheet(api, bank, SHEET, MINE, preview=False)

    done = statement(
        api, bank, ("20261106", "-12.00", "PADARIA SP 01"), ("20261107", "-12.00", "PADARIA SP 01")
    )

    assert (done["inserted"], done["recurring_skipped"]) == (1, 1)


# --- Somas ------------------------------------------------------------------------------


def test_two_payments_that_close_one_bill(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    dinner = spend(api, bank, "-100.00", "JANTAR DE SEXTA")
    ana = spend(api, bank, "37.00", "PIX RECEBIDO - ANA", "2026-11-06")
    bia = spend(api, bank, "63.00", "PIX RECEBIDO - BIA", "2026-11-07")

    found = ok(api.get("/finance/reconciliation", params={"month": "2026-11"}, headers=WEB))
    [item] = found["sums"]
    assert (item["expense"]["id"], set(item["income_ids"])) == (dinner, {ana, bia})

    body = {"expense_id": dinner, "income_ids": item["income_ids"]}
    ok(api.post("/finance/reimbursements/several", json=body, headers=WEB), 204)
    after = ok(api.get("/finance/reconciliation", params={"month": "2026-11"}, headers=WEB))
    assert (after["sums"], len(after["reimbursements"])) == ([], 2)
    # Uma já ligada: nenhuma muda.
    assert api.post("/finance/reimbursements/several", json=body, headers=WEB).status_code == 409


# --- Isolamento -------------------------------------------------------------------------


def test_another_person_reaches_nothing(api: TestClient) -> None:
    sign_up(api)
    bank, fun = account(api), categories(api)["Lazer"]
    games = subcategory(api, fun, "Jogos")
    expense, income = spend(api, bank, "-10.00", "LOJA"), spend(api, bank, "10.00", "PIX")
    for _ in range(2):
        spend(api, bank, "-1.00", "CANTINA AZUL", category_id=fun)
    made = rule(api, pattern="cantina", category_id=fun)

    sign_up(api, "bia@example.com")
    mine = categories(api)["Lazer"]
    other = account(api)
    assert ok(api.get("/finance/rules/differences", headers=WEB)) == []
    body = {"pattern": "loja", "category_id": mine, "subcategory_id": games}
    assert api.post("/finance/rules/manual", json=body, headers=WEB).status_code == 404
    url = f"/finance/rules/{made['rule_id']}"
    assert (
        api.put(url, json={"pattern": "loja", "category_id": mine}, headers=WEB).status_code == 404
    )
    several = {"expense_id": expense, "income_ids": [income]}
    response = api.post("/finance/reimbursements/several", json=several, headers=WEB)
    assert response.status_code == 404
    assert api.get(f"/finance/entries/{expense}", headers=WEB).status_code == 404
    # O costume de uma pessoa não categoriza os da outra.
    assert statement(api, other, ("20261110", "-22.00", "CANTINA AZUL"))["automatic"] == 0


def test_a_session_and_the_app_are_required(api: TestClient) -> None:
    api.cookies.clear()
    body = {"text": "a;b"}
    assert api.post("/finance/rules/table", json=body, headers=WEB).status_code == 401
    assert api.get("/finance/rules/differences", headers=WEB).status_code == 401
    sign_up(api)
    assert api.post("/finance/rules/table", json=body).status_code == 403
    assert api.post("/finance/rules/table/preview", json=body).status_code == 403
