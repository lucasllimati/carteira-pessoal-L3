"""Aba "Proventos" da planilha da carteira: baixar, editar, conferir e gravar."""

import io
import uuid
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.models import PortfolioRow
from carteira.adapters.persistence.repositories import IncomeRepository
from carteira.application.dedupe import income_fields, key_for
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
BUY = {
    "trade_date": "2020-03-10",
    "ticker": "HGLG11",
    "side": "buy",
    "quantity": "10",
    "unit_price": "150.25",
    "fees": "0",
    "currency": "BRL",
}
PER_SHARE = {
    "pay_date": "2021-02-12",
    "ex_date": "2021-01-29",
    "ticker": "HGLG11",
    "kind": "rendimento",
    "per_share": "1.10",
}
TOTAL = {
    "pay_date": "2021-05-20",
    "ticker": "ITSA4",
    "kind": "dividendo",
    "amount": "32.50",
    "quantity": "50",
}
COLUMNS = [
    "pagamento",
    "data_com",
    "ticker",
    "tipo",
    "valor_por_cota",
    "quantidade",
    "total",
    "moeda",
    "id",
]
TEMPLATE = "data;ticker;operacao;quantidade;preco;custos"
type Json = dict[str, object]
type Edit = Callable[[Worksheet], None]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def post(api: TestClient, path: str, body: dict[str, str]) -> str:
    response = api.post(path, json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def events(api: TestClient) -> dict[str, dict[str, str]]:
    found = api.get("/income", headers=WEB).json()["events"]
    return {str(event["id"]): event for event in found}


def download(api: TestClient, file_format: str = "xlsx") -> bytes:
    response = api.get("/trades/sheet", params={"file_format": file_format}, headers=WEB)
    assert response.status_code == 200, response.text
    return response.content


def edited(content: bytes, *, income: Edit | None = None, trades: Edit | None = None) -> bytes:
    book = load_workbook(io.BytesIO(content))
    if trades:
        trades(book["Compras e vendas"])
    if income:
        income(book["Proventos"])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def put(cell: str, value: object) -> Edit:
    def change(sheet: Worksheet) -> None:
        sheet[cell] = value

    return change


def preview(api: TestClient, content: bytes) -> Json:
    response = api.post("/trades/sheet/preview", files={"file": ("c.xlsx", content)}, headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def income_of(plan: Json) -> Json:
    income = plan["income"]
    assert isinstance(income, dict)
    return income


def counts(plan: Json) -> tuple[int, int, int, int]:
    groups = [plan[name]["total"] for name in ("updates", "creates", "missing")]  # type: ignore[index]
    return (*groups, plan["unchanged"])  # type: ignore[return-value]


def confirm(api: TestClient, content: bytes, plan: Json, status: int = 200, **fields: str) -> Json:
    response = api.post(
        "/trades/sheet",
        files={"file": ("c.xlsx", content)},
        data={"fingerprint": str(plan["fingerprint"]), **fields},
        headers=WEB,
    )
    assert response.status_code == status, response.text
    return response.json()  # type: ignore[no-any-return]


@pytest.fixture
def wallet(api: TestClient) -> dict[str, str]:
    """HGLG11 com provento por cota e ITSA4 com o total digitado."""
    sign_up(api)
    post(api, "/trades", BUY)
    return {
        "per_share": post(api, "/income", PER_SHARE),
        "total": post(api, "/income", TOTAL),
    }


@pytest.mark.usefixtures("wallet")
def test_the_second_tab_has_the_income(api: TestClient) -> None:
    book = load_workbook(io.BytesIO(download(api)))

    assert book.sheetnames == ["Compras e vendas", "Proventos"]
    rows = list(book["Proventos"].iter_rows(values_only=True))
    assert list(rows[0]) == COLUMNS
    assert [(r[2], r[3], r[4], r[5], r[6]) for r in rows[1:]] == [
        ("HGLG11", "rendimento", 1.1, 10, 11),
        ("ITSA4", "dividendo", None, 50, 32.5),
    ]


@pytest.mark.usefixtures("wallet")
def test_the_untouched_sheet_has_nothing_to_change(api: TestClient) -> None:
    plan = preview(api, download(api))

    assert counts(plan) == (0, 0, 0, 1)
    assert counts(income_of(plan)) == (0, 0, 0, 2)
    assert income_of(plan)["errors"] == []


def test_the_per_share_value_refits_the_total(api: TestClient, wallet: dict[str, str]) -> None:
    content = edited(download(api), income=put("E2", 2.5))
    plan = preview(api, content)

    [change] = income_of(plan)["updates"]["items"]  # type: ignore[index]
    assert change["before"]["per_share"] == "1.1"
    assert change["after"]["per_share"] == "2.5"
    assert change["after"]["amount"] is None  # só se sabe com a posição, ao gravar
    assert events(api)[wallet["per_share"]]["amount"] == "11.00"  # conferir não grava

    done = confirm(api, content, plan)

    assert (done["income_updated"], done["updated"]) == (1, 0)
    assert events(api)[wallet["per_share"]]["amount"] == "25.00"
    assert counts(income_of(preview(api, content))) == (0, 0, 0, 2)


def test_more_shares_in_the_first_tab_move_the_income(
    api: TestClient, wallet: dict[str, str]
) -> None:
    """Cotas e valor por cota mudam no mesmo arquivo: o total usa a posição nova."""
    content = edited(download(api), trades=put("D2", 100), income=put("E2", 2))
    plan = preview(api, content)
    confirm(api, content, plan)

    event = events(api)[wallet["per_share"]]
    assert (event["quantity"], event["amount"]) == ("100", "200.00")


def test_the_trade_alone_is_not_an_income_change(api: TestClient, wallet: dict[str, str]) -> None:
    content = edited(download(api), trades=put("D2", 100))
    plan = preview(api, content)
    assert counts(income_of(plan)) == (0, 0, 0, 2)

    confirm(api, content, plan)
    assert events(api)[wallet["per_share"]]["amount"] == "110.00"

    again = preview(api, content)  # o total do arquivo ficou velho, e tudo bem
    assert counts(income_of(again)) == (0, 0, 0, 2)
    assert again["fingerprint"] != plan["fingerprint"]


@pytest.mark.usefixtures("wallet")
def test_the_total_of_a_per_share_line_is_not_used(api: TestClient) -> None:
    """Mudar a quantidade ou o total de quem é por cota não vale: a tela avisa."""
    content = edited(download(api), income=put("F2", 999))
    income = income_of(preview(api, content))

    assert counts(income) == (0, 0, 0, 2)
    assert income["derived_ignored"] == 1


def test_a_per_share_line_can_become_a_total(api: TestClient, wallet: dict[str, str]) -> None:
    def change(sheet: Worksheet) -> None:
        sheet["E2"] = None
        sheet["G2"] = 13.37

    content = edited(download(api), income=change)
    confirm(api, content, preview(api, content))

    event = events(api)[wallet["per_share"]]
    assert (event["per_share"], event["amount"]) == (None, "13.37")


def test_total_dates_and_kind_change_in_place(api: TestClient, wallet: dict[str, str]) -> None:
    def change(sheet: Worksheet) -> None:
        sheet["A3"] = "21/05/2021"
        sheet["D3"] = "JCP"
        sheet["F3"] = None
        sheet["G3"] = "R$ 1.040,55"

    content = edited(download(api), income=change)
    confirm(api, content, preview(api, content))

    event = events(api)[wallet["total"]]
    assert [event[k] for k in ("pay_date", "kind", "quantity", "amount")] == [
        "2021-05-21",
        "jcp",
        None,
        "1040.55",
    ]


@pytest.mark.usefixtures("wallet")
def test_new_lines_enter_once(api: TestClient) -> None:
    def change(sheet: Worksheet) -> None:
        sheet.append(["12/03/2021", "26/02/2021", "HGLG11", "rendimento", 1.2])
        sheet.append(["20/08/2021", None, "ITSA4", "dividendo", None, None, 40, "BRL"])

    content = edited(download(api), income=change)
    plan = preview(api, content)
    assert counts(income_of(plan)) == (0, 2, 0, 2)

    assert confirm(api, content, plan)["income_created"] == 2

    assert sorted(e["amount"] for e in events(api).values()) == ["11.00", "12.00", "32.50", "40.00"]
    assert counts(income_of(preview(api, content))) == (0, 0, 0, 4)


@pytest.mark.usefixtures("wallet")
def test_per_share_without_shares_saves_nothing(api: TestClient) -> None:
    def change(sheet: Worksheet) -> None:
        sheet["G3"] = 50
        sheet.append(["12/03/2019", "26/02/2019", "HGLG11", "rendimento", 1.2])

    content = edited(download(api), income=change)
    refused = confirm(api, content, preview(api, content), status=422)

    assert "26/02/2019" in str(refused["detail"])
    assert "linha 4" in str(refused["detail"])
    assert sorted(e["amount"] for e in events(api).values()) == ["11.00", "32.50"]


def test_removed_lines_only_leave_when_asked(api: TestClient, wallet: dict[str, str]) -> None:
    content = edited(download(api), income=lambda sheet: sheet.delete_rows(3))
    plan = preview(api, content)
    assert counts(income_of(plan)) == (0, 0, 1, 1)
    assert income_of(plan)["can_delete_missing"] is True
    # Marcar a exclusão das compras não exclui provento.
    confirm(api, content, plan, status=422, delete_missing="true")

    assert confirm(api, content, plan, delete_missing_income="true")["income_deleted"] == 1

    assert set(events(api)) == {wallet["per_share"]}


@pytest.mark.usefixtures("wallet")
def test_without_the_tab_the_income_is_left_alone(api: TestClient) -> None:
    book = load_workbook(io.BytesIO(download(api)))
    del book["Proventos"]
    buffer = io.BytesIO()
    book.save(buffer)

    assert preview(api, buffer.getvalue())["income"] is None
    csv_plan = api.post(
        "/trades/sheet/preview", files={"file": ("c.csv", download(api, "csv"))}, headers=WEB
    ).json()
    assert csv_plan["income"] is None


def test_only_the_income_tab(api: TestClient, wallet: dict[str, str]) -> None:
    """Sem a aba de compras e vendas, elas não mudam nem aparecem como ausentes."""
    book = load_workbook(io.BytesIO(edited(download(api), income=put("G3", 33))))
    del book["Compras e vendas"]
    buffer = io.BytesIO()
    book.save(buffer)
    content = buffer.getvalue()
    sent = api.post("/imports", files={"file": ("c.xlsx", content)}, headers=WEB)
    assert sent.json()["code"] == "portfolio_sheet"

    plan = preview(api, content)
    assert counts(plan) == (0, 0, 0, 0)
    assert plan["can_delete_missing"] is False
    confirm(api, content, plan)

    assert events(api)[wallet["total"]]["amount"] == "33.00"


@pytest.mark.usefixtures("wallet")
def test_an_emptied_tab_never_offers_to_delete(api: TestClient) -> None:
    content = edited(download(api), income=lambda sheet: sheet.delete_rows(2, 5))
    income = income_of(preview(api, content))

    assert counts(income) == (0, 0, 2, 0)
    assert income["can_delete_missing"] is False


@pytest.mark.usefixtures("wallet")
@pytest.mark.parametrize(
    ("cell", "value"),
    [
        ("D3", "presente"),
        ("G3", "muito"),
        ("G3", None),
        ("G3", 0),
        ("G3", 10.123),
        ("A3", "31/02/2021"),
        ("B3", "01/06/2021"),  # data com depois do pagamento
        ("B2", None),  # por cota sem a data com
        ("E2", "0,12345678901"),
        ("E2", "99999999999"),
        ("F3", "0,12345678901"),
        ("H3", "EUR"),
        ("I3", "mudei"),
    ],
)
def test_bad_lines_are_listed_and_stay(api: TestClient, cell: str, value: object) -> None:
    content = edited(download(api), income=put(cell, value))
    income = income_of(preview(api, content))

    assert [e["line"] for e in income["errors"]] == [int(cell[1:])]  # type: ignore[attr-defined]
    assert counts(income)[:2] == (0, 0)
    assert income["can_delete_missing"] is False


def import_income(
    session_factory: sessionmaker[Session], api: TestClient, event: IncomeEvent, key: str
) -> None:
    """Um provento do extrato da B3, gravado como a importação grava."""
    sent = f"{TEMPLATE}\n10/03/2020;ITSA4;compra;50;9,80;0".encode()
    done = api.post("/imports", files={"file": ("a.csv", sent)}, headers=WEB).json()
    with session_factory.begin() as session:
        portfolio = session.scalars(select(PortfolioRow)).one()
        IncomeRepository(session, portfolio.id).add_events(
            portfolio.user_id, uuid.UUID(done["import_id"]), [(event, key)]
        )


B3_EVENT = IncomeEvent(
    pay_date=date(2021, 5, 20),
    ticker="ITSA4",
    kind=IncomeKind.DIVIDEND,
    amount=Money(Decimal("32.50"), Currency.BRL),
    ex_date=date(2021, 5, 4),
    quantity=Decimal(50),
)


def test_income_of_the_b3_file(api: TestClient, session_factory: sessionmaker[Session]) -> None:
    """Do extrato: corrige no lugar com a chave de antes, não vira por cota e, excluído,
    deixa a chave lembrada."""
    sign_up(api)
    import_income(session_factory, api, B3_EVENT, "k" * 64)

    per_share = edited(download(api), income=put("E2", 0.65))
    [error] = income_of(preview(api, per_share))["errors"]  # type: ignore[misc]
    assert "extrato" in error["message"]

    content = edited(download(api), income=put("G2", 40))
    confirm(api, content, preview(api, content))
    [event] = events(api).values()
    assert (event["amount"], event["source"]) == ("40.00", "import")
    assert event["edited_at"] is not None

    def swap(sheet: Worksheet) -> None:
        sheet.delete_rows(2)
        sheet.append(["20/08/2021", None, "ITSA4", "dividendo", None, None, 40])

    content = edited(download(api), income=swap)
    confirm(api, content, preview(api, content), delete_missing_income="true")
    with session_factory() as session:
        portfolio = session.scalars(select(PortfolioRow)).one()
        repo = IncomeRepository(session, portfolio.id)
        assert repo.existing_keys(portfolio.user_id, ["k" * 64]) == {"k" * 64}


def test_estimates_stay_out_and_leave_when_the_real_arrives(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    post(api, "/trades", BUY)
    estimate = IncomeEvent(
        pay_date=date(2021, 2, 12),
        ticker="HGLG11",
        kind=IncomeKind.FII_INCOME,
        amount=Money(Decimal("11.00"), Currency.BRL),
        ex_date=date(2021, 1, 29),
        quantity=Decimal(10),
    )
    with session_factory.begin() as session:
        portfolio = session.scalars(select(PortfolioRow)).one()
        IncomeRepository(session, portfolio.id).add_auto(
            portfolio.user_id, [(estimate, Decimal("11.00"), "a" * 64)]
        )
    plan = preview(api, download(api))
    assert counts(income_of(plan)) == (0, 0, 0, 0)

    def change(sheet: Worksheet) -> None:
        sheet.append(["12/02/2021", "29/01/2021", "HGLG11", "rendimento", 1.2])

    content = edited(download(api), income=change)
    confirm(api, content, preview(api, content))

    [event] = events(api).values()
    assert (event["source"], event["amount"]) == ("manual", "12.00")


def test_chained_corrections_and_unchecked_lines(api: TestClient) -> None:
    sign_up(api)
    for amount in ("10", "20", "30"):
        post(api, "/income", {**TOTAL, "amount": amount})

    def change(sheet: Worksheet) -> None:
        for row in range(2, 5):
            sheet.cell(row, 7).value = {10: 20, 20: 30, 30: 99}[sheet.cell(row, 7).value]  # type: ignore[index]

    content = edited(download(api), income=change)
    plan = preview(api, content)
    skipped = next(
        item["key"]
        for item in income_of(plan)["updates"]["items"]  # type: ignore[index]
        if item["after"]["amount"] == "99.00"
    )
    assert confirm(api, content, plan, skipped=skipped)["income_updated"] == 2

    assert sorted(e["amount"] for e in events(api).values()) == ["20.00", "30.00", "30.00"]


def test_income_changed_meanwhile_asks_to_check_again(
    api: TestClient, wallet: dict[str, str]
) -> None:
    content = edited(download(api), income=put("G3", 50))
    plan = preview(api, content)
    body = {**TOTAL, "amount": "41"}
    assert api.put(f"/income/{wallet['total']}", json=body, headers=WEB).is_success

    confirm(api, content, plan, status=409)

    assert events(api)[wallet["total"]]["amount"] == "41.00"


@pytest.mark.usefixtures("wallet")
def test_another_person_never_changes_the_income(api: TestClient) -> None:
    before = events(api)
    content = edited(download(api), income=put("G3", 999))
    sign_up(api, "bia@example.com")

    plan = preview(api, content)
    assert counts(income_of(plan)) == (0, 2, 0, 0)
    assert income_of(plan)["unknown_ids"] == 2
    confirm(api, content, plan)

    api.cookies.clear()
    body = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/login", json=body, headers=WEB).status_code == 200
    assert events(api) == before


@pytest.mark.usefixtures("wallet")
def test_trades_and_income_are_all_or_nothing(api: TestClient) -> None:
    """Um provento que não cabe desfaz também a compra corrigida no mesmo arquivo."""

    def change(sheet: Worksheet) -> None:
        sheet.append(["12/03/2019", "26/02/2019", "HGLG11", "rendimento", 1.2])

    content = edited(download(api), trades=put("D2", 100), income=change)
    confirm(api, content, preview(api, content), status=422)

    [trade] = api.get("/trades", headers=WEB).json()
    assert trade["quantity"] == "10"


@pytest.mark.usefixtures("wallet")
def test_a_repeated_tab_never_offers_to_delete(api: TestClient) -> None:
    """Quem separa os proventos em duas abas não pode perder os da segunda."""
    book = load_workbook(io.BytesIO(download(api)))
    for title in ("Compras e vendas", "Proventos"):
        book.copy_worksheet(book[title])
    book["Proventos"].delete_rows(3)
    buffer = io.BytesIO()
    book.save(buffer)

    plan = preview(api, buffer.getvalue())

    for tab in (plan, income_of(plan)):
        assert "mais de uma aba" in str(tab["errors"])
        assert tab["can_delete_missing"] is False


def test_an_old_code_keeps_the_key_of_the_file(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    """Digitado com o código antigo: aparece com o de hoje e o arquivo não o duplica."""
    sign_up(api)
    post(api, "/trades", BUY)
    alias = {"old": "AAAA3", "new": "BBBB3"}
    assert api.put("/assets/aliases", json=alias, headers=WEB).is_success

    def trade(sheet: Worksheet) -> None:
        sheet.append(["10/03/2020", "AAAA3", "compra", 50, 9.8])

    def change(sheet: Worksheet) -> None:
        sheet.append(["20/05/2021", "04/05/2021", "AAAA3", "dividendo", None, 50, 32.5])
        sheet.append(["20/06/2021", "04/06/2021", "AAAA3", "dividendo", 0.5])

    content = edited(download(api), trades=trade, income=change)
    confirm(api, content, preview(api, content))
    assert {(e["ticker"], e["amount"]) for e in events(api).values()} == {
        ("BBBB3", "32.50"),
        ("BBBB3", "25.00"),
    }

    sent = f"{TEMPLATE}\n10/03/2020;AAAA3;compra;50;9,80;0".encode()
    done = api.post("/imports", files={"file": ("a.csv", sent)}, headers=WEB).json()
    assert done["inserted"] == 0
    with session_factory() as session:
        portfolio = session.scalars(select(PortfolioRow)).one()
        repo = IncomeRepository(session, portfolio.id)
        key = key_for(income_fields(replace(B3_EVENT, ticker="AAAA3")), 1)
        assert repo.existing_keys(portfolio.user_id, [key]) == {key}
    assert counts(income_of(preview(api, content))) == (0, 0, 0, 2)


def test_many_corrections_do_not_query_row_by_row(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    """Compra e valor por cota de 60 proventos mudam juntos: consultas em lote."""
    sign_up(api)
    post(api, "/trades", BUY)

    def add(sheet: Worksheet) -> None:
        for month in range(60):
            day = date(2021 + month // 12, 1 + month % 12, 15)
            sheet.append([day, day, "HGLG11", "rendimento", 1])

    content = edited(download(api), income=add)
    confirm(api, content, preview(api, content))

    def raise_all(sheet: Worksheet) -> None:
        for row in range(2, 62):
            sheet.cell(row, 5).value = 2

    content = edited(download(api), trades=put("D2", 100), income=raise_all)
    plan = preview(api, content)
    with session_factory() as session:
        engine = session.get_bind()
    statements: list[str] = []

    def count(*args: object) -> None:
        statements.append(str(args[2]))

    event.listen(engine, "before_cursor_execute", count)
    try:
        assert confirm(api, content, plan)["income_updated"] == 60
    finally:
        event.remove(engine, "before_cursor_execute", count)

    assert len(statements) < 60
    assert {e["amount"] for e in events(api).values()} == {"200.00"}
