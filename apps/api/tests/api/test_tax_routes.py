"""IR mensal pela API: apuração recalculada do ledger e prejuízo inicial (banco real)."""

import pytest
from fastapi.testclient import TestClient

from carteira.api.report_gate import ReportBusyError, get_report_gate

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/03/2025;ITSA4;compra;3000;10,00;0;BRL",
        "12/02/2026;ITSA4;venda;3000;12,00;0;BRL",
        "14/09/2025;HGLG11;compra;10;150,00;0;BRL",
        "15/04/2026;HGLG11;venda;10;140,00;0;BRL",
        "20/03/2025;VOO;compra;2;500,00;0;USD",
        "21/05/2026;VOO;venda;1;600,00;0;USD",
    ]
).encode()


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def import_sales(api: TestClient) -> None:
    response = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert response.status_code == 201


def test_monthly_tax_needs_login(api: TestClient) -> None:
    assert api.get("/tax/monthly", headers=WEB).status_code == 401


def test_monthly_tax_from_the_ledger(api: TestClient) -> None:
    sign_up(api)
    import_sales(api)

    body = api.get("/tax/monthly", headers=WEB).json()

    february, april = body["months"]
    assert february["month"] == "2026-02"
    assert february["stock_sales"] == "36000.00"
    assert february["stock_exempt"] is False
    common = next(p for p in february["pools"] if p["pool"] == "comum")
    assert common["taxable"] == "6000.00"
    assert february["tax_due"] == "900.00"
    assert february["withholding"] == "1.80"
    assert february["darf"] == "898.20"
    assert february["darf_code"] == "6015"
    assert february["due_date"] == "2026-03-31"
    assert february["estimated"] is False
    assert february["sales"][0]["ticker"] == "ITSA4"
    fii = next(p for p in april["pools"] if p["pool"] == "fii")
    assert fii["loss_after"] == "100.00"
    assert april["darf"] == "0.00"
    assert [o["ticker"] for o in body["outside"]] == ["VOO"]
    assert "Lei 14.754/2023" in body["outside"][0]["reason"]
    assert body["disclaimer"] == "Confira com um contador; regras podem mudar."
    assert body["stock_exemption_limit_now"] == "20000.00"
    assert any("11.033" in s["citation"] for s in body["sources"])


def test_opening_losses_offset_the_first_gains(api: TestClient) -> None:
    sign_up(api)
    import_sales(api)

    saved = api.put("/tax/opening-losses", json={"comum": "1000.00", "fii": "0"}, headers=WEB)
    february = api.get("/tax/monthly", headers=WEB).json()["months"][0]

    assert saved.status_code == 200
    assert saved.json() == {
        "comum": "1000.00",
        "fii": "0.00",
        "day_trade": "0.00",
        "disclaimer": "Confira com um contador; regras podem mudar.",
    }
    assert february["tax_due"] == "750.00"


def test_opening_losses_need_the_web_header(api: TestClient) -> None:
    sign_up(api)

    response = api.put("/tax/opening-losses", json={"comum": "10", "fii": "0"})

    assert response.status_code == 403


@pytest.mark.parametrize(
    "body",
    [
        {"comum": "-1", "fii": "0"},
        {"comum": "1.001", "fii": "0"},
        {"comum": "1", "fii": "0", "outro": "5"},
        {"comum": "1e30", "fii": "0"},
    ],
)
def test_opening_losses_are_validated(api: TestClient, body: dict[str, str]) -> None:
    sign_up(api)

    assert api.put("/tax/opening-losses", json=body, headers=WEB).status_code == 422


def test_each_person_sees_only_their_own_tax(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    import_sales(api)
    api.put("/tax/opening-losses", json={"comum": "1000", "fii": "50"}, headers=WEB)

    sign_up(api, "bia@example.com")
    body = api.get("/tax/monthly", headers=WEB).json()

    assert body["months"] == []
    assert body["outside"] == []
    assert body["opening_losses"] == {"comum": "0.00", "fii": "0.00", "day_trade": "0.00"}


def test_opening_losses_leave_with_the_data_export(api: TestClient) -> None:
    sign_up(api)
    api.put("/tax/opening-losses", json={"comum": "1000", "fii": "0"}, headers=WEB)

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert exported["tax_opening_losses"] == [{"pool": "comum", "amount": "1000.00"}]


@pytest.mark.parametrize("path", ["/tax/monthly", "/tax/irpf"])
def test_tax_reports_need_the_web_header_and_are_not_cached(api: TestClient, path: str) -> None:
    sign_up(api)

    assert api.get(path).status_code == 403
    response = api.get(path, headers=WEB)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"


def test_a_second_report_of_the_same_person_at_once_is_refused(api: TestClient) -> None:
    class BusyGate:
        def slot(self, user_id: object) -> object:
            raise ReportBusyError(per_user=True)

    sign_up(api)
    api.app.dependency_overrides[get_report_gate] = BusyGate  # type: ignore[attr-defined]
    try:
        response = api.get("/tax/monthly", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_report_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429


def test_one_person_saving_losses_does_not_touch_another(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    api.put("/tax/opening-losses", json={"comum": "1000", "fii": "50"}, headers=WEB)
    ana = api.cookies.get("carteira_session")

    sign_up(api, "bia@example.com")
    api.put("/tax/opening-losses", json={"comum": "7", "fii": "0"}, headers=WEB)
    api.cookies.clear()
    api.cookies.set("carteira_session", ana or "")

    assert api.get("/tax/monthly", headers=WEB).json()["opening_losses"] == {
        "comum": "1000.00",
        "fii": "50.00",
        "day_trade": "0.00",
    }


def test_sales_outside_the_monthly_rules_are_listed_with_the_reason(api: TestClient) -> None:
    sign_up(api)
    csv = "\n".join(
        [
            "data;ticker;operacao;quantidade;preco;custos;moeda",
            "10/03/2004;ITSA4;compra;100;5,00;0;BRL",
            "12/05/2004;ITSA4;venda;100;6,00;0;BRL",
            "10/03/2026;IMAB11;compra;10;100,00;0;BRL",
            "12/05/2026;IMAB11;venda;10;110,00;0;BRL",
        ]
    ).encode()
    assert (
        api.post("/imports", files={"file": ("c.csv", csv, "text/csv")}, headers=WEB).status_code
        == 201
    )

    body = api.get("/tax/monthly", headers=WEB).json()

    assert body["months"] == []
    reasons = {o["ticker"]: o["reason"] for o in body["outside"]}
    assert "Antes de 2005" in reasons["ITSA4"]
    assert "ETF de renda fixa" in reasons["IMAB11"]
