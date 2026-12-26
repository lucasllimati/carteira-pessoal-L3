"""`GET /tax/foreign`: apuração anual do exterior em dólar e em reais (PTAX falsa, banco real).

Caso `docs/fiscal/casos/exterior-001-apuracao-anual.md`, com valores sintéticos.
"""

from collections.abc import Iterator, Mapping
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import get_ptax_buy_provider, get_ptax_provider, today
from carteira.api.routes.income import get_dividend_provider
from carteira.domain.money import Currency

pytestmark = [pytest.mark.integration, pytest.mark.fiscal]

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "20/03/2025;VOO;compra;2;500,00;0;USD",
        "21/05/2025;VOO;venda;1;600,00;0;USD",
        "10/03/2025;ITSA4;compra;100;10,00;0;BRL",
    ]
).encode()
DIVIDEND = {
    "pay_date": "2025-06-16",
    "ticker": "VOO",
    "kind": "dividendo",
    "amount": "7.00",
    "withheld": "3.00",
    "currency": "USD",
}


class FakeRates:
    def __init__(self, rates: dict[date, str]) -> None:
        self.rates = {day: Decimal(value) for day, value in rates.items()}
        self.asked: list[tuple[date, date]] = []

    def usd_sell(self, start: date, end: date) -> dict[date, Decimal]:
        self.asked.append((start, end))
        return self.rates

    def usd_buy(self, start: date, end: date) -> dict[date, Decimal]:
        self.asked.append((start, end))
        return self.rates


SELL = FakeRates({date(2025, 3, 20): "5.00", date(2025, 5, 21): "6.00", date(2025, 6, 16): "6.00"})
BUY = FakeRates({date(2025, 6, 16): "5.99"})


@pytest.fixture(autouse=True)
def rates(api: TestClient) -> Iterator[None]:
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_ptax_provider] = lambda: SELL
    overrides[get_ptax_buy_provider] = lambda: BUY
    overrides[today] = lambda: date(2026, 12, 4)
    yield
    for key in (get_ptax_provider, get_ptax_buy_provider, today):
        overrides.pop(key, None)


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def load(api: TestClient) -> None:
    response = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert response.status_code == 201
    assert api.post("/income", json=DIVIDEND, headers=WEB).status_code == 201


def test_the_year_in_dollars_and_in_reais(api: TestClient) -> None:
    sign_up(api)
    load(api)

    response = api.get("/tax/foreign?year=2025", headers=WEB)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["disclaimer"] == "Confira com um contador; regras podem mudar."
    assert body["unavailable"] is None
    assert body["rate_pct"] == "15.00"
    [sale] = body["sales"]
    assert (sale["ticker"], sale["proceeds_usd"], sale["proceeds_brl"]) == (
        "VOO",
        "600.00",
        "3600.00",
    )
    assert (sale["cost_usd"], sale["cost_brl"]) == ("500.00", "2500.00")
    assert (sale["profit_usd"], sale["profit_brl"]) == ("100.00", "1100.00")
    assert (sale["ptax"], sale["ptax_date"]) == ("6.0000", "2025-05-21")
    [income] = body["income"]
    assert (income["gross_usd"], income["gross_brl"]) == ("10.00", "60.00")
    assert (income["withheld_usd"], income["withheld_brl"]) == ("3.00", "17.97")
    assert (income["ptax_buy"], income["credit"]) == ("5.9900", "9.00")
    totals = body["totals"]
    assert (totals["result_usd"], totals["result_brl"]) == ("110.00", "1160.00")
    assert (totals["tax_before_credit"], totals["credit"], totals["tax_due"]) == (
        "174.00",
        "9.00",
        "165.00",
    )
    assert any("14.754" in s["citation"] for s in body["sources"])
    assert body["years"][0] == 2026
    assert "ITSA4" not in str(body)


def test_without_the_rate_nothing_is_computed(api: TestClient) -> None:
    sign_up(api)
    load(api)
    api.app.dependency_overrides[get_ptax_provider] = lambda: None  # type: ignore[attr-defined]

    body = api.get("/tax/foreign?year=2025", headers=WEB).json()

    assert body["totals"] is None
    assert "desligada" in body["unavailable"]


def test_a_missing_day_says_which(api: TestClient) -> None:
    sign_up(api)
    load(api)
    api.app.dependency_overrides[get_ptax_provider] = lambda: FakeRates({})  # type: ignore[attr-defined]

    body = api.get("/tax/foreign?year=2025", headers=WEB).json()

    assert body["totals"] is None
    assert "20/03/2025" in body["unavailable"]


def test_each_person_sees_only_their_own(api: TestClient) -> None:
    sign_up(api)
    load(api)
    sign_up(api, "bia@example.com")

    body = api.get("/tax/foreign?year=2025", headers=WEB).json()

    assert (body["sales"], body["income"], body["holdings"]) == ([], [], [])
    assert body["totals"]["tax_due"] == "0.00"


def test_the_holding_for_bens_e_direitos_in_dollars_and_reais(api: TestClient) -> None:
    """Caso exterior-002: custo em 31/12 pela PTAX de venda do dia de cada compra."""
    sign_up(api)
    load(api)

    body = api.get("/tax/foreign?year=2025", headers=WEB).json()

    [holding] = body["holdings"]
    assert (holding["ticker"], holding["group"], holding["code"]) == ("VOO", "03", "01")
    assert holding["country"] == "Estados Unidos"
    assert (holding["quantity_before"], holding["cost_before_brl"]) == ("0", "0.00")
    assert (holding["quantity"], holding["cost_usd"], holding["cost_brl"]) == (
        "1",
        "500.00",
        "2500.00",
    )
    assert "US$ 500,00 (R$ 2.500,00" in holding["description"]
    assert holding["description"].startswith("1 cota VOO, negociada nos Estados Unidos")
    assert holding["cost_pending"] is False
    assert any("grupo 03, código 01" in note for note in body["notes"])
    assert body["codes_confirmed"] is True


