"""Cadastro dos ativos (setor, segmento, gestora, região) e a sugestão pela B3 com um
provedor falso (sem rede)."""

from collections.abc import Iterable, Iterator, Mapping

import pytest
from fastapi.testclient import TestClient

from carteira.api.routes.asset_profiles import (
    get_company_provider,
    get_fund_registry,
    get_industry_provider,
)
from carteira.domain.money import Currency
from carteira.domain.portfolio.profile import FundFetch, FundInfo, Industry, IndustryFetch

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TRADES = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos",
        "05/01/2026;ITSA4;compra;100;10,00;0",
        "05/01/2026;WEGE3;compra;10;40,00;0",
        "06/01/2026;HGLG11;compra;5;160,00;0",
        "07/01/2026;AAPL34;compra;3;50,00;0",
    ]
).encode()


# CNPJs sintéticos com dígitos verificadores válidos.
CNPJ_ITSA, CNPJ_WEGE, CNPJ_HGLG = "11222333000181", "12ABC34501DE35", "10406511000161"


class FakeB3:
    def __init__(self) -> None:
        self.asked: list[list[str]] = []
        self.failing: list[str] = []

    def industries(self, companies: Iterable[str]) -> IndustryFetch:
        codes = sorted(companies)
        self.asked.append(codes)
        found = {
            "ITSA": Industry(
                "Financeiro",
                "Holdings Diversificadas",
                "Holdings Diversificadas",
                cnpj=CNPJ_ITSA,
                company_name="Holding Exemplo S.A.",
            ),
            "WEGE": Industry(
                "Bens Industriais",
                "Máquinas e Equipamentos",
                "Motores",
                cnpj=CNPJ_WEGE,
                company_name="Motores Exemplo S.A.",
            ),
        }
        return IndustryFetch(
            {c: found[c] for c in codes if c in found and c not in self.failing},
            list(self.failing),
        )


class FakeCvm:
    def __init__(self) -> None:
        self.asked: list[list[str]] = []

    def funds(self, codes: Iterable[str]) -> FundFetch:
        asked = sorted(codes)
        self.asked.append(asked)
        info = FundInfo(
            manager="Patria Investimentos Ltda",
            administrator="Genial Investimentos",
            cnpj=CNPJ_HGLG,
            name="Fundo Imobiliario Exemplo",
        )
        return FundFetch({c: info for c in asked if c == "HGLG"}, [c for c in asked if c != "HGLG"])


@pytest.fixture
def cvm(api: TestClient) -> Iterator[FakeCvm]:
    fake = FakeCvm()
    api.app.dependency_overrides[get_fund_registry] = lambda: fake  # type: ignore[attr-defined]
    yield fake
    api.app.dependency_overrides.pop(get_fund_registry, None)  # type: ignore[attr-defined]


class FakeYahoo:
    def __init__(self) -> None:
        self.asked: list[list[str]] = []

    def companies(self, tickers: Mapping[str, Currency]) -> IndustryFetch:
        self.asked.append(sorted(tickers))
        known = {
            "AAPL34": Industry("Tecnologia da Informação", "", "Eletrônicos de Consumo"),
            "ITSA4": Industry("Bens Industriais", "", "Conglomerados"),
        }
        return IndustryFetch(
            {t: known[t] for t in tickers if t in known}, [t for t in tickers if t not in known]
        )


@pytest.fixture
def yahoo(api: TestClient) -> Iterator[FakeYahoo]:
    fake = FakeYahoo()
    api.app.dependency_overrides[get_company_provider] = lambda: fake  # type: ignore[attr-defined]
    yield fake
    api.app.dependency_overrides.pop(get_company_provider, None)  # type: ignore[attr-defined]


@pytest.fixture
def b3(api: TestClient, cvm: FakeCvm, yahoo: FakeYahoo) -> Iterator[FakeB3]:
    fake = FakeB3()
    api.app.dependency_overrides[get_industry_provider] = lambda: fake  # type: ignore[attr-defined]
    yield fake
    api.app.dependency_overrides.pop(get_industry_provider, None)  # type: ignore[attr-defined]


