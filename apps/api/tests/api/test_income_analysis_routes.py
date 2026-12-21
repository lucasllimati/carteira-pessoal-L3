"""`GET /income/analysis`: proventos filtrados por período, tipo, classe e ativo (banco real)."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import AssetProfileRepository, UserRepository
from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
INCOME = [
    {"pay_date": "2026-01-15", "ticker": "ITSA4", "kind": "dividendo", "amount": "10.00"},
    {"pay_date": "2026-01-14", "ticker": "HGLG11", "kind": "rendimento", "amount": "30.00"},
    {"pay_date": "2026-02-13", "ticker": "HGLG11", "kind": "rendimento", "amount": "30.00"},
    {"pay_date": "2026-03-16", "ticker": "ITSA4", "kind": "jcp", "amount": "20.00"},
]


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 3, 31)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up_with_income(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    for item in INCOME:
        assert api.post("/income", json=item, headers=WEB).status_code == 201


def test_default_period_is_the_last_twelve_months(api: TestClient) -> None:
    sign_up_with_income(api)

    body = api.get("/income/analysis", headers=WEB).json()

    assert (body["start"], body["end"], body["months_count"]) == ("2025-04", "2026-03", 12)
    assert body["totals"] == [{"currency": "BRL", "total": "90.00", "monthly_average": "7.50"}]


def test_filters_change_totals_groups_and_series(api: TestClient) -> None:
    sign_up_with_income(api)

    body = api.get(
        "/income/analysis",
        params={"start": "2026-01", "end": "2026-03", "asset_class": "fiis"},
        headers=WEB,
    ).json()

    assert body["totals"] == [{"currency": "BRL", "total": "60.00", "monthly_average": "20.00"}]
    assert [(m["month"], m["amount"]) for m in body["by_month"]] == [
        ("2026-01", "30.00"),
        ("2026-02", "30.00"),
        ("2026-03", "0.00"),
    ]
    assert [g["key"] for g in body["by_ticker"]] == ["HGLG11"]
    assert body["by_class"][0] | {"share_pct": body["by_class"][0]["share_pct"]} == {
        "key": "fiis",
        "currency": "BRL",
        "total": "60.00",
        "monthly_average": "20.00",
        "share_pct": "100.00",
        "months_paid": 2,
        "parts": [],
    }
    assert body["available_tickers"] == ["HGLG11", "ITSA4"]


def test_several_values_of_one_filter(api: TestClient) -> None:
    sign_up_with_income(api)

    body = api.get(
        "/income/analysis?start=2026-01&end=2026-03&kind=dividendo&kind=jcp", headers=WEB
    ).json()

    assert body["totals"][0]["total"] == "30.00"


@pytest.mark.parametrize(
    "params",
    [
        {"start": "2026-13"},
        {"start": "2026-05", "end": "2026-01"},
        {"start": "1990-01"},
        {"start": "1900-01", "end": "9999-12"},
    ],
)
def test_invalid_periods_are_422(api: TestClient, params: dict[str, str]) -> None:
    sign_up_with_income(api)

    assert api.get("/income/analysis", params=params, headers=WEB).status_code == 422


def test_analysis_belongs_to_its_owner(api: TestClient) -> None:
    sign_up_with_income(api, "ana@example.com")
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    body = api.get("/income/analysis", headers=WEB).json()

    assert body["totals"] == []
    assert body["available_tickers"] == []


def test_analysis_needs_login(api: TestClient) -> None:
    api.cookies.clear()

    assert api.get("/income/analysis", headers=WEB).status_code == 401


def test_the_average_is_rounded_half_even_only_at_the_edge(api: TestClient) -> None:
    """R$ 0,25 em 2 meses = 0,125: HALF_EVEN dá 0,12 (HALF_UP daria 0,13)."""
    api.cookies.clear()
    api.post("/auth/register", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB)
    item = {"pay_date": "2026-03-16", "ticker": "ITSA4", "kind": "dividendo", "amount": "0.25"}
    assert api.post("/income", json=item, headers=WEB).status_code == 201

    body = api.get(
        "/income/analysis", params={"start": "2026-02", "end": "2026-03"}, headers=WEB
    ).json()

    assert body["totals"] == [{"currency": "BRL", "total": "0.25", "monthly_average": "0.12"}]


@pytest.mark.parametrize(
    "query",
    [
        "&".join(["kind=dividendo"] * 51),
        "kind=aluguel",
        "asset_class=cripto_inexistente",
        "ticker=" + "A" * 13,
        "ticker=",
        "split=ticker",
        "sector=" + "A" * 61,
        "&".join(["sector=Papel"] * 51),
        "&".join(["code=KNRI13"] * 51),
        "code=" + "A" * 13,
        "code=",
        "code=%20",
        "split=outro",
    ],
)
def test_filter_values_are_validated(api: TestClient, query: str) -> None:
    sign_up_with_income(api)

    assert api.get(f"/income/analysis?{query}", headers=WEB).status_code == 422


def test_analysis_is_of_the_portfolio_in_use(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    """Proventos da principal não entram na análise da Carteira 2 da mesma pessoa."""
    sign_up_with_income(api)
    with session_factory.begin() as session:
        user = UserRepository(session).get_by_email("ana@example.com")
        assert user is not None
        second = str(PortfolioRepository(session).add(user.id, "Carteira 2").id)
        # O cadastro é da pessoa, não da carteira: o setor não pode vazar para a Carteira 2.
        AssetProfileRepository(session).save(
            user.id,
            "ITSA4",
            sector="Financeiro",
            segment=None,
            manager=None,
            administrator=None,
            region=None,
        )

    body = api.get("/income/analysis", headers={**WEB, "x-carteira-portfolio": second}).json()

    assert body["totals"] == []
    assert body["available_tickers"] == []
    assert body["available_sectors"] == []
    assert body["by_sector"] == []


def test_the_portfolio_of_another_person_is_404(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up_with_income(api, "ana@example.com")
    with session_factory.begin() as session:
        user = UserRepository(session).get_by_email("ana@example.com")
        assert user is not None
        hers = str(PortfolioRepository(session).add(user.id, "Carteira 2").id)
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    response = api.get("/income/analysis", headers={**WEB, "x-carteira-portfolio": hers})

    assert response.status_code == 404


def test_the_rolling_average_comes_per_month_with_how_many_months_it_used(
    api: TestClient,
) -> None:
    sign_up_with_income(api)

    body = api.get(
        "/income/analysis", params={"start": "2025-12", "end": "2026-03"}, headers=WEB
    ).json()

    # Dezembro, antes do primeiro provento, fica de fora; depois, 40, 70/2, 90/3.
    assert body["rolling_average"] == [
        {"month": "2026-01", "currency": "BRL", "amount": "40.00", "months": 1},
        {"month": "2026-02", "currency": "BRL", "amount": "35.00", "months": 2},
        {"month": "2026-03", "currency": "BRL", "amount": "30.00", "months": 3},
    ]


def test_sector_filter_and_split_by_month(api: TestClient) -> None:
    """HGLG11 cai na lista fixa de FIIs (Tijolo); ITSA4 fica sem setor até o cadastro."""
    sign_up_with_income(api)
    period = {"start": "2026-01", "end": "2026-03"}

    split = api.get("/income/analysis", params={**period, "split": "sector"}, headers=WEB).json()
    bricks = api.get("/income/analysis", params={**period, "sector": "Tijolo"}, headers=WEB).json()
    unknown = api.get("/income/analysis", params={**period, "sector": ""}, headers=WEB).json()

    assert split["available_sectors"] == ["", "Tijolo"]
    assert split["month_split"] == [
        {"month": "2026-01", "currency": "BRL", "key": "", "amount": "10.00"},
        {"month": "2026-01", "currency": "BRL", "key": "Tijolo", "amount": "30.00"},
        {"month": "2026-02", "currency": "BRL", "key": "Tijolo", "amount": "30.00"},
        {"month": "2026-03", "currency": "BRL", "key": "", "amount": "20.00"},
    ]
    assert bricks["totals"][0]["total"] == "60.00"
    assert bricks["month_split"] == []
    assert unknown["totals"][0]["total"] == "30.00"


def test_the_sector_comes_from_the_registry_of_the_same_person(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    """O setor que a Ana cadastrou vale para ela e não aparece na análise da Bia."""
    sign_up_with_income(api, "ana@example.com")
    with session_factory.begin() as session:
        ana = UserRepository(session).get_by_email("ana@example.com")
        assert ana is not None
        AssetProfileRepository(session).save(
            ana.id,
            "ITSA4",
            sector="Holding da Ana",
            segment=None,
            manager=None,
            administrator=None,
            region=None,
        )
    hers = api.get("/income/analysis", headers=WEB).json()
    sign_up_with_income(api, "bia@example.com")
    other = api.get("/income/analysis", headers=WEB).json()

    assert hers["available_sectors"] == ["Holding da Ana", "Tijolo"]
    assert other["available_sectors"] == ["", "Tijolo"]
