"""DARF pago: pagamento informado pela pessoa e a situação de cada mês (banco real)."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
# Venda de ITSA4 em fev/2026: DARF de R$ 898,20, código 6015, vence em 31/03/2026.
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/03/2025;ITSA4;compra;3000;10,00;0;BRL",
        "12/02/2026;ITSA4;venda;3000;12,00;0;BRL",
    ]
).encode()
PAYMENT = {"paid_on": "2026-03-20", "principal": "898.20"}


@pytest.fixture
def on_day(api: TestClient) -> Iterator[list[date]]:
    """Data de hoje controlada pelo teste (a situação "a pagar" ou "vencido" depende dela)."""
    day = [date(2026, 3, 25)]
    api.app.dependency_overrides[today] = lambda: day[0]  # type: ignore[attr-defined]
    yield day
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def import_sale(api: TestClient) -> None:
    response = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert response.status_code == 201


def february(api: TestClient) -> dict[str, object]:
    months = api.get("/tax/monthly", headers=WEB).json()["months"]
    return next(m for m in months if m["month"] == "2026-02")


def test_an_unpaid_darf_is_due_until_the_due_date_and_overdue_after(
    api: TestClient, on_day: list[date]
) -> None:
    sign_up(api)
    import_sale(api)

    before = february(api)
    on_day[0] = date(2026, 4, 1)
    after = february(api)

    assert (before["status"], before["payment"]) == ("due", None)
    assert after["status"] == "overdue"


def test_marking_as_paid_shows_up_in_the_month_and_the_activity(
    api: TestClient, on_day: list[date]
) -> None:
    sign_up(api)
    import_sale(api)

    saved = api.put(
        "/tax/darf/2026-02", json={**PAYMENT, "fine": "0", "interest": "0"}, headers=WEB
    )
    month = february(api)
    actions = [a["action"] for a in api.get("/account/activity", headers=WEB).json()]

    assert saved.status_code == 200
    assert month["status"] == "paid"
    assert month["payment"] == {
        "paid_on": "2026-03-20",
        "principal": "898.20",
        "fine": "0.00",
        "interest": "0.00",
        "total": "898.20",
    }
    assert "tax.darf_paid" in actions


def test_a_late_payment_keeps_fine_and_interest_as_paid(
    api: TestClient, on_day: list[date]
) -> None:
    """Multa e juros não são calculados (pedem fonte legal): só o que está na guia paga."""
    sign_up(api)
    import_sale(api)
    on_day[0] = date(2026, 5, 10)

    api.put(
        "/tax/darf/2026-02",
        json={"paid_on": "2026-05-08", "principal": "898.20", "fine": "35.93", "interest": "8.12"},
        headers=WEB,
    )
    month = february(api)

    assert month["status"] == "paid"
    assert month["payment"]["total"] == "942.25"  # type: ignore[index]


def test_a_smaller_principal_is_paid_partial(api: TestClient, on_day: list[date]) -> None:
    sign_up(api)
    import_sale(api)

    api.put("/tax/darf/2026-02", json={**PAYMENT, "principal": "500.00"}, headers=WEB)

    assert february(api)["status"] == "paid_partial"


def test_undoing_the_payment(api: TestClient, on_day: list[date]) -> None:
    sign_up(api)
    import_sale(api)
    api.put("/tax/darf/2026-02", json=PAYMENT, headers=WEB)

    undone = api.delete("/tax/darf/2026-02", headers=WEB)
    again = api.delete("/tax/darf/2026-02", headers=WEB)
    actions = [a["action"] for a in api.get("/account/activity", headers=WEB).json()]

    assert (undone.status_code, again.status_code) == (204, 404)
    assert february(api)["status"] == "due"
    assert "tax.darf_unpaid" in actions


@pytest.mark.parametrize(
    ("month", "body"),
    [
        ("2026-02", {**PAYMENT, "paid_on": "2026-03-26"}),  # depois de hoje
        ("2026-02", {**PAYMENT, "paid_on": "2026-01-31"}),  # antes do mês de apuração
        ("2026-02", {**PAYMENT, "principal": "0"}),
        ("2026-02", {**PAYMENT, "principal": "10.001"}),
        ("2026-02", {**PAYMENT, "fine": "-1"}),
        ("2026-02", {**PAYMENT, "extra": "x"}),
        ("2026-13", PAYMENT),
        ("fev-2026", PAYMENT),
    ],
)
def test_invalid_payments_are_refused(
    api: TestClient, on_day: list[date], month: str, body: dict[str, str]
) -> None:
    sign_up(api)

    response = api.put(f"/tax/darf/{month}", json=body, headers=WEB)

    assert response.status_code == 422


def test_payments_belong_to_their_owner(api: TestClient, on_day: list[date]) -> None:
    sign_up(api, "ana@example.com")
    import_sale(api)
    api.put("/tax/darf/2026-02", json=PAYMENT, headers=WEB)
    sign_up(api, "bia@example.com")
    import_sale(api)

    bia_month = february(api)
    bia_undo = api.delete("/tax/darf/2026-02", headers=WEB)

    assert (bia_month["status"], bia_month["payment"]) == ("due", None)
    assert bia_undo.status_code == 404


def test_payments_are_exported(api: TestClient, on_day: list[date]) -> None:
    sign_up(api)
    import_sale(api)
    api.put("/tax/darf/2026-02", json=PAYMENT, headers=WEB)

    body = api.get("/account/export", headers=WEB).json()

    assert body["version"] == 9
    assert body["darf_payments"] == [
        {
            "month": "2026-02",
            "paid_on": "2026-03-20",
            "principal": "898.20",
            "fine": "0.00",
            "interest": "0.00",
            "currency": "BRL",
        }
    ]


def test_darf_routes_need_login_and_the_web_header(api: TestClient) -> None:
    api.cookies.clear()
    assert api.put("/tax/darf/2026-02", json=PAYMENT, headers=WEB).status_code == 401
    sign_up(api)
    assert api.put("/tax/darf/2026-02", json=PAYMENT).status_code == 403