def login_with_trades(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    sent = api.post(
        "/imports", files={"file": ("lancamentos.csv", TRADES, "text/csv")}, headers=WEB
    )
    assert sent.status_code == 201, sent.text


def profiles(api: TestClient) -> dict[str, dict[str, object]]:
    response = api.get("/assets/profiles", headers=WEB)
    assert response.status_code == 200, response.text
    return {item["ticker"]: item for item in response.json()}


def test_every_asset_has_an_automatic_region(api: TestClient) -> None:
    login_with_trades(api)

    found = profiles(api)

    assert set(found) == {"ITSA4", "WEGE3", "HGLG11", "AAPL34"}
    assert (found["ITSA4"]["region"], found["ITSA4"]["region_auto"]) == ("nacional", True)
    assert found["AAPL34"]["region"] == "internacional"  # BDR
    assert found["HGLG11"]["sector"] is None


def test_the_profile_is_saved_cleaned_and_the_region_can_change(api: TestClient) -> None:
    login_with_trades(api)
    body = {"segment": "  Logística  ", "manager": "Pátria   Investimentos", "region": None}

    saved = api.put("/assets/hglg11/profile", json=body, headers=WEB)

    assert saved.status_code == 200, saved.text
    assert (saved.json()["segment"], saved.json()["manager"]) == (
        "Logística",
        "Pátria Investimentos",
    )
    moved = api.put("/assets/ITSA4/profile", json={"region": "internacional"}, headers=WEB)
    assert (moved.json()["region"], moved.json()["region_auto"]) == ("internacional", False)
    assert api.delete("/assets/ITSA4/profile", headers=WEB).status_code == 204
    assert profiles(api)["ITSA4"]["region_auto"] is True


@pytest.mark.parametrize(
    "body", [{"sector": "Fin\nanceiro"}, {"manager": "x" * 81}, {"region": "lua"}]
)
def test_invalid_profile_is_refused(api: TestClient, body: dict[str, object]) -> None:
    login_with_trades(api)

    assert api.put("/assets/ITSA4/profile", json=body, headers=WEB).status_code == 422


def test_profiles_belong_to_their_owner(api: TestClient) -> None:
    """Isolamento: B não lê nem grava o cadastro de A (ativo que B não tem = 404)."""
    login_with_trades(api, "ana@example.com")
    api.put("/assets/ITSA4/profile", json={"manager": "Gestora da Ana"}, headers=WEB)
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert profiles(api) == {}
    assert api.put("/assets/ITSA4/profile", json={"sector": "X"}, headers=WEB).status_code == 404
    assert api.delete("/assets/ITSA4/profile", headers=WEB).status_code == 404


def test_b3_fills_only_what_is_empty(api: TestClient, b3: FakeB3, yahoo: FakeYahoo) -> None:
    login_with_trades(api)
    api.put("/assets/WEGE3/profile", json={"sector": "Meu setor"}, headers=WEB)

    response = api.post("/assets/profiles/suggest?sources=todas", headers=WEB)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "filled": 2,
        "failed": [],
        "companies_filled": 1,
        "funds_filled": 1,
        "funds_failed": [],
        "known_filled": 1,
    }
    assert b3.asked == [["ITSA", "WEGE"]]  # só ações em reais: nada de FII nem BDR
    assert yahoo.asked == [["AAPL34"]]  # o que a B3 não cobre (o BDR)
    found = profiles(api)
    assert (found["ITSA4"]["sector"], found["ITSA4"]["segment"]) == (
        "Financeiro",
        "Holdings Diversificadas",
    )
    assert (found["WEGE3"]["sector"], found["WEGE3"]["segment"]) == ("Meu setor", "Motores")
    again = api.post("/assets/profiles/suggest?sources=todas", headers=WEB).json()
    assert again["filled"] == 0
    assert b3.asked == [["ITSA", "WEGE"]]  # tudo preenchido: ninguém é consultado de novo


def test_the_suggestion_needs_the_web_header_and_login(api: TestClient, b3: FakeB3) -> None:
    api.cookies.clear()
    assert api.post("/assets/profiles/suggest?sources=todas", headers=WEB).status_code == 401
    login_with_trades(api)

    assert api.post("/assets/profiles/suggest").status_code == 403
    assert b3.asked == []


