"""Marcação na curva (estimativa bruta) e valor pelo Tesouro dos investimentos por valor
(ADR 0020), com CDI, IPCA e Tesouro falsos do conftest e dados sintéticos."""

from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import get_treasury_provider, today
from carteira.domain.fixed_income import business_days
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 11, 16)
CENTS = Decimal("0.01")
CDB = {
    "name": "CDB Exemplo",
    "asset_class": "renda_fixa",
    "currency": "BRL",
    "maturity_date": "2028-01-03",
    "indexer": {"kind": "cdi", "rate": "110"},
    "first_entry": {"entry_date": "2026-01-05", "kind": "deposit", "amount": "1000.00"},
}
PREFIXADO = {
    "name": "Tesouro Prefixado 2029",
    "asset_class": "tesouro",
    "currency": "BRL",
    "maturity_date": "2029-01-01",
    "indexer": {"kind": "prefixed", "rate": "12"},
    "treasury": {"bond": "prefixado", "quantity": "2.37"},
    "first_entry": {"entry_date": "2026-11-16", "kind": "deposit", "amount": "1000.00"},
}


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def create(api: TestClient, payload: dict[str, object]) -> str:
    response = api.post("/holdings", json=payload, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def weekdays(start: date, end: date) -> int:
    return sum(1 for i in range((end - start).days) if (start + timedelta(i)).weekday() < 5)


def test_cdi_holding_is_marked_with_published_cdi_and_projected_to_maturity(
    api: TestClient,
) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, CDB)

    detail = api.get(f"/holdings/{holding_id}").json()
    [listed] = api.get("/holdings").json()

    projection = detail["holding"]["projection"]
    # Dias passados: o CDI falso (0,04% em todo dia de semana) já guardado, a 110%.
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        today_value = 1000 * (1 + Decimal("0.0004") * Decimal("1.1")) ** weekdays(
            date(2026, 1, 5), TODAY
        )
        cdi_year = ((1 + Decimal("0.0004")) ** 252 - 1) * 100
        later = business_days(TODAY, date(2028, 1, 3))
        daily = ((1 + cdi_year / 100) ** (Decimal(1) / 252) - 1) * Decimal("1.1")
        at_maturity = today_value * (1 + daily) ** later
    assert projection["value_today"] == str(today_value.quantize(CENTS))
    assert projection["at_maturity"] == str(at_maturity.quantize(CENTS))
    assert detail["premises"]["cdi_annual_pct"] == str(cdi_year.quantize(CENTS))
    assert detail["premises"]["cdi_days"] > 0
    assert detail["holding"]["indexer"] == {"kind": "cdi", "rate": "110"}
    assert listed["projection"] == projection