def test_a_year_without_the_checked_table_says_so(api: TestClient) -> None:
    """Caso exterior-002: em 2026 o código é o da última tabela conferida, com aviso."""
    sign_up(api)
    load(api)

    body = api.get("/tax/foreign?year=2026", headers=WEB).json()

    [holding] = body["holdings"]
    assert (holding["quantity_before"], holding["cost_before_brl"]) == ("1", "2500.00")
    assert (holding["quantity"], holding["cost_brl"]) == ("1", "2500.00")
    assert holding["code"] == "01"
    assert body["codes_confirmed"] is False


@pytest.mark.parametrize("year", ["2023", "2027"])
def test_years_without_the_rule_or_still_to_come_are_refused(api: TestClient, year: str) -> None:
    sign_up(api)

    assert api.get(f"/tax/foreign?year={year}", headers=WEB).status_code == 422


def test_needs_login_and_the_web_header(api: TestClient) -> None:
    assert api.get("/tax/foreign", headers=WEB).status_code == 401
    sign_up(api)
    assert api.get("/tax/foreign").status_code == 403


def test_the_tax_withheld_abroad_is_kept_and_can_be_corrected(api: TestClient) -> None:
    sign_up(api)
    load(api)
    [event] = api.get("/income", headers=WEB).json()["events"]
    assert (event["amount"], event["gross_amount"]) == ("7.00", "10.00")

    changed = api.put(f"/income/{event['id']}", json={**DIVIDEND, "withheld": "0"}, headers=WEB)

    assert changed.status_code == 200
    [event] = api.get("/income", headers=WEB).json()["events"]
    assert event["gross_amount"] == "7.00"


def test_correcting_the_amount_without_the_withheld_tax_clears_it(api: TestClient) -> None:
    sign_up(api)
    load(api)
    [event] = api.get("/income", headers=WEB).json()["events"]
    body = {k: v for k, v in DIVIDEND.items() if k != "withheld"} | {"amount": "6.00"}

    assert api.put(f"/income/{event['id']}", json=body, headers=WEB).status_code == 200

    [event] = api.get("/income", headers=WEB).json()["events"]
    assert (event["amount"], event["gross_amount"]) == ("6.00", None)


@pytest.mark.parametrize(
    "payload",
    [
        {**DIVIDEND, "currency": "BRL"},
        {**DIVIDEND, "withheld": "-1"},
        {**DIVIDEND, "withheld": "0.001"},
        {
            **{k: v for k, v in DIVIDEND.items() if k != "amount"},
            "per_share": "1",
            "ex_date": "2025-06-02",
        },
    ],
)
def test_the_withheld_tax_only_goes_with_a_dollar_total(
    api: TestClient, payload: dict[str, str]
) -> None:
    sign_up(api)

    assert api.post("/income", json=payload, headers=WEB).status_code == 422


class OneDividend:
    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, list[tuple[date, Decimal]] | None]:
        paid = [(date(2025, 6, 2), Decimal("0.50"))]
        return {ticker: paid if ticker == "VOO" else [] for ticker in requests}


def test_estimated_income_and_its_us_withholding_stay_out(api: TestClient) -> None:
    """O estimado traz bruto e líquido, mas nem o rendimento nem os 30% entram na apuração."""
    sign_up(api)
    response = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert response.status_code == 201
    before = api.get("/tax/foreign?year=2025", headers=WEB).json()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_dividend_provider] = OneDividend
    try:
        body = {"months": 240, "add_missing": True}
        assert api.post("/income/yahoo-check", json=body, headers=WEB).json()["created"] == 1
    finally:
        overrides.pop(get_dividend_provider, None)
    [event] = api.get("/income").json()["events"]
    assert event["source"] == "auto"
    assert event["gross_amount"] is not None

    after = api.get("/tax/foreign?year=2025", headers=WEB).json()

    assert after["income"] == []
    assert after["totals"] == before["totals"]
    assert len(after["skipped"]) == len(before["skipped"]) + 1


def test_the_cost_in_both_currencies_gives_the_average_dollar(api: TestClient) -> None:
    sign_up(api)
    load(api)

    response = api.get("/portfolio/dollar-cost", headers=WEB)

    # Sobrou 1 de 2 VOO comprados a US$ 500 com o dólar a 5,00; ITSA4 é em reais.
    assert response.status_code == 200, response.text
    assert response.json() == {
        "items": [
            {"ticker": "VOO", "cost_usd": "500.00", "cost_brl": "2500.00", "cost_pending": False}
        ],
        "unavailable": None,
    }


def test_the_dollar_cost_says_why_it_is_missing(api: TestClient) -> None:
    assert api.get("/portfolio/dollar-cost", headers=WEB).status_code == 401
    sign_up(api)
    load(api)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_ptax_provider] = lambda: None
    assert "desligada" in api.get("/portfolio/dollar-cost", headers=WEB).json()["unavailable"]
    overrides[get_ptax_provider] = lambda: FakeRates({})
    assert "PTAX" in api.get("/portfolio/dollar-cost", headers=WEB).json()["unavailable"]
    assert api.get("/portfolio/dollar-cost").status_code == 403
