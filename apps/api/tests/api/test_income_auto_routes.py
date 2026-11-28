"""`POST /income/auto-sync`: proventos estimados dos anúncios públicos da B3 (provedor
falso, sem rede), com a quantidade na data com e sem duplicar o real."""

import io
from collections.abc import Iterable, Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from carteira.api.deps import today
from carteira.api.routes.income import get_income_provider
from carteira.domain.income import IncomeKind
from carteira.domain.income_auto import Announcement, AnnouncementFetch

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TRADES = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos",
        "05/01/2026;ITSA4;compra;1000;10,00;0",
        "01/10/2026;HGLG11;compra;30;160,00;0",
    ]
).encode()


def announcement(
    ticker: str, kind: IncomeKind, rate: str, com: date, pay: date, *, approved: date | None = None
) -> Announcement:
    return Announcement(
        ticker, kind, Decimal(rate), com, pay, approved, f"{ticker}|{com}|{pay}|{kind}"
    )


ANNOUNCED = [
    announcement(
        "ITSA4",
        IncomeKind.JCP,
        "0.0242425",
        date(2026, 2, 13),
        date(2026, 3, 2),
        approved=date(2026, 1, 20),
    ),
    announcement("ITSA3", IncomeKind.DIVIDEND, "0.10", date(2026, 2, 13), date(2026, 3, 2)),
    announcement("HGLG11", IncomeKind.FII_INCOME, "1.17", date(2026, 10, 30), date(2026, 11, 16)),
    announcement("ITSA4", IncomeKind.DIVIDEND, "0.05", date(2025, 12, 1), date(2025, 12, 30)),
]


class FakeB3:
    def __init__(self) -> None:
        self.asked: list[tuple[list[str], list[str]]] = []
        self.failing: list[str] = []

    def announcements(self, *, companies: Iterable[str], funds: Iterable[str]) -> AnnouncementFetch:
        self.asked.append((sorted(companies), sorted(funds)))
        return AnnouncementFetch(list(ANNOUNCED), list(self.failing), 2)


@pytest.fixture
def b3(api: TestClient) -> Iterator[FakeB3]:
    fake = FakeB3()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: date(2026, 11, 20)
    overrides[get_income_provider] = lambda: fake
    yield fake
    for dependency in (today, get_income_provider):
        overrides.pop(dependency, None)


def login_with_trades(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    sent = api.post(
        "/imports", files={"file": ("lancamentos.csv", TRADES, "text/csv")}, headers=WEB
    )
    assert sent.status_code == 201, sent.text


def sync(api: TestClient) -> dict[str, object]:
    response = api.post("/income/auto-sync", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def events(api: TestClient) -> list[dict[str, object]]:
    return api.get("/income", headers=WEB).json()["events"]  # type: ignore[no-any-return]


def test_estimates_from_the_position_at_the_record_date(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)

    result = sync(api)

    assert result == {
        "created": 2,
        "already": 0,
        "without_position": 1,
        "ignored": 2,
        "failed": [],
    }
    assert b3.asked == [(["ITSA"], ["HGLG"])]
    found = {(e["ticker"], e["kind"]): e for e in events(api)}
    jcp = found[("ITSA4", "jcp")]
    assert (jcp["amount"], jcp["gross_amount"], jcp["source"]) == ("20.00", "24.24", "auto")
    assert (jcp["ex_date"], jcp["quantity"]) == ("2026-02-13", "1000")
    fii = found[("HGLG11", "rendimento")]
    assert (fii["amount"], fii["gross_amount"]) == ("35.10", "35.10")


def test_a_second_lookup_creates_nothing(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    sync(api)

    again = sync(api)

    assert (again["created"], again["already"]) == (0, 2)
    assert len(events(api)) == 2


def test_an_income_already_entered_by_hand_is_not_duplicated(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    manual = {"pay_date": "2026-03-02", "ticker": "ITSA4", "kind": "jcp", "amount": "19.99"}
    assert api.post("/income", json=manual, headers=WEB).status_code == 201

    result = sync(api)

    assert (result["created"], result["already"]) == (1, 1)
    assert [e["source"] for e in events(api) if e["ticker"] == "ITSA4"] == ["manual"]


def movimentacao(*rows: list[object]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(
        [
            "Entrada/Saída",
            "Data",
            "Movimentação",
            "Produto",
            "Instituição",
            "Quantidade",
            "Preço unitário",
            "Valor da Operação",
        ]
    )
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_the_b3_file_replaces_the_estimate(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    sync(api)
    statement = movimentacao(
        [
            "Credito",
            "02/03/2026",
            "Juros Sobre Capital Próprio",
            "ITSA4 - ITAUSA",
            "CORRETORA",
            1000,
            0.02,
            20.01,
        ]
    )

    sent = api.post(
        "/imports", files={"file": ("mov.xlsx", statement, "application/octet-stream")}, headers=WEB
    )

    assert sent.status_code == 201, sent.text
    itsa = [e for e in events(api) if e["ticker"] == "ITSA4"]
    assert [(e["source"], e["amount"]) for e in itsa] == [("import", "20.01")]


def test_a_failure_at_b3_is_reported_and_nothing_breaks(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.failing = ["HGLG"]

    result = sync(api)

    assert result["failed"] == ["HGLG"]


def test_automatic_income_belongs_to_its_owner(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api, "ana@example.com")
    sync(api)
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    result = sync(api)

    assert result["created"] == 0
    assert b3.asked[-1] == ([], [])
    assert events(api) == []


def test_the_lookup_needs_the_web_header_and_login(api: TestClient, b3: FakeB3) -> None:
    api.cookies.clear()
    assert api.post("/income/auto-sync", headers=WEB).status_code == 401
    login_with_trades(api)

    assert api.post("/income/auto-sync").status_code == 403
    assert b3.asked == []


def test_one_lookup_per_person_at_a_time(api: TestClient, b3: FakeB3) -> None:
    from carteira.api.report_gate import ReportBusyError, get_income_sync_gate  # noqa: PLC0415

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    login_with_trades(api)
    api.app.dependency_overrides[get_income_sync_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.post("/income/auto-sync", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_income_sync_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429
    assert b3.asked == []
