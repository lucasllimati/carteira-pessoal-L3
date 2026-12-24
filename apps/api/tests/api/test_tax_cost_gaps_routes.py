"""As três abas do imposto avisam a venda que está sem todo o custo (caso custos-002)."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import get_ptax_buy_provider, get_ptax_provider, today

pytestmark = [pytest.mark.integration, pytest.mark.fiscal]

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
FII: dict[str, object] = {
    "trade_date": "2025-02-10",
    "ticker": "HGLG11",
    "side": "buy",
    "quantity": "10",
    "unit_price": "90.00",
    "currency": "BRL",
}
FII_SALE = {
    **FII,
    "trade_date": "2026-03-10",
    "side": "sell",
    "quantity": "15",
    "unit_price": "100.00",
    "accept_shortfall": True,
}
FII_GAP = {"ticker": "HGLG11", "trade_date": "2026-03-10", "kind": "shortfall"}


class FixedRate:
    """PTAX de R$ 5,00 em todos os dias dos casos."""

    def usd_sell(self, start: date, end: date) -> dict[date, Decimal]:
        days = (date(2025, 2, 10), date(2025, 6, 10), date(2026, 3, 10))
        return dict.fromkeys(days, Decimal("5.00"))

    usd_buy = usd_sell


@pytest.fixture(autouse=True)
def rates(api: TestClient) -> Iterator[None]:
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_ptax_provider] = FixedRate
    overrides[get_ptax_buy_provider] = FixedRate
    overrides[today] = lambda: date(2026, 3, 20)
    yield
    for key in (get_ptax_provider, get_ptax_buy_provider, today):
        overrides.pop(key, None)


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def post(api: TestClient, body: dict[str, object], **changes: object) -> None:
    response = api.post("/trades", json={**body, **changes}, headers=WEB)
    assert response.status_code == 201, response.text


def read(api: TestClient, path: str) -> dict[str, object]:
    response = api.get(path, headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_the_monthly_tax_lists_the_sale_and_marks_the_month(api: TestClient) -> None:
    sign_up(api)
    post(api, FII)
    post(api, FII_SALE)

    body = read(api, "/tax/monthly")
    [month] = body["months"]  # type: ignore[misc]
    assert (month["darf"], month["cost_pending"], month["uncertain"]) == ("120.00", True, True)
    assert month["doubtful_losses"] == ["fii"]
    assert body["cost_gaps"] == [FII_GAP]

    post(api, FII, trade_date="2025-06-10", quantity="5")

    body = read(api, "/tax/monthly")
    [month] = body["months"]  # type: ignore[misc]
    assert (month["darf"], month["cost_pending"], month["uncertain"]) == ("30.00", False, False)
    assert body["cost_gaps"] == []


def test_the_return_marks_the_asset_whose_missing_buy_may_be_from_the_year(
    api: TestClient,
) -> None:
    """A venda é de 2026, mas a compra que falta pode ser de 2025: a posição de 31/12/2025
    está menor do que a real."""
    sign_up(api)
    post(api, FII)
    post(api, FII_SALE)

    for year in (2025, 2026):
        body = read(api, f"/tax/irpf?year={year}")
        [line] = body["assets"]  # type: ignore[misc]
        assert (line["ticker"], line["cost_pending"]) == ("HGLG11", True)
        assert body["cost_gaps"] == [FII_GAP]
    assert body["months"][0]["uncertain"] is True  # type: ignore[index]
    assert body["doubtful_losses"] == ["fii"]
    # Lucro isento é só de ações: a venda de FII não o põe em dúvida.
    assert body["income"]["exempt_stock_gains"]["uncertain"] is False  # type: ignore[index]

    post(api, FII, trade_date="2025-06-10", quantity="5")

    body = read(api, "/tax/irpf?year=2025")
    [line] = body["assets"]  # type: ignore[misc]
    assert (line["quantity"], line["cost"], line["cost_pending"]) == ("15", "1350.00", False)
    assert body["cost_gaps"] == []


def test_the_return_marks_what_was_bought_and_sold_within_the_year(api: TestClient) -> None:
    sign_up(api)
    stock = {**FII, "ticker": "ITSA4", "unit_price": "10.00", "trade_date": "2025-02-10"}
    post(api, stock)
    post(api, {**FII_SALE, "ticker": "ITSA4", "unit_price": "20.00", "trade_date": "2025-06-10"})

    body = read(api, "/tax/irpf?year=2025")

    [line] = body["assets"]  # type: ignore[misc]
    assert (line["quantity_before"], line["quantity"], line["cost_pending"]) == ("0", "0", True)
    exempt = body["income"]["exempt_stock_gains"]  # type: ignore[index]
    assert (exempt["amount"], exempt["uncertain"]) == ("200.00", True)
    assert body["doubtful_losses"] == ["comum", "day_trade"]
    assert body["cost_gaps"] == [
        {"ticker": "ITSA4", "trade_date": "2025-06-10", "kind": "shortfall"}
    ]


def test_the_foreign_year_lists_the_sale_and_marks_the_asset(api: TestClient) -> None:
    sign_up(api)
    dollars = {"ticker": "VOO", "currency": "USD", "quantity": "2", "unit_price": "100.00"}
    post(api, FII, **dollars)
    post(api, FII_SALE, **{**dollars, "quantity": "3", "unit_price": "120.00"})
    gap = {**FII_GAP, "ticker": "VOO"}

    body = read(api, "/tax/foreign?year=2026")
    assert body["totals"]["tax_due"] == "120.00"  # type: ignore[index]
    assert body["cost_gaps"] == [gap]

    body = read(api, "/tax/foreign?year=2025")
    [holding] = body["holdings"]  # type: ignore[misc]
    assert (holding["quantity"], holding["cost_pending"]) == ("2", True)
    assert body["cost_gaps"] == [gap]
    [pending] = read(api, "/tax/irpf?year=2025")["pending"]  # type: ignore[misc]
    assert (pending["name"], pending["quantity"], pending["cost_pending"]) == ("VOO", "2", True)
    [outside] = read(api, "/tax/monthly")["outside"]  # type: ignore[misc]
    assert (outside["ticker"], outside["cost_pending"]) == ("VOO", True)

    # Sem PTAX o ano não é apurado, mas a venda para corrigir continua na lista.
    api.app.dependency_overrides[get_ptax_provider] = lambda: None  # type: ignore[attr-defined]
    body = read(api, "/tax/foreign?year=2026")
    assert (body["totals"], body["cost_gaps"]) == (None, [gap])


def test_the_foreign_notes_say_how_a_same_day_sale_was_counted(api: TestClient) -> None:
    """Dúvida 33: a ordem dentro do dia é decisão do app."""
    sign_up(api)
    dollars = {"ticker": "VOO", "currency": "USD", "unit_price": "100.00"}
    post(api, FII, **dollars)
    assert not any("mesmo dia" in str(n) for n in read(api, "/tax/foreign?year=2026")["notes"])  # type: ignore[attr-defined]

    post(api, FII, **dollars, trade_date="2026-03-10")
    post(api, FII, **dollars, trade_date="2026-03-10", side="sell")

    [note] = [n for n in read(api, "/tax/foreign?year=2026")["notes"] if "mesmo dia" in str(n)]  # type: ignore[attr-defined]
    assert "sai primeiro do que você já tinha" in note
    assert "contador" in note


def test_the_sale_simulator_says_when_the_loss_it_uses_may_change(api: TestClient) -> None:
    sign_up(api)
    post(api, FII)
    post(api, FII_SALE, unit_price="85.00")
    post(api, FII, ticker="XPML11")
    sale = {"ticker": "XPML11", "quantity": "10", "unit_price": "100.00"}

    response = api.post("/tax/simulate-sale", json=sale, headers=WEB)

    assert response.status_code == 200
    body = response.json()
    assert (body["cost_pending"], body["tax"]["uncertain"]) == (False, True)


def test_the_list_is_only_of_the_person_who_asked(api: TestClient) -> None:
    sign_up(api)
    post(api, FII)
    post(api, FII_SALE)
    sign_up(api, "bia@example.com")

    for path in ("/tax/monthly", "/tax/irpf?year=2026", "/tax/foreign?year=2026"):
        assert read(api, path)["cost_gaps"] == []