def test_selic_plus_rate_uses_the_selic_and_not_the_cdi(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    selic = {**CDB, "name": "Tesouro Selic", "indexer": {"kind": "selic", "rate": "0.116"}}

    detail = api.get(f"/holdings/{create(api, selic)}").json()

    days = weekdays(date(2026, 1, 5), TODAY)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        spread = Decimal("1.00116") ** (Decimal(1) / 252)
        value = 1000 * (Decimal("1.0005") * spread) ** days
        year = (Decimal("1.0005") ** 252 - 1) * 100
    assert detail["holding"]["projection"]["value_today"] == str(value.quantize(CENTS))
    assert detail["premises"]["selic_annual_pct"] == str(year.quantize(CENTS))
    assert detail["premises"]["selic_days"] > 0
    assert detail["premises"]["cdi_annual_pct"] is None
    assert detail["holding"]["indexer"] == {"kind": "selic", "rate": "0.116"}


def test_selic_rate_out_of_range_is_refused(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    wrong = {**CDB, "indexer": {"kind": "selic", "rate": "14.25"}}

    assert api.post("/holdings", json=wrong, headers=WEB).status_code == 422


def test_prefixed_and_ipca_projections(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    prefixed_id = create(api, {**PREFIXADO, "treasury": None})
    ipca = {**PREFIXADO, "name": "IPCA+", "indexer": {"kind": "ipca", "rate": "6"}}
    ipca_id = create(api, {**ipca, "treasury": None})

    prefixed = api.get(f"/holdings/{prefixed_id}").json()
    ipca_detail = api.get(f"/holdings/{ipca_id}").json()

    days = business_days(TODAY, date(2029, 1, 1))
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        expected = 1000 * Decimal("1.12") ** (Decimal(days) / 252)
        ipca_year = (Decimal("1.004") ** 12 - 1) * 100
        # (1 + IPCA) x (1 + 6%) ao ano, levado ao dia útil e composto até o vencimento.
        ipca_daily = ((1 + ipca_year / 100) * Decimal("1.06")) ** (Decimal(1) / 252)
        ipca_expected = 1000 * ipca_daily**days
    assert prefixed["holding"]["projection"]["at_maturity"] == str(expected.quantize(CENTS))
    assert prefixed["holding"]["projection"]["value_today"] == "1000.00"
    assert prefixed["premises"] is None  # prefixado não usa premissa
    assert ipca_detail["premises"]["ipca_12m_pct"] == str(ipca_year.quantize(CENTS))
    assert ipca_detail["premises"]["ipca_until"] == "2026-10"
    assert ipca_detail["holding"]["projection"]["at_maturity"] == str(ipca_expected.quantize(CENTS))


def test_without_indexer_or_past_maturity_there_is_no_projection(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    plain = create(api, {**CDB, "indexer": None})
    matured = create(api, {**CDB, "maturity_date": "2026-10-01"})

    assert api.get(f"/holdings/{plain}").json()["holding"]["projection"] is None
    projection = api.get(f"/holdings/{matured}").json()["holding"]["projection"]
    assert projection["at_maturity"] is None
    assert projection["value_today"] is not None


def test_detail_compares_each_balance_with_the_curve_since_the_deposit(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    first = {"entry_date": "2025-11-17", "kind": "deposit", "amount": "1000.00"}
    holding_id = create(api, {**PREFIXADO, "treasury": None, "first_entry": first})
    balance = {"entry_date": "2026-11-16", "kind": "balance", "amount": "1100.00"}
    sent = api.post(f"/holdings/{holding_id}/entries", json=balance, headers=WEB)
    assert sent.status_code == 201, sent.text

    growth = api.get(f"/holdings/{holding_id}").json()["growth"]

    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        days = Decimal(business_days(date(2025, 11, 17), TODAY))
        projected = (1000 * Decimal("1.12") ** (days / 252)).quantize(CENTS)
    assert growth["today"] == "2026-11-16"
    assert growth["points"][0] == {"day": "2025-11-17", "value": "1000.00"}
    assert growth["points"][-1]["day"] == "2029-01-01"
    [real] = growth["reals"]
    assert (real["value"], real["source"]) == ("1100.00", "balance")
    assert real["projected"] == str(projected)
    assert real["gap"] == str(Decimal("1100.00") - projected)


def test_treasury_value_comes_only_with_the_quotes_opt_in(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, PREFIXADO)
    other_id = create(api, {**PREFIXADO, "maturity_date": "2035-05-15"})

    without = api.get(f"/holdings/{holding_id}").json()["holding"]
    with_quotes = api.get(f"/holdings/{holding_id}?quotes=true", headers=WEB).json()["holding"]
    listed = {h["id"]: h for h in api.get("/holdings?quotes=true", headers=WEB).json()}

    assert without["treasury_quote"] is None
    assert without["treasury"] == {"bond": "prefixado", "quantity": "2.37"}
    assert with_quotes["treasury_quote"] == {
        "value": "1809.07",
        "unit_price": "763.32",
        "rate": "14.00",
        "base_date": "2026-11-13",
    }
    assert listed[holding_id]["treasury_quote"]["value"] == "1809.07"
    assert listed[other_id]["treasury_quote"] is None  # título sem preço no arquivo


def test_treasury_history_comes_only_with_the_quotes_opt_in(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    first = {"entry_date": "2026-01-05", "kind": "deposit", "amount": "1700.00"}
    holding_id = create(api, {**PREFIXADO, "first_entry": first})

    without = api.get(f"/holdings/{holding_id}").json()["growth"]
    market = api.get(f"/holdings/{holding_id}?quotes=true", headers=WEB).json()["growth"]["market"]

    assert without["market"] == []
    # Outubro de 2025 é de antes da compra. Quantidade: 2,37.
    assert [(p["day"], p["value"], p["source"]) for p in market] == [
        ("2026-09-30", "1777.50", "treasury"),
        ("2026-10-30", "1801.20", "treasury"),
        ("2026-11-13", "1809.07", "treasury"),
    ]
    assert market[0]["projected"] is not None


def test_treasury_provider_is_not_called_without_opt_in(api: TestClient) -> None:
    class Exploding:
        def prices(self) -> dict[object, object]:
            raise AssertionError("sem opt-in nada sai")

        def history(self, _key: object) -> list[object]:
            raise AssertionError("sem opt-in nada sai")

    api.app.dependency_overrides[get_treasury_provider] = Exploding  # type: ignore[attr-defined]
    login_as(api, "ana@example.com")
    holding_id = create(api, PREFIXADO)

    assert api.get(f"/holdings/{holding_id}").status_code == 200
    assert api.get("/holdings").status_code == 200
    # Com opt-in mas sem título ligado também não busca.
    plain = create(api, {**PREFIXADO, "treasury": None})
    api.delete(f"/holdings/{holding_id}", headers=WEB)
    assert api.get(f"/holdings/{plain}?quotes=true", headers=WEB).status_code == 200


def test_quotes_opt_in_requires_the_web_header(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, PREFIXADO)

    assert api.get("/holdings?quotes=true").status_code == 403
    assert api.get(f"/holdings/{holding_id}?quotes=true").status_code == 403
    cross = {**WEB, "sec-fetch-site": "cross-site"}
    assert api.get("/holdings?quotes=true", headers=cross).status_code == 403


@pytest.mark.parametrize(
    "extra",
    [
        {"indexer": {"kind": "cdi", "rate": "0"}},
        {"indexer": {"kind": "cdi", "rate": "301"}},
        {"indexer": {"kind": "prefixed", "rate": "150"}},
        {"indexer": {"kind": "ipca", "rate": "31"}},
        {"indexer": {"kind": "selic", "rate": "100"}},
        {"indexer": {"kind": "cdi", "rate": "100.12345"}},
        {"treasury": {"bond": "prefixado", "quantity": "1.001"}},
        {"treasury": {"bond": "prefixado", "quantity": "0"}},
        {"treasury": {"bond": "inventado", "quantity": "1"}},
        {"treasury": {"bond": "prefixado", "quantity": "1"}, "maturity_date": None},
        {"currency": "USD", "asset_class": "caixa"},
    ],
)
def test_bad_indexer_or_treasury_is_refused(api: TestClient, extra: dict[str, object]) -> None:
    login_as(api, "ana@example.com")

    response = api.post("/holdings", json={**PREFIXADO, **extra}, headers=WEB)

    assert response.status_code == 422, response.text


def test_indexer_and_treasury_are_edited_cleared_and_exported(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, PREFIXADO)

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "holdings"
    ][0]
    edited = {k: v for k, v in PREFIXADO.items() if k not in {"first_entry", "treasury"}}
    edited["indexer"] = None
    assert api.put(f"/holdings/{holding_id}", json=edited, headers=WEB).status_code == 204
    cleared = api.get(f"/holdings/{holding_id}").json()["holding"]

    assert (exported["index_kind"], exported["index_rate"]) == ("prefixed", "12.0000")
    assert (exported["treasury_bond"], exported["treasury_quantity"]) == (
        "prefixado",
        "2.3700000000",
    )
    assert (cleared["indexer"], cleared["treasury"], cleared["projection"]) == (None, None, None)


def test_people_never_see_each_others_curve_or_treasury(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    holding_id = create(api, PREFIXADO)
    login_as(api, "bia@example.com")

    assert api.get("/holdings?quotes=true", headers=WEB).json() == []
    assert api.get(f"/holdings/{holding_id}?quotes=true", headers=WEB).status_code == 404
    assert api.put(f"/holdings/{holding_id}", json=PREFIXADO, headers=WEB).status_code == 404


def test_market_premises_give_cdi_and_ipca_without_any_holding(api: TestClient) -> None:
    """O simulador parte do CDI e do IPCA de 12 meses mesmo sem renda fixa cadastrada."""
    login_as(api, "ana@example.com")

    response = api.get("/market/premises", headers=WEB)

    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        cdi_year = ((1 + Decimal("0.0004")) ** 252 - 1) * 100
        ipca_year = (Decimal("1.004") ** 12 - 1) * 100
    assert response.status_code == 200
    body = response.json()
    assert body["cdi_annual_pct"] == str(cdi_year.quantize(CENTS))
    assert body["cdi_days"] > 0
    assert body["ipca_12m_pct"] == str(ipca_year.quantize(CENTS))
    assert body["ipca_until"] == "2026-10"


def test_market_premises_are_empty_with_benchmarks_off(api: TestClient) -> None:
    from carteira.api.deps import get_inflation_provider, get_rate_provider  # noqa: PLC0415

    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    saved = {dep: overrides[dep] for dep in (get_rate_provider, get_inflation_provider)}
    overrides[get_rate_provider] = lambda: None
    overrides[get_inflation_provider] = lambda: None
    try:
        login_as(api, "bia@example.com")
        body = api.get("/market/premises", headers=WEB).json()
    finally:
        overrides.update(saved)
    assert body["cdi_annual_pct"] is None
    assert body["ipca_12m_pct"] is None


def test_market_premises_need_login(api: TestClient) -> None:
    api.cookies.clear()
    assert api.get("/market/premises", headers=WEB).status_code == 401


def test_market_premises_need_the_web_header(api: TestClient) -> None:
    login_as(api, "caio@example.com")
    assert api.get("/market/premises").status_code == 403


@pytest.mark.fiscal
def test_net_estimate_follows_the_tax_regime(api: TestClient) -> None:
    """Caso rf-001: CDB pela tabela regressiva (315 dias = 20%; vencimento com 728 dias =
    15%), LCI isenta e Tesouro pela tabela mesmo sem informar."""
    login_as(api, "ana@example.com")
    cdb = create(api, {**CDB, "tax_regime": "regressive"})
    lci = create(api, {**CDB, "name": "LCI Exemplo", "tax_regime": "exempt"})
    plain = create(api, CDB)
    tesouro = create(api, {**PREFIXADO, "treasury": None})

    projection = api.get(f"/holdings/{cdb}").json()["holding"]["projection"]
    gross = Decimal(projection["value_today"])
    tax = ((gross - 1000) * Decimal("0.20")).quantize(CENTS)
    assert projection["net_today"] == {
        "iof": "0.00",
        "income_tax": str(tax),
        "net": str(gross - tax),
    }
    maturity = Decimal(projection["at_maturity"])
    assert projection["net_at_maturity"]["income_tax"] == str(
        ((maturity - 1000) * Decimal("0.15")).quantize(CENTS)
    )
    exempt = api.get(f"/holdings/{lci}").json()["holding"]
    assert exempt["tax_regime"] == "exempt"
    assert exempt["projection"]["net_today"]["net"] == exempt["projection"]["value_today"]
    assert api.get(f"/holdings/{plain}").json()["holding"]["projection"]["net_today"] is None
    treasury = api.get(f"/holdings/{tesouro}").json()["holding"]["projection"]
    assert treasury["net_today"] == {"iof": "0.00", "income_tax": "0.00", "net": "1000.00"}
    exported = {
        h["name"]: h
        for h in api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
            "holdings"
        ]
    }
    assert exported["LCI Exemplo"]["tax_regime"] == "exempt"


@pytest.mark.parametrize(
    "payload",
    [
        {**PREFIXADO, "tax_regime": "exempt"},
        {**CDB, "asset_class": "fundos", "indexer": None, "tax_regime": "regressive"},
        {**CDB, "tax_regime": "isento"},
    ],
)
def test_incoherent_tax_regime_is_refused(api: TestClient, payload: dict[str, object]) -> None:
    login_as(api, "ana@example.com")

    response = api.post("/holdings", json=payload, headers=WEB)

    assert response.status_code == 422, response.text


COMPARE = {
    "amount": "10000.00",
    "until": "2028-11-16",
    "options": [
        {"indexer": {"kind": "cdi", "rate": "100"}, "tax_regime": "regressive"},
        {"indexer": {"kind": "cdi", "rate": "90"}, "tax_regime": "flat"},
        {"indexer": {"kind": "selic", "rate": "0.1"}, "tax_regime": "regressive"},
    ],
}


@pytest.mark.fiscal
def test_compare_gives_the_net_of_each_option_and_saves_nothing(api: TestClient) -> None:
    """Caso rf-002: CDB, letra isenta e Tesouro Selic no mesmo prazo."""
    login_as(api, "ana@example.com")

    response = api.post("/market/fixed-income/compare", json=COMPARE, headers=WEB)

    assert response.status_code == 200, response.text
    body = response.json()
    cdb, letter, treasury = body["results"]
    assert body["today"] == str(TODAY)
    assert cdb["cdb_cdi_pct"] == "100.00"
    assert letter["income_tax"] == "0.00"
    assert Decimal(letter["cdb_cdi_pct"]) > 100
    earned = Decimal(cdb["gross"]) - 10000
    assert cdb["income_tax"] == str((earned * Decimal("0.15")).quantize(CENTS))
    assert Decimal(cdb["net"]) == Decimal(cdb["gross"]) - Decimal(cdb["income_tax"])
    assert treasury is not None
    # Nenhuma opção usa o IPCA: nem é buscado.
    assert body["premises"]["ipca_12m_pct"] is None
    assert body["premises"]["selic_annual_pct"] is not None
    assert api.get("/holdings").json() == []


@pytest.mark.parametrize(
    "extra",
    [
        {"until": "2026-11-16"},
        {"until": "2067-01-01"},
        {"amount": "0"},
        {"amount": "10.001"},
        {"amount": "NaN"},
        {"amount": "Infinity"},
        {"amount": "1000000000000.00"},
        {"options": []},
        {"options": COMPARE["options"] * 3},  # type: ignore[operator]
        {"options": [{"indexer": {"kind": "ipca", "rate": "31"}, "tax_regime": "flat"}]},
        {"options": [{"indexer": {"kind": "cdi", "rate": "90"}, "tax_regime": "exempt"}]},
        {"days": ["2026-11-16"]},
        {"days": ["2067-01-01"]},
        {"days": ["2027-11-16"] * 41},
        {"rates_shift": "20.01"},
        {"ipca_shift": "NaN"},
    ],
)
def test_compare_refuses_bad_input(api: TestClient, extra: dict[str, object]) -> None:
    login_as(api, "ana@example.com")

    response = api.post("/market/fixed-income/compare", json={**COMPARE, **extra}, headers=WEB)

    assert response.status_code == 422, response.text


def test_compare_draws_the_other_days_in_the_scenario(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    days: dict[str, object] = {"days": ["2028-11-16", "2027-11-16", "2027-11-16"]}

    def ask(extra: dict[str, object]) -> dict[str, Any]:
        response = api.post("/market/fixed-income/compare", json={**COMPARE, **extra}, headers=WEB)
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    base, lower = ask(days), ask({**days, "rates_shift": "-2"})

    assert [point["until"] for point in base["curve"]] == ["2027-11-16", "2028-11-16"]
    # A data escolhida, na curva, dá o mesmo líquido do resultado.
    assert base["curve"][1]["nets"] == [item["net"] for item in base["results"]]
    before, after = (Decimal(x["premises"]["cdi_annual_pct"]) for x in (base, lower))
    assert before - after == 2
    assert Decimal(lower["results"][0]["net"]) < Decimal(base["results"][0]["net"])
    assert ask({})["curve"] == []


def test_compare_needs_login_and_the_web_header(api: TestClient) -> None:
    api.cookies.clear()
    assert api.post("/market/fixed-income/compare", json=COMPARE, headers=WEB).status_code == 401
    login_as(api, "caio@example.com")
    assert api.post("/market/fixed-income/compare", json=COMPARE).status_code == 403
