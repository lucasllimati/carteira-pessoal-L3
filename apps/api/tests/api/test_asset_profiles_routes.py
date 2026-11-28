"""Cadastro dos ativos (setor, segmento, gestora, região) e a sugestão pela B3 com um
provedor falso (sem rede)."""

from collections.abc import Iterable, Iterator

import pytest
from fastapi.testclient import TestClient

from carteira.api.routes.asset_profiles import get_industry_provider
from carteira.domain.portfolio.profile import Industry, IndustryFetch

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


class FakeB3:
    def __init__(self) -> None:
        self.asked: list[list[str]] = []
        self.failing: list[str] = []

    def industries(self, companies: Iterable[str]) -> IndustryFetch:
        codes = sorted(companies)
        self.asked.append(codes)
        found = {
            "ITSA": Industry("Financeiro", "Holdings Diversificadas", "Holdings Diversificadas"),
            "WEGE": Industry("Bens Industriais", "Máquinas e Equipamentos", "Motores"),
        }
        return IndustryFetch(
            {c: found[c] for c in codes if c in found and c not in self.failing},
            list(self.failing),
        )


@pytest.fixture
def b3(api: TestClient) -> Iterator[FakeB3]:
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


def test_b3_fills_only_what_is_empty(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    api.put("/assets/WEGE3/profile", json={"sector": "Meu setor"}, headers=WEB)

    response = api.post("/assets/profiles/suggest", headers=WEB)

    assert response.status_code == 200, response.text
    assert response.json() == {"filled": 2, "kept": 0, "failed": []}
    assert b3.asked == [["ITSA", "WEGE"]]  # só ações em reais: nada de FII nem BDR
    found = profiles(api)
    assert (found["ITSA4"]["sector"], found["ITSA4"]["segment"]) == (
        "Financeiro",
        "Holdings Diversificadas",
    )
    assert (found["WEGE3"]["sector"], found["WEGE3"]["segment"]) == ("Meu setor", "Motores")
    again = api.post("/assets/profiles/suggest", headers=WEB).json()
    assert (again["filled"], again["kept"]) == (0, 2)


def test_the_suggestion_needs_the_web_header_and_login(api: TestClient, b3: FakeB3) -> None:
    api.cookies.clear()
    assert api.post("/assets/profiles/suggest", headers=WEB).status_code == 401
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
        response = api.post("/assets/profiles/suggest", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_profile_suggest_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429
    assert b3.asked == []


def test_the_export_carries_the_profiles(api: TestClient) -> None:
    login_with_trades(api)
    api.put("/assets/HGLG11/profile", json={"manager": "Pátria"}, headers=WEB)

    body = api.get("/account/export", headers=WEB).json()

    assert body["version"] == 12
    assert body["asset_profiles"] == [
        {
            "ticker": "HGLG11",
            "sector": None,
            "segment": None,
            "manager": "Pátria",
            "region": None,
        }
    ]