def test_one_suggestion_per_person_at_a_time(api: TestClient, b3: FakeB3) -> None:
    from carteira.api.report_gate import ReportBusyError, get_profile_suggest_gate  # noqa: PLC0415

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    login_with_trades(api)
    api.app.dependency_overrides[get_profile_suggest_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.post("/assets/profiles/suggest?sources=todas", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_profile_suggest_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429
    assert b3.asked == []


def test_the_person_names_a_category_and_the_class_stays(api: TestClient) -> None:
    login_with_trades(api)
    before = profiles(api)["HGLG11"]

    saved = api.put(
        "/assets/HGLG11/profile", json={"category": "  Renda   mensal "}, headers=WEB
    ).json()

    assert saved["category"] == "Renda mensal"
    assert saved["asset_class"] == before["asset_class"]
    assert profiles(api)["HGLG11"]["category"] == "Renda mensal"
    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert [p["category"] for p in body["asset_profiles"]] == ["Renda mensal"]

    # Uma tela antiga, sem o campo, não apaga a categoria; limpar o cadastro também não.
    api.put("/assets/HGLG11/profile", json={"sector": "Tijolo"}, headers=WEB)
    item = {"ticker": "HGLG11", "sector": "Papel"}
    api.put("/assets/profiles", json={"items": [item]}, headers=WEB)
    assert (profiles(api)["HGLG11"]["sector"], profiles(api)["HGLG11"]["category"]) == (
        "Papel",
        "Renda mensal",
    )
    assert api.delete("/assets/HGLG11/profile", headers=WEB).status_code == 204
    assert (profiles(api)["HGLG11"]["sector"], profiles(api)["HGLG11"]["category"]) == (
        None,
        "Renda mensal",
    )

    api.put("/assets/HGLG11/profile", json={"category": ""}, headers=WEB)
    assert profiles(api)["HGLG11"]["category"] is None


def test_a_category_too_long_is_refused(api: TestClient) -> None:
    login_with_trades(api)

    response = api.put("/assets/HGLG11/profile", json={"category": "x" * 41}, headers=WEB)

    assert response.status_code == 422
    assert profiles(api)["HGLG11"]["category"] is None


def test_the_export_carries_the_profiles(api: TestClient) -> None:
    login_with_trades(api)
    api.put(
        "/assets/HGLG11/profile",
        json={"manager": "Pátria", "cnpj": "11.222.333/0001-81", "legal_name": "Fundo Exemplo"},
        headers=WEB,
    )

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 91
    assert body["asset_profiles"] == [
        {
            "ticker": "HGLG11",
            "sector": None,
            "segment": None,
            "category": None,
            "manager": "Pátria",
            "administrator": None,
            "region": None,
            "cnpj": "11222333000181",
            "legal_name": "Fundo Exemplo",
            "notes": None,
            "annual_fee_pct": None,
        }
    ]


@pytest.mark.parametrize(
    "body",
    [
        {"manager": "Gestora conta 123456"},
        {"category": "CPF 123.456.789-00"},
        {"category": "123_456_789_00"},
        {"sector": "CPF 123.456.789-00"},
        {"segment": "agência 1234 conta 98765-4"},
    ],
)
def test_account_numbers_and_cpf_are_refused(api: TestClient, body: dict[str, object]) -> None:
    login_with_trades(api)

    response = api.put("/assets/ITSA4/profile", json=body, headers=WEB)

    assert response.status_code == 422
    assert "conta, cartão ou CPF" in response.json()["detail"]


def test_another_person_with_the_same_asset_does_not_see_it(api: TestClient) -> None:
    login_with_trades(api, "ana@example.com")
    api.put("/assets/ITSA4/profile", json={"manager": "Gestora da Ana"}, headers=WEB)

    login_with_trades(api, "bia@example.com")

    assert profiles(api)["ITSA4"]["manager"] is None


def test_profiles_are_per_person_but_need_the_asset_in_the_portfolio(api: TestClient) -> None:
    """Isolamento entre carteiras: o cadastro é da pessoa (vale nas carteiras que têm o
    ativo), mas gravar exige o ativo na carteira em uso (404 fora dela)."""
    login_with_trades(api)
    api.put("/assets/ITSA4/profile", json={"manager": "Itaúsa"}, headers=WEB)
    other = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB).json()["id"]
    header = {**WEB, "X-Carteira-Portfolio": other}

    assert api.get("/assets/profiles", headers=header).json() == []
    assert api.put("/assets/ITSA4/profile", json={"sector": "X"}, headers=header).status_code == 404
    assert api.delete("/assets/ITSA4/profile", headers=header).status_code == 404
    trade = {
        "trade_date": "2026-01-05",
        "ticker": "ITSA4",
        "side": "buy",
        "quantity": "1",
        "unit_price": "10.00",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.post("/trades", json=trade, headers=header).status_code == 201
    [itsa] = api.get("/assets/profiles", headers=header).json()
    assert itsa["manager"] == "Itaúsa"


def test_the_suggestion_on_an_unknown_portfolio_is_not_found(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)

    response = api.post(
        "/assets/profiles/suggest?sources=todas",
        headers={**WEB, "X-Carteira-Portfolio": "00000000-0000-0000-0000-000000000000"},
    )

    assert response.status_code == 404
    assert b3.asked == []


def test_the_suggestion_keeps_manager_and_region(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    api.put(
        "/assets/ITSA4/profile",
        json={"manager": "Itaúsa", "region": "internacional"},
        headers=WEB,
    )

    api.post("/assets/profiles/suggest?sources=todas", headers=WEB)

    itsa = profiles(api)["ITSA4"]
    assert (itsa["sector"], itsa["manager"], itsa["region"]) == (
        "Financeiro",
        "Itaúsa",
        "internacional",
    )


def test_a_sold_asset_leaves_the_list_and_an_orphan_profile_leaves_the_account(
    api: TestClient,
) -> None:
    login_with_trades(api)
    api.put("/assets/WEGE3/profile", json={"manager": "WEG"}, headers=WEB)
    sale = {
        "trade_date": "2026-02-01",
        "ticker": "WEGE3",
        "side": "sell",
        "quantity": "10",
        "unit_price": "45.00",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.post("/trades", json=sale, headers=WEB).status_code == 201

    assert "WEGE3" not in profiles(api)  # posição encerrada sai da lista
    [imported] = api.get("/imports", headers=WEB).json()
    for trade in api.get("/trades", headers=WEB).json():
        if trade["ticker"] == "WEGE3" and trade["import_id"] is None:
            assert api.delete(f"/trades/{trade['id']}", headers=WEB).status_code == 204
    assert api.delete(f"/imports/{imported['id']}", headers=WEB).status_code == 204

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert exported["asset_profiles"] == []


def test_many_assets_are_saved_at_once(api: TestClient) -> None:
    login_with_trades(api)
    items = [
        {
            "ticker": "HGLG11",
            "sector": "Tijolo",
            "segment": "Logística",
            "manager": "Pátria Investimentos",
            "administrator": "Genial Investimentos",
        },
        {"ticker": "itsa4", "manager": "Itaúsa", "region": "nacional"},
    ]

    response = api.put("/assets/profiles", json={"items": items}, headers=WEB)

    assert response.status_code == 200, response.text
    found = profiles(api)
    assert (found["HGLG11"]["sector"], found["HGLG11"]["administrator"]) == (
        "Tijolo",
        "Genial Investimentos",
    )
    assert (found["ITSA4"]["manager"], found["ITSA4"]["region_auto"]) == ("Itaúsa", False)


@pytest.mark.parametrize(
    ("bad", "status", "text"),
    [
        ({"ticker": "WEGE3", "sector": "Fin\nanceiro"}, 422, "WEGE3"),
        ({"ticker": "WEGE3", "administrator": "conta 1234567-8"}, 422, "WEGE3, Administrador"),
        ({"ticker": "PETR4", "sector": "Petróleo"}, 404, "PETR4"),
    ],
)
def test_one_bad_item_saves_nothing(
    api: TestClient, bad: dict[str, object], status: int, text: str
) -> None:
    login_with_trades(api)
    items = [{"ticker": "HGLG11", "manager": "Pátria"}, bad]

    response = api.put("/assets/profiles", json={"items": items}, headers=WEB)

    assert response.status_code == status
    assert text in response.json()["detail"]
    assert profiles(api)["HGLG11"]["manager"] is None


def test_cvm_fills_manager_and_administrator_of_funds_only_when_empty(
    api: TestClient, b3: FakeB3, cvm: FakeCvm
) -> None:
    login_with_trades(api)
    api.put(
        "/assets/HGLG11/profile", json={"sector": "Tijolo", "manager": "Minha gestora"}, headers=WEB
    )

    result = api.post("/assets/profiles/suggest?sources=todas", headers=WEB).json()

    assert cvm.asked == [["HGLG"]]  # só FIIs em reais; nada de ações nem BDR
    assert result["funds_filled"] == 1
    hglg = profiles(api)["HGLG11"]
    assert (hglg["sector"], hglg["manager"], hglg["administrator"]) == (
        "Tijolo",
        "Minha gestora",
        "Genial Investimentos",
    )


def test_the_batch_belongs_to_its_owner(api: TestClient) -> None:
    """Isolamento: B manda no lote um ativo que só A tem e recebe 404; A fica intacto."""
    login_with_trades(api, "ana@example.com")
    api.put("/assets/HGLG11/profile", json={"manager": "Pátria"}, headers=WEB)
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    response = api.put(
        "/assets/profiles", json={"items": [{"ticker": "HGLG11", "manager": "X"}]}, headers=WEB
    )

    assert response.status_code == 404
    login = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200
    assert profiles(api)["HGLG11"]["manager"] == "Pátria"


def test_only_cvm_sends_nothing_to_b3(
    api: TestClient, b3: FakeB3, cvm: FakeCvm, yahoo: FakeYahoo
) -> None:
    login_with_trades(api)

    result = api.post("/assets/profiles/suggest?sources=cvm", headers=WEB).json()

    assert (b3.asked, yahoo.asked) == ([], [])
    assert (result["filled"], result["funds_filled"]) == (0, 1)


def test_a_known_fii_gets_its_type_and_segment_without_asking_anyone(
    api: TestClient, b3: FakeB3, cvm: FakeCvm
) -> None:
    login_with_trades(api)

    result = api.post("/assets/profiles/suggest?sources=cvm", headers=WEB).json()

    assert b3.asked == []
    assert result["known_filled"] == 1
    hglg = profiles(api)["HGLG11"]
    assert (hglg["sector"], hglg["segment"]) == ("Tijolo", "Logística")


def test_the_fii_type_never_replaces_what_the_person_wrote(
    api: TestClient, b3: FakeB3, cvm: FakeCvm
) -> None:
    login_with_trades(api)
    body = {"sector": "Meu tipo", "segment": "Meu segmento"}
    api.put("/assets/HGLG11/profile", json=body, headers=WEB)

    result = api.post("/assets/profiles/suggest?sources=cvm", headers=WEB).json()

    assert result["known_filled"] == 0
    hglg = profiles(api)["HGLG11"]
    assert (hglg["sector"], hglg["segment"]) == ("Meu tipo", "Meu segmento")


def test_my_fii_type_suggestion_does_not_touch_another_person(
    api: TestClient, b3: FakeB3, cvm: FakeCvm
) -> None:
    login_with_trades(api, "ana@example.com")
    api.put("/assets/HGLG11/profile", json={"manager": "Pátria"}, headers=WEB)
    login_with_trades(api, "bia@example.com")
    api.post("/assets/profiles/suggest?sources=cvm", headers=WEB)

    login = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200
    hglg = profiles(api)["HGLG11"]
    assert (hglg["sector"], hglg["segment"]) == (None, None)


def test_the_cvm_is_not_asked_when_every_fii_has_its_registry(
    api: TestClient, b3: FakeB3, cvm: FakeCvm
) -> None:
    login_with_trades(api)
    body = {"manager": "Minha gestora", "administrator": "Meu administrador", "cnpj": CNPJ_HGLG}
    api.put("/assets/HGLG11/profile", json=body, headers=WEB)

    result = api.post("/assets/profiles/suggest?sources=cvm", headers=WEB).json()

    assert cvm.asked == []
    assert result["known_filled"] == 1


def test_yahoo_answers_the_stock_the_b3_failed(
    api: TestClient, b3: FakeB3, yahoo: FakeYahoo
) -> None:
    login_with_trades(api)
    b3.failing = ["ITSA"]

    result = api.post("/assets/profiles/suggest?sources=todas", headers=WEB).json()

    assert yahoo.asked == [["AAPL34", "ITSA4"]]
    assert (result["filled"], result["companies_filled"], result["failed"]) == (1, 2, [])
    assert profiles(api)["ITSA4"]["segment"] == "Conglomerados"


def test_a_known_etf_gets_sector_segment_and_region_but_a_chosen_region_stays(
    api: TestClient, b3: FakeB3
) -> None:
    login_with_trades(api)
    for ticker in ("IVVB11", "BOVA11"):
        trade = {
            "trade_date": "2026-01-08",
            "ticker": ticker,
            "side": "buy",
            "quantity": "1",
            "unit_price": "300.00",
            "fees": "0",
            "currency": "BRL",
        }
        assert api.post("/trades", json=trade, headers=WEB).status_code == 201
    api.put("/assets/BOVA11/profile", json={"region": "internacional"}, headers=WEB)

    api.post("/assets/profiles/suggest?sources=cvm", headers=WEB)

    found = profiles(api)
    ivvb, bova = found["IVVB11"], found["BOVA11"]
    assert (ivvb["sector"], ivvb["segment"], ivvb["region"], ivvb["region_auto"]) == (
        "Ações Estados Unidos",
        "S&P 500",
        "internacional",
        False,
    )
    assert (bova["segment"], bova["region"]) == ("Ibovespa", "internacional")


def test_a_fund_the_cvm_did_not_find_is_named_by_its_ticker(api: TestClient, cvm: FakeCvm) -> None:
    login_with_trades(api)
    trade = {
        "trade_date": "2024-01-10",
        "ticker": "QQQZ11",
        "side": "buy",
        "quantity": "10",
        "unit_price": "90.00",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.post("/trades", json=trade, headers=WEB).status_code == 201

    result = api.post("/assets/profiles/suggest?sources=cvm", headers=WEB).json()

    assert cvm.asked == [["HGLG", "QQQZ"]]
    assert result["funds_failed"] == ["QQQZ11"]


def test_cnpj_and_legal_name_are_saved_cleaned(api: TestClient) -> None:
    login_with_trades(api)

    saved = api.put(
        "/assets/ITSA4/profile",
        json={"cnpj": " 12.abc.345/01de-35 ", "legal_name": "  Holding   Exemplo S.A. "},
        headers=WEB,
    )

    assert saved.status_code == 200, saved.text
    assert (saved.json()["cnpj"], saved.json()["legal_name"]) == (
        "12ABC34501DE35",
        "Holding Exemplo S.A.",
    )


@pytest.mark.parametrize("cnpj", ["11222333000182", "123.456.789-09", "x" * 41])
def test_an_invalid_cnpj_is_refused(api: TestClient, cnpj: str) -> None:
    login_with_trades(api)

    response = api.put("/assets/ITSA4/profile", json={"cnpj": cnpj}, headers=WEB)

    assert response.status_code == 422
    assert profiles(api)["ITSA4"]["cnpj"] is None


def test_the_suggestion_fills_cnpj_and_name_only_when_empty(
    api: TestClient, b3: FakeB3, cvm: FakeCvm
) -> None:
    login_with_trades(api)
    api.put(
        "/assets/WEGE3/profile",
        json={"sector": "Meu setor", "segment": "Meu segmento", "cnpj": CNPJ_ITSA},
        headers=WEB,
    )

    api.post("/assets/profiles/suggest?sources=todas", headers=WEB)

    found = profiles(api)
    assert (found["ITSA4"]["cnpj"], found["ITSA4"]["legal_name"]) == (
        CNPJ_ITSA,
        "Holding Exemplo S.A.",
    )
    # Setor já escrito e outro CNPJ digitado: a razão social da B3 seria de outra empresa.
    assert (found["WEGE3"]["sector"], found["WEGE3"]["cnpj"], found["WEGE3"]["legal_name"]) == (
        "Meu setor",
        CNPJ_ITSA,
        None,
    )
    assert (found["HGLG11"]["cnpj"], found["HGLG11"]["legal_name"]) == (
        CNPJ_HGLG,
        "Fundo Imobiliario Exemplo",
    )
    assert found["AAPL34"]["cnpj"] is None  # BDR: nenhuma fonte dá


def test_a_known_etf_gets_its_cnpj_without_asking_anyone(api: TestClient, cvm: FakeCvm) -> None:
    api.cookies.clear()
    api.post("/auth/register", json={"email": "eva@example.com", "password": PASSWORD}, headers=WEB)
    trades = b"data;ticker;operacao;quantidade;preco;custos\n05/01/2026;BOVA11;compra;1;100,00;0\n"
    api.post("/imports", files={"file": ("l.csv", trades, "text/csv")}, headers=WEB)

    api.post("/assets/profiles/suggest?sources=cvm", headers=WEB)

    assert profiles(api)["BOVA11"]["cnpj"] == "10406511000161"


def test_a_second_suggestion_with_nothing_new_counts_nothing(
    api: TestClient, b3: FakeB3, cvm: FakeCvm
) -> None:
    login_with_trades(api)
    api.post("/assets/profiles/suggest?sources=todas", headers=WEB)
    # WEGE3 já completa; ITSA4 sem razão social e a B3 agora sem nada novo para ela.
    api.put(
        "/assets/ITSA4/profile",
        json={"sector": "Financeiro", "segment": "Holdings", "cnpj": CNPJ_ITSA},
        headers=WEB,
    )
    b3.failing = []

    again = api.post("/assets/profiles/suggest?sources=todas", headers=WEB).json()

    assert (again["filled"], again["funds_filled"]) == (1, 0)  # só a razão social de ITSA4
    third = api.post("/assets/profiles/suggest?sources=todas", headers=WEB).json()
    assert (third["filled"], third["funds_filled"], third["known_filled"]) == (0, 0, 0)


def sell_all_wege(api: TestClient) -> None:
    sold = api.post(
        "/trades",
        json={
            "trade_date": "2026-02-02",
            "ticker": "WEGE3",
            "side": "sell",
            "quantity": "10",
            "unit_price": "45.00",
        },
        headers=WEB,
    )
    assert sold.status_code == 201, sold.text


def test_a_sold_asset_still_has_its_profile_on_the_asset_page(api: TestClient) -> None:
    login_with_trades(api)
    sell_all_wege(api)
    assert "WEGE3" not in profiles(api)  # o Cadastro lista só as posições abertas

    saved = api.put("/assets/WEGE3/profile", json={"sector": "Bens Industriais"}, headers=WEB)
    got = api.get("/assets/wege3/profile", headers=WEB)

    assert saved.status_code == 200, saved.text
    assert got.status_code == 200
    assert (got.json()["ticker"], got.json()["sector"]) == ("WEGE3", "Bens Industriais")


def test_the_profile_of_an_asset_outside_the_portfolio_is_404(api: TestClient) -> None:
    login_with_trades(api)

    assert api.get("/assets/PETR4/profile", headers=WEB).status_code == 404
    assert api.put("/assets/PETR4/notes", json={"notes": "x"}, headers=WEB).status_code == 404


def test_notes_are_saved_alone_and_the_bulk_save_keeps_them(api: TestClient) -> None:
    login_with_trades(api)

    saved = api.put(
        "/assets/ITSA4/notes",
        json={"notes": "  Holding de bancos; olhar o desconto. "},
        headers=WEB,
    )
    bulk = api.put(
        "/assets/profiles",
        json={"items": [{"ticker": "ITSA4", "sector": "Financeiro"}]},
        headers=WEB,
    )

    assert saved.status_code == 200, saved.text
    assert bulk.status_code == 200, bulk.text
    item = profiles(api)["ITSA4"]
    assert (item["notes"], item["sector"]) == ("Holding de bancos; olhar o desconto.", "Financeiro")
    cleared = api.put("/assets/ITSA4/notes", json={"notes": "   "}, headers=WEB)
    assert cleared.json()["notes"] is None


def test_notes_refuse_account_numbers_and_long_texts(api: TestClient) -> None:
    login_with_trades(api)

    cpf = api.put("/assets/ITSA4/notes", json={"notes": "CPF 123.456.789-09"}, headers=WEB)
    long = api.put("/assets/ITSA4/notes", json={"notes": "a" * 1001}, headers=WEB)

    assert cpf.status_code == 422
    assert long.status_code == 422
    assert profiles(api)["ITSA4"]["notes"] is None


def test_notes_drop_invisible_characters_before_looking_for_account_numbers(
    api: TestClient,
) -> None:
    login_with_trades(api)

    hidden_cpf = api.put(
        "/assets/ITSA4/notes", json={"notes": "CPF 123\u00ad456\u00ad789\u00ad09"}, headers=WEB
    )
    hidden_account = api.put(
        "/assets/ITSA4/notes", json={"notes": "conta 1234\u200b5678"}, headers=WEB
    )
    underscores = api.put("/assets/ITSA4/notes", json={"notes": "1234_5678_9012"}, headers=WEB)
    lines = api.put(
        "/assets/ITSA4/notes", json={"notes": "Tese:\n- dividendos\x00\n- teto 12"}, headers=WEB
    )

    assert hidden_cpf.status_code == 422
    assert hidden_account.status_code == 422
    assert underscores.status_code == 422
    assert lines.status_code == 200, lines.text
    assert lines.json()["notes"] == "Tese:\n- dividendos\n- teto 12"


def test_clearing_the_profile_keeps_the_notes(api: TestClient) -> None:
    login_with_trades(api)
    api.put("/assets/ITSA4/profile", json={"sector": "Financeiro"}, headers=WEB)
    api.put("/assets/ITSA4/notes", json={"notes": "minha tese"}, headers=WEB)

    cleared = api.delete("/assets/ITSA4/profile", headers=WEB)

    assert cleared.status_code == 204, cleared.text
    item = api.get("/assets/ITSA4/profile", headers=WEB).json()
    assert (item["sector"], item["notes"]) == (None, "minha tese")


def test_another_person_never_sees_or_changes_my_notes(api: TestClient) -> None:
    login_with_trades(api)
    api.put("/assets/ITSA4/notes", json={"notes": "minha tese"}, headers=WEB)

    login_with_trades(api, "bia@example.com")

    assert api.get("/assets/ITSA4/profile", headers=WEB).json()["notes"] is None
    api.put("/assets/ITSA4/notes", json={"notes": "outra"}, headers=WEB)
    api.cookies.clear()
    back = api.post(
        "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )
    assert back.status_code == 200, back.text
    assert api.get("/assets/ITSA4/profile", headers=WEB).json()["notes"] == "minha tese"


def test_notes_need_the_web_header(api: TestClient) -> None:
    login_with_trades(api)

    assert api.put("/assets/ITSA4/notes", json={"notes": "x"}).status_code == 403
    assert api.get("/assets/ITSA4/profile").status_code == 403


def test_the_annual_fee_is_saved_alone_and_survives_the_rest(api: TestClient) -> None:
    login_with_trades(api)
    api.put("/assets/ITSA4/profile", json={"sector": "Financeiro"}, headers=WEB)

    saved = api.put("/assets/ITSA4/fee", json={"annual_fee_pct": "0.30"}, headers=WEB)

    assert saved.status_code == 200, saved.text
    assert (saved.json()["annual_fee_pct"], saved.json()["sector"]) == ("0.3", "Financeiro")
    api.put("/assets/profiles", json={"items": [{"ticker": "ITSA4"}]}, headers=WEB)
    api.delete("/assets/ITSA4/profile", headers=WEB)
    assert profiles(api)["ITSA4"]["annual_fee_pct"] == "0.3"
    export = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert [item["annual_fee_pct"] for item in export["asset_profiles"]] == ["0.3000"]
    cleared = api.put("/assets/ITSA4/fee", json={"annual_fee_pct": None}, headers=WEB)
    assert cleared.json()["annual_fee_pct"] is None


@pytest.mark.parametrize("fee", ["-0.1", "20.01", "0.12345", "x"])
def test_a_bad_annual_fee_is_refused(api: TestClient, fee: str) -> None:
    login_with_trades(api)

    response = api.put("/assets/ITSA4/fee", json={"annual_fee_pct": fee}, headers=WEB)

    assert response.status_code == 422


def test_the_annual_fee_belongs_to_one_person(api: TestClient) -> None:
    login_with_trades(api)
    body = {"annual_fee_pct": "0.30"}
    api.put("/assets/ITSA4/fee", json=body, headers=WEB)

    assert api.put("/assets/PETR4/fee", json=body, headers=WEB).status_code == 404
    assert api.put("/assets/ITSA4/fee", json=body).status_code == 403
    login_with_trades(api, "bia@example.com")
    assert profiles(api)["ITSA4"]["annual_fee_pct"] is None


def test_a_new_code_keeps_the_notes_and_the_fee_of_the_old_one(api: TestClient) -> None:
    login_with_trades(api)
    api.put("/assets/ITSA4/notes", json={"notes": "minha tese"}, headers=WEB)
    api.put("/assets/ITSA4/fee", json={"annual_fee_pct": "0.30"}, headers=WEB)
    api.put("/assets/WEGE3/profile", json={"sector": "Bens Industriais"}, headers=WEB)

    renamed = api.put("/assets/aliases", json={"old": "ITSA4", "new": "WEGE3"}, headers=WEB)

    assert renamed.status_code == 200, renamed.text
    item = profiles(api)["WEGE3"]
    assert (item["notes"], item["annual_fee_pct"]) == ("minha tese", "0.3")


def follow(api: TestClient, ticker: str, currency: str = "BRL") -> None:
    sent = api.put(f"/watchlist/{ticker}", json={"currency": currency}, headers=WEB)
    assert sent.status_code == 200, sent.text


def test_a_watched_asset_has_the_same_profile_as_the_others(api: TestClient) -> None:
    """O acompanhado entra no cadastro marcado; comprado, deixa de ser só acompanhado."""
    login_with_trades(api)
    follow(api, "KNRI11")
    follow(api, "ITSA4")

    found = profiles(api)

    assert {ticker for ticker, item in found.items() if item["watched"]} == {"KNRI11"}
    body = {"sector": "Tijolo", "segment": "Híbrido", "manager": "Gestora Exemplo"}
    saved = api.put("/assets/KNRI11/profile", json=body, headers=WEB)
    assert saved.status_code == 200, saved.text
    assert (saved.json()["segment"], saved.json()["watched"]) == ("Híbrido", True)
    assert api.get("/assets/KNRI11/profile", headers=WEB).json()["sector"] == "Tijolo"
    assert api.put("/assets/KNRI11/notes", json={"notes": "ver"}, headers=WEB).status_code == 200
    assert api.delete("/assets/KNRI11/profile", headers=WEB).status_code == 204
    # Fora da lista e da carteira, o cadastro dele deixa de abrir.
    assert api.delete("/watchlist/KNRI11", headers=WEB).status_code == 204
    assert api.get("/assets/KNRI11/profile", headers=WEB).status_code == 404


def test_the_suggestion_also_fills_the_watched_assets(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    api.put("/assets/ITSA4/profile", json={"sector": "S", "segment": "G"}, headers=WEB)
    follow(api, "WEGE4")

    api.post("/assets/profiles/suggest?sources=todas", headers=WEB)

    assert profiles(api)["WEGE4"]["sector"] == "Bens Industriais"


def test_the_watched_assets_of_one_person_are_not_in_the_profile_of_another(
    api: TestClient,
) -> None:
    login_with_trades(api)
    follow(api, "KNRI11")

    login_with_trades(api, "bia@example.com")

    assert "KNRI11" not in profiles(api)
    for path in ("profile", "notes"):
        refused = api.put(f"/assets/KNRI11/{path}", json={}, headers=WEB)
        assert refused.status_code == 404
    assert api.get("/assets/KNRI11/profile", headers=WEB).status_code == 404
    chosen = api.put("/assets/KNRI11", json={"asset_class": "acoes"}, headers=WEB)
    assert chosen.status_code == 404


def test_another_spelling_of_the_sector_is_saved_as_the_standard_one(api: TestClient) -> None:
    login_with_trades(api)
    body = {"sector": "Papel FI-Ifra", "segment": "logistica"}
    api.put("/assets/HGLG11/profile", json=body, headers=WEB)
    saved = profiles(api)["HGLG11"]

    assert (saved["sector"], saved["segment"]) == ("Papel FI-Infra", "Logística")
