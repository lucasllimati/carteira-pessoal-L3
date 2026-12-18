"""Relatório do IRPF pela API: Bens e Direitos, rendimentos e renda variável do ano."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/03/2024;ITSA4;compra;1000;10,00;5,00;BRL",
        "12/05/2025;ITSA4;venda;500;12,00;0;BRL",
        "14/09/2025;HGLG11;compra;10;160,00;0;BRL",
        "20/03/2025;VOO;compra;2;500,00;0;USD",
        "15/07/2025;BBAS3;compra;100;25,00;0;BRL",
        "16/07/2025;BBAS3;venda;100;24,00;0;BRL",
    ]
).encode()


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 3, 10)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def seed(api: TestClient) -> None:
    imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert imported.status_code == 201
    for pay_date, ticker, kind, amount in [
        ("2025-04-15", "ITSA4", "dividendo", "30.00"),
        ("2025-08-15", "ITSA4", "dividendo", "20.00"),
        ("2025-10-15", "HGLG11", "rendimento", "11.00"),
        ("2025-11-30", "ITSA4", "jcp", "8.50"),
        ("2024-12-15", "ITSA4", "dividendo", "99.00"),
    ]:
        body = {"pay_date": pay_date, "ticker": ticker, "kind": kind, "amount": amount}
        assert api.post("/income", json=body, headers=WEB).status_code == 201


def test_irpf_needs_login(api: TestClient) -> None:
    assert api.get("/tax/irpf", headers=WEB).status_code == 401


def test_irpf_report_of_the_declaration_year(api: TestClient) -> None:
    sign_up(api)
    seed(api)

    body = api.get("/tax/irpf", headers=WEB).json()  # padrão: ano anterior (2025)

    assert body["year"] == 2025
    assert body["years"] == [2026, 2025, 2024]
    assert body["codes_confirmed"] is True
    itsa = next(a for a in body["assets"] if a["ticker"] == "ITSA4")
    assert itsa["code"] == "03.01"
    assert (itsa["quantity_before"], itsa["cost_before"]) == ("1000", "10005.00")
    assert (itsa["quantity"], itsa["cost"]) == ("500", "5002.50")
    assert itsa["description"].startswith(
        "500 ações ITSA4, custo médio de R$ 10,00"
    )  # 10,005: meio para o par
    # Comprada e vendida no mesmo ano: também se declara, com as situações zeradas.
    bbas = next(a for a in body["assets"] if a["ticker"] == "BBAS3")
    assert (bbas["quantity_before"], bbas["quantity"], bbas["cost"]) == ("0", "0", "0.00")
    assert bbas["description"].startswith("Adquiridas e alienadas em 2025: 100 ações BBAS3")
    assert next(a for a in body["assets"] if a["ticker"] == "HGLG11")["note"].startswith(
        "Se for Fiagro"
    )
    assert next(a for a in body["assets"] if a["ticker"] == "HGLG11")["code"] == "07.03"
    assert [p["name"] for p in body["pending"]] == ["VOO"]

    income = body["income"]
    assert income["dividends"]["code"] == "09"
    assert income["dividends"]["items"] == [{"ticker": "ITSA4", "amount": "50.00"}]
    assert income["dividends"]["total"] == "50.00"
    assert income["fii_income"]["items"] == [{"ticker": "HGLG11", "amount": "11.00"}]
    assert income["jcp"]["code"] == "10"
    assert income["jcp"]["items"] == [{"ticker": "ITSA4", "amount": "8.50"}]
    assert income["exempt_stock_gains"]["amount"] == "997.50"  # 6.000 - 5.002,50
    assert [m["month"] for m in body["months"]] == ["2025-05", "2025-07"]
    assert body["losses_end"] == {"comum": "100.00", "fii": "0.00", "day_trade": "0.00"}
    assert body["disclaimer"] == "Confira com um contador; regras podem mudar."


def test_irpf_of_another_year_and_years_out_of_range(api: TestClient) -> None:
    sign_up(api)
    seed(api)

    body = api.get("/tax/irpf?year=2024", headers=WEB).json()

    assert body["income"]["dividends"]["total"] == "99.00"
    assert body["codes_confirmed"] is False
    assert body["income"]["dividends"]["code"] is None  # tabela de 2024 não conferida
    itsa = next(a for a in body["assets"] if a["ticker"] == "ITSA4")
    assert (itsa["quantity_before"], itsa["quantity"]) == ("0", "1000")
    assert api.get("/tax/irpf?year=2027", headers=WEB).status_code == 422
    assert api.get("/tax/irpf?year=1999", headers=WEB).status_code == 422


def test_each_person_sees_only_their_own_declaration(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    seed(api)

    sign_up(api, "bia@example.com")
    body = api.get("/tax/irpf", headers=WEB).json()

    assert body["assets"] == []
    assert body["pending"] == []
    for group in ("dividends", "fii_income", "jcp", "bonus"):
        assert body["income"][group]["items"] == []
    assert body["income"]["exempt_stock_gains"]["amount"] == "0.00"
    assert body["other_income"] == []
    assert body["months"] == []
    assert body["losses_end"] == {"comum": "0.00", "fii": "0.00", "day_trade": "0.00"}
    assert body["years"] == [2026, 2025]  # sem dados: o ano corrente e o anterior


@pytest.mark.fiscal
def test_income_codes_follow_the_2026_program(api: TestClient) -> None:
    """irpf-003. Ajuda do IRPF 2026: Isentos 09 (dividendos), 99 (FII), 20 (ações até
    R$ 20 mil) e 18 (bonificações); Exclusivos 10 (JCP)."""
    sign_up(api)
    seed(api)

    income = api.get("/tax/irpf", headers=WEB).json()["income"]

    assert (income["dividends"]["sheet"], income["dividends"]["code"]) == ("isentos", "09")
    assert (income["fii_income"]["sheet"], income["fii_income"]["code"]) == ("isentos", "99")
    assert (income["bonus"]["sheet"], income["bonus"]["code"]) == ("isentos", "18")
    assert (income["jcp"]["sheet"], income["jcp"]["code"]) == ("exclusivos", "10")
    exempt = income["exempt_stock_gains"]
    assert (exempt["sheet"], exempt["code"]) == ("isentos", "20")


def test_bonus_only_asset_and_bonus_income_do_not_break_the_report(api: TestClient) -> None:
    sign_up(api)
    bonus = {
        "event_date": "2025-06-10",
        "ticker": "BBDC4",
        "kind": "bonus",
        "quantity": "10",
        "unit_cost": "4.50",
    }
    assert api.post("/corporate-events", json=bonus, headers=WEB).status_code == 201

    body = api.get("/tax/irpf", headers=WEB).json()

    bbdc = next(a for a in body["assets"] if a["ticker"] == "BBDC4")
    assert (bbdc["code"], bbdc["quantity"], bbdc["cost"]) == ("03.01", "10", "45.00")
    assert body["income"]["bonus"]["items"] == [{"ticker": "BBDC4", "amount": "45.00"}]
    # Na ficha do ativo, a bonificação vai no código 18 (irpf-006).
    assert [(i["code"], i["amount"]) for i in bbdc["income"]] == [("18", "45.00")]


def test_income_goes_by_the_asset_class(api: TestClient) -> None:
    sign_up(api)
    seed(api)
    body = {"pay_date": "2025-06-15", "ticker": "AAPL34", "kind": "dividendo", "amount": "3.00"}
    assert api.post("/income", json=body, headers=WEB).status_code == 201

    report = api.get("/tax/irpf", headers=WEB).json()

    assert all(i["ticker"] != "AAPL34" for i in report["income"]["dividends"]["items"])
    bdr = next(o for o in report["other_income"] if o["ticker"] == "AAPL34")
    assert "BDR" in bdr["reason"]


def test_holdings_are_listed_by_the_year_including_the_reserve(api: TestClient) -> None:
    sign_up(api)
    for name, day, reserve in [
        ("CDB reserva", "2025-02-03", True),
        ("CDB novo", "2026-01-05", False),
    ]:
        holding = {
            "name": name,
            "asset_class": "renda_fixa",
            "is_emergency_reserve": reserve,
            "first_entry": {"entry_date": day, "amount": "1000.00"},
        }
        assert api.post("/holdings", json=holding, headers=WEB).status_code == 201

    pending = api.get("/tax/irpf?year=2025", headers=WEB).json()["pending"]

    assert [p["name"] for p in pending] == ["CDB reserva"]
    assert pending[0]["code_hint"].startswith("04.02")


@pytest.mark.fiscal
def test_fixed_income_suggests_the_invested_amount(api: TestClient) -> None:
    """irpf-007 (dúvida 11): renda fixa e Tesouro pelo valor aplicado, sem o rendimento."""
    sign_up(api)
    ids = {}
    for name, asset_class, currency in [
        ("CDB Banco", "renda_fixa", "BRL"),
        ("Fundo DI", "fundos", "BRL"),
        ("Bond", "renda_fixa", "USD"),
    ]:
        holding = {
            "name": name,
            "asset_class": asset_class,
            "currency": currency,
            "first_entry": {"entry_date": "2025-02-03", "amount": "1000.00"},
        }
        response = api.post("/holdings", json=holding, headers=WEB)
        assert response.status_code == 201
        ids[name] = response.json()["id"]
    for day, kind, amount in [
        ("2025-06-02", "balance", "1100.00"),
        ("2025-08-01", "withdrawal", "300.00"),
    ]:
        moved = api.post(
            f"/holdings/{ids['CDB Banco']}/entries",
            json={"entry_date": day, "kind": kind, "amount": amount},
            headers=WEB,
        )
        assert moved.status_code == 201

    pending = {p["name"]: p for p in api.get("/tax/irpf?year=2025", headers=WEB).json()["pending"]}

    cdb, fund, bond = pending["CDB Banco"], pending["Fundo DI"], pending["Bond"]
    assert (cdb["invested_before"], cdb["invested"]) == ("0.00", "700.00")
    assert "valor aplicado" in cdb["reason"].lower()
    assert "começou por um saldo" not in cdb["reason"]
    assert (fund["invested_before"], fund["invested"]) == (None, None)
    assert (bond["invested_before"], bond["invested"]) == (None, None)
    assert "outra moeda" in bond["reason"].lower()


@pytest.mark.fiscal
def test_each_asset_carries_its_sheet_with_registry_income_and_history(api: TestClient) -> None:
    """irpf-006. Ficha por ativo: CNPJ e razão social do cadastro, proventos do ano nos
    códigos do cartão Rendimentos e o histórico de 31/12 e dos proventos por ano."""
    sign_up(api)
    seed(api)
    saved = api.put(
        "/assets/ITSA4/profile",
        json={"cnpj": "11.222.333/0001-81", "legal_name": "Holding Exemplo S.A."},
        headers=WEB,
    )
    assert saved.status_code == 200, saved.text

    assets = {a["ticker"]: a for a in api.get("/tax/irpf", headers=WEB).json()["assets"]}

    itsa = assets["ITSA4"]
    assert (itsa["cnpj"], itsa["legal_name"]) == ("11222333000181", "Holding Exemplo S.A.")
    assert itsa["income"] == [
        {
            "sheet": "isentos",
            "code": "09",
            "label": "Lucros e dividendos recebidos",
            "amount": "50.00",
        },
        {
            "sheet": "exclusivos",
            "code": "10",
            "label": "Juros sobre capital próprio",
            "amount": "8.50",
        },
    ]
    assert itsa["history"] == [
        {"year": 2024, "quantity": "1000", "cost": "10005.00", "income": "99.00"},
        {"year": 2025, "quantity": "500", "cost": "5002.50", "income": "58.50"},
    ]
    hglg = assets["HGLG11"]
    assert hglg["cnpj"] is None  # sem cadastro: a pessoa preenche em Cadastro
    assert [i["code"] for i in hglg["income"]] == ["99"]
    assert hglg["history"] == [
        {"year": 2025, "quantity": "10", "cost": "1600.00", "income": "11.00"}
    ]
    # Comprada e vendida no ano: uma linha zerada no ano em que existiu.
    assert assets["BBAS3"]["history"] == [
        {"year": 2025, "quantity": "0", "cost": "0.00", "income": "0.00"}
    ]
    # O histórico para no ano pedido.
    older = api.get("/tax/irpf?year=2024", headers=WEB).json()["assets"]
    assert [row["year"] for row in older[0]["history"]] == [2024]


def test_the_sheet_never_shows_another_persons_registry(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    seed(api)
    api.put("/assets/ITSA4/profile", json={"cnpj": "11222333000181"}, headers=WEB)

    sign_up(api, "bia@example.com")
    seed(api)

    itsa = next(
        a for a in api.get("/tax/irpf", headers=WEB).json()["assets"] if a["ticker"] == "ITSA4"
    )
    assert itsa["cnpj"] is None


@pytest.mark.fiscal
def test_a_year_without_position_income_or_trade_is_left_out_of_the_history(
    api: TestClient,
) -> None:
    """irpf-006: ano parado (sem posição em 31/12, provento nem negócio) não entra."""
    sign_up(api)
    trades = "\n".join(
        [
            "data;ticker;operacao;quantidade;preco;custos;moeda",
            "10/03/2022;WEGE3;compra;10;30,00;0;BRL",
            "10/06/2022;WEGE3;venda;10;35,00;0;BRL",
            "10/04/2024;WEGE3;compra;5;40,00;0;BRL",
        ]
    ).encode()
    sent = api.post("/imports", files={"file": ("w.csv", trades, "text/csv")}, headers=WEB)
    assert sent.status_code == 201

    body = api.get("/tax/irpf?year=2024", headers=WEB).json()

    wege = next(a for a in body["assets"] if a["ticker"] == "WEGE3")
    assert [(r["year"], r["quantity"], r["cost"]) for r in wege["history"]] == [
        (2022, "0", "0.00"),
        (2024, "5", "200.00"),
    ]
