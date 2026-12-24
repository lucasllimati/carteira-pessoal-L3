"""`GET /corporate-events/search` (ADR 0031): só leitura, por pessoa, com fontes falsas."""

import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import date
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.report_gate import (
    ReportBusyError,
    ReportGate,
    get_income_check_gate,
    get_income_sync_gate,
)
from carteira.api.routes.corporate_events import get_split_provider
from carteira.api.routes.income import get_income_provider
from carteira.domain.income_auto import AnnouncementFetch
from carteira.domain.ledger import CorporateEventKind
from carteira.domain.money import Currency
from carteira.domain.portfolio.event_search import PublicEvent

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TRADES = b"data;ticker;operacao;quantidade;preco;custos\n05/01/2024;ITSA4;compra;73;10,00;0\n"


class FakeSources:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def announcements(self, *, companies: Iterable[str], funds: Iterable[str]) -> AnnouncementFetch:
        self.asked += [*companies, *funds]
        bonus = CorporateEventKind.BONUS
        return AnnouncementFetch(
            events=[PublicEvent("ITSA4", date(2025, 12, 19), Fraction("1.02"), bonus, sure=True)]
        )

    def splits(
        self, assets: Mapping[str, Currency]
    ) -> dict[str, list[tuple[date, Fraction]] | None]:
        self.asked += list(assets)
        return {ticker: [(date(2024, 12, 3), Fraction("1.05"))] for ticker in assets}


@pytest.fixture
def sources(api: TestClient) -> Iterator[FakeSources]:
    fake = FakeSources()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: date(2026, 11, 20)
    overrides[get_income_provider] = lambda: fake
    overrides[get_split_provider] = lambda: fake
    yield fake
    for dependency in (today, get_income_provider, get_split_provider):
        overrides.pop(dependency, None)


def login(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def test_missing_events_are_listed_and_leave_after_being_entered(
    api: TestClient, sources: FakeSources
) -> None:
    login(api, "ana@example.com")
    api.post("/imports", files={"file": ("l.csv", TRADES, "text/csv")}, headers=WEB)

    found = api.get("/corporate-events/search", headers=WEB).json()

    assert [(i["ex_date"], i["held"], i["quantity"], i["exact"]) for i in found["items"]] == [
        ("2024-12-03", "73", "3", "3.65"),
        ("2025-12-19", "76", "1", "1.52"),
    ]
    assert [(i["kind"], i["sure"], i["currency"]) for i in found["items"]] == [
        ("bonus", False, "BRL"),
        ("bonus", True, "BRL"),
    ]
    assert (found["failed"], found["skipped"], found["official"]) == ([], [], True)
    assert sources.asked == ["ITSA4", "ITSA"]  # só os códigos saem
    assert api.get("/corporate-events").json() == []  # nada gravado

    body = {"event_date": "2024-12-03", "ticker": "ITSA4", "kind": "bonus", "quantity": "3"}
    assert api.post("/corporate-events", json=body, headers=WEB).status_code == 201
    left = api.get("/corporate-events/search", headers=WEB).json()["items"]
    assert [i["ex_date"] for i in left] == ["2025-12-19"]


def test_the_search_only_sees_the_person_s_own_assets(
    api: TestClient, sources: FakeSources
) -> None:
    login(api, "ana@example.com")
    api.post("/imports", files={"file": ("l.csv", TRADES, "text/csv")}, headers=WEB)
    login(api, "bia@example.com")

    assert api.get("/corporate-events/search", headers=WEB).json()["items"] == []
    assert sources.asked == []


def test_another_person_s_portfolio_is_not_found(api: TestClient, sources: FakeSources) -> None:
    login(api, "ana@example.com")
    api.post("/imports", files={"file": ("l.csv", TRADES, "text/csv")}, headers=WEB)
    [hers] = api.get("/portfolios", headers=WEB).json()
    login(api, "bia@example.com")

    for portfolio in (hers["id"], str(uuid.uuid4()), "nada"):
        headers = {**WEB, "x-carteira-portfolio": portfolio}
        assert api.get("/corporate-events/search", headers=headers).status_code == 404
    assert sources.asked == []


def test_the_search_needs_login_and_the_web_header(api: TestClient, sources: FakeSources) -> None:
    api.cookies.clear()
    assert api.get("/corporate-events/search", headers=WEB).status_code == 401
    login(api, "ana@example.com")
    assert api.get("/corporate-events/search").status_code == 403
    assert sources.asked == []


class Busy:
    def slot(self, _user: object) -> object:
        raise ReportBusyError(per_user=True)


@pytest.mark.parametrize("source", [get_income_check_gate, get_income_sync_gate])
def test_one_search_at_a_time_in_each_source(
    api: TestClient, sources: FakeSources, source: Callable[[], ReportGate]
) -> None:
    """A busca de proventos usa as mesmas fontes: uma por pessoa, qualquer que seja a rota."""
    login(api, "ana@example.com")
    api.post("/imports", files={"file": ("l.csv", TRADES, "text/csv")}, headers=WEB)
    api.app.dependency_overrides[source] = Busy  # type: ignore[attr-defined]
    try:
        refused = api.get("/corporate-events/search", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(source, None)  # type: ignore[attr-defined]

    assert refused.status_code == 429
    assert sources.asked == []
