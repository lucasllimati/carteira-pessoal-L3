"""`POST /income/yahoo-check`: grava o que a conferência achou (ADR 0025), com provedor falso."""

import uuid
from collections.abc import Collection, Iterator, Mapping
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import UserRepository
from carteira.api.deps import today
from carteira.api.routes.income import (
    get_dividend_provider,
    get_income_provider,
    get_payment_date_provider,
)
from carteira.domain.income import IncomeKind
from carteira.domain.income_auto import Announcement, AnnouncementFetch
from carteira.domain.money import Currency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 12, 15)
ADD = {"months": 240, "add_missing": True}


class FakeHistory:
    def __init__(self) -> None:
        self.asked: list[set[str]] = []
        self.series: dict[str, list[tuple[date, Decimal]] | None] = {
            "HGLG11": [(date(2026, 11, 3), Decimal("1.17")), (date(2026, 12, 1), Decimal("1.17"))],
            "ITSA4": [(date(2026, 12, 1), Decimal("0.10"))],
        }

    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, list[tuple[date, Decimal]] | None]:
        self.asked.append(set(requests))
        return {ticker: self.series.get(ticker) for ticker in requests}


@pytest.fixture
def fake(api: TestClient) -> Iterator[FakeHistory]:
    provider = FakeHistory()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    overrides[get_dividend_provider] = lambda: provider
    yield provider
    overrides.pop(today, None)
    overrides.pop(get_dividend_provider, None)


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def buy(
    api: TestClient, ticker: str, quantity: str, day: str = "2020-01-10", currency: str = "BRL"
) -> str:
    body = {
        "trade_date": day,
        "ticker": ticker,
        "side": "buy",
        "quantity": quantity,
        "unit_price": "10.00",
        "fees": "0",
        "currency": currency,
    }
    response = api.post("/trades", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def record(api: TestClient, **fields: str) -> None:
    body = {"ticker": "HGLG11", "kind": "rendimento", **fields}
    response = api.post("/income", json=body, headers=WEB)
    assert response.status_code == 201, response.text


def fix_ids(api: TestClient) -> list[str]:
    items = api.get("/income/yahoo-check?months=240", headers=WEB).json()["items"]
    return [i["fix_id"] for i in items if i["fix_id"]]


def apply(api: TestClient, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Sem corpo, grava tudo o que a conferência mostra: o que falta e o que corrige."""
    both = {**ADD, "fix": fix_ids(api)}
    response = api.post("/income/yahoo-check", json=body or both, headers=WEB)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def events(api: TestClient) -> list[tuple[str, str, str, str]]:
    found = api.get("/income").json()["events"]
    return sorted((e["ticker"], e["pay_date"], e["source"], e["amount"]) for e in found)


def statuses(api: TestClient) -> list[tuple[str, str, bool]]:
    response = api.get("/income/yahoo-check?months=240", headers=WEB)
    assert response.status_code == 200, response.text
    return [(i["ticker"], i["status"], i["fix_id"] is not None) for i in response.json()["items"]]


def test_fixed_totals_and_missing_income_follow_the_bigger_position(
    api: TestClient, fake: FakeHistory
) -> None:
    """O caso do dono: 30 cotas com o total fixo e a compra depois aumentada."""
    login_as(api, "ana@example.com")
    trade = buy(api, "HGLG11", "30")
    buy(api, "ITSA4", "100")
    record(api, pay_date="2026-12-15", amount="35.10")  # 30 x 1,17
    assert statuses(api) == [
        ("HGLG11", "missing", False),
        ("ITSA4", "missing", False),
    ]
    body = {
        "trade_date": "2020-01-10",
        "ticker": "HGLG11",
        "side": "buy",
        "quantity": "520",
        "unit_price": "10.00",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.put(f"/trades/{trade}", json=body, headers=WEB).status_code in {200, 204}
    assert ("HGLG11", "different", True) in statuses(api)

    result = apply(api)

    assert result == {
        "created": 2,
        "removed": 0,
        "corrected": 1,
        "dated": 0,
        "failed": [],
        "skipped": [],
    }
    assert events(api) == [
        ("HGLG11", "2026-11-03", "auto", "608.40"),
        ("HGLG11", "2026-12-15", "manual", "608.40"),
        ("ITSA4", "2026-12-01", "auto", "10.00"),
    ]
    assert statuses(api) == []
    # Dali para frente, os três seguem a posição sem novo pedido ao Yahoo.
    assert api.put(
        f"/trades/{trade}", json={**body, "quantity": "100"}, headers=WEB
    ).status_code in {200, 204}
    assert [e[3] for e in events(api)] == ["117.00", "117.00", "10.00"]


def test_applying_twice_changes_nothing_and_each_choice_is_separate(
    api: TestClient, fake: FakeHistory
) -> None:
    login_as(api, "ana@example.com")
    buy(api, "HGLG11", "520")
    record(api, pay_date="2026-12-15", amount="33.00")

    only_fix = apply(api, {"months": 240, "fix": fix_ids(api)})
    assert (only_fix["created"], only_fix["corrected"]) == (0, 1)
    only_add = apply(api, ADD)
    assert (only_add["created"], only_add["corrected"]) == (1, 0)
    before = api.get("/income").json()["events"]

    again = apply(api)

    assert (again["created"], again["removed"], again["corrected"]) == (0, 0, 0)
    assert api.get("/income").json()["events"] == before


def test_the_real_income_replaces_the_estimate_of_the_same_payment_only(
    api: TestClient, fake: FakeHistory
) -> None:
    login_as(api, "ana@example.com")
    buy(api, "HGLG11", "520")
    apply(api)

    record(api, pay_date="2026-12-14", amount="600.00")

    assert events(api) == [
        ("HGLG11", "2026-11-03", "auto", "608.40"),
        ("HGLG11", "2026-12-14", "manual", "600.00"),
    ]


def test_a_deleted_estimate_does_not_come_back(api: TestClient, fake: FakeHistory) -> None:
    login_as(api, "ana@example.com")
    buy(api, "ITSA4", "100")
    apply(api)
    [estimate] = api.get("/income").json()["events"]
    assert api.delete(f"/income/{estimate['id']}", headers=WEB).status_code == 204

    assert apply(api)["created"] == 0
    assert events(api) == []


def test_estimate_leaves_when_the_position_does(api: TestClient, fake: FakeHistory) -> None:
    login_as(api, "ana@example.com")
    trade = buy(api, "ITSA4", "100")
    apply(api)

    assert api.delete(f"/trades/{trade}", headers=WEB).status_code == 204

    assert events(api) == []


def test_only_sure_fund_income_can_be_corrected(api: TestClient, fake: FakeHistory) -> None:
    """JCP líquido, ação sem data com e id de outra linha: o valor da pessoa não muda."""
    login_as(api, "ana@example.com")
    buy(api, "HGLG11", "520")
    buy(api, "ITSA4", "100")
    record(api, pay_date="2026-12-10", ticker="ITSA4", kind="jcp", amount="8.50")
    record(api, pay_date="2026-12-15", amount="33.00")
    assert len(fix_ids(api)) == 1
    stock = next(e for e in api.get("/income").json()["events"] if e["ticker"] == "ITSA4")

    result = apply(api, {"months": 240, "fix": [stock["id"], str(uuid.uuid4())]})

    assert result["corrected"] == 0
    assert events(api) == [
        ("HGLG11", "2026-12-15", "manual", "33.00"),
        ("ITSA4", "2026-12-10", "manual", "8.50"),
    ]


def test_another_persons_income_cannot_be_chosen(api: TestClient, fake: FakeHistory) -> None:
    login_as(api, "ana@example.com")
    buy(api, "HGLG11", "520")
    record(api, pay_date="2026-12-15", amount="33.00")
    anas = fix_ids(api)
    ana_cookies = dict(api.cookies)
    login_as(api, "bia@example.com")
    buy(api, "HGLG11", "10")

    assert apply(api, {"months": 240, "fix": anas})["corrected"] == 0

    api.cookies.clear()
    api.cookies.update(ana_cookies)
    assert events(api) == [("HGLG11", "2026-12-15", "manual", "33.00")]


def test_silent_provider_keeps_what_was_estimated(api: TestClient, fake: FakeHistory) -> None:
    login_as(api, "ana@example.com")
    buy(api, "ITSA4", "100")
    apply(api)
    fake.series["ITSA4"] = None

    result = apply(api)

    assert (result["created"], result["removed"], result["failed"]) == (0, 0, ["ITSA4"])
    assert len(events(api)) == 1


class FakeB3:
    """Os anúncios do mesmo HGLG11, pagos no dia exato (o lançado à mão diz outro dia)."""

    def announcements(self, *, companies: object, funds: object) -> AnnouncementFetch:
        def item(com: date, pay: date) -> Announcement:
            kind = IncomeKind.FII_INCOME
            return Announcement("HGLG11", kind, Decimal("1.17"), com, pay, None, f"x|{com}")

        return AnnouncementFetch(
            [
                item(date(2026, 10, 30), date(2026, 11, 16)),
                item(date(2026, 11, 30), date(2026, 12, 14)),
            ]
        )


def test_b3_sync_takes_over_the_estimate_and_never_duplicates(
    api: TestClient, fake: FakeHistory
) -> None:
    login_as(api, "ana@example.com")
    buy(api, "HGLG11", "520")
    buy(api, "ITSA4", "100")
    record(api, pay_date="2026-12-15", amount="33.00")
    apply(api)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_income_provider] = FakeB3
    try:
        assert api.post("/income/auto-sync", headers=WEB).status_code == 200
    finally:
        overrides.pop(get_income_provider, None)

    assert events(api) == [
        ("HGLG11", "2026-11-16", "auto", "608.40"),  # o da B3, com o dia certo
        ("HGLG11", "2026-12-15", "manual", "608.40"),
        ("ITSA4", "2026-12-01", "auto", "10.00"),  # a B3 não falou dele: fica
    ]
    assert apply(api)["created"] == 0


def test_deleted_in_one_source_does_not_come_back_from_the_other(
    api: TestClient, fake: FakeHistory
) -> None:
    login_as(api, "ana@example.com")
    buy(api, "HGLG11", "520")
    apply(api)
    first = api.get("/income").json()["events"]
    november = next(e for e in first if e["pay_date"] == "2026-11-03")
    assert api.delete(f"/income/{november['id']}", headers=WEB).status_code == 204
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_income_provider] = FakeB3
    try:
        assert api.post("/income/auto-sync", headers=WEB).status_code == 200
        assert events(api) == [("HGLG11", "2026-12-14", "auto", "608.40")]  # só dezembro
        [december] = api.get("/income").json()["events"]
        assert api.delete(f"/income/{december['id']}", headers=WEB).status_code == 204
        assert apply(api)["created"] == 0
    finally:
        overrides.pop(get_income_provider, None)
    assert events(api) == []


def test_estimates_stay_out_of_the_tax_return(api: TestClient, fake: FakeHistory) -> None:
    login_as(api, "ana@example.com")
    buy(api, "ITSA4", "100")
    apply(api)

    report = api.get("/tax/irpf?year=2026", headers=WEB)

    assert report.status_code == 200, report.text
    body = report.json()
    others = [o for o in body["other_income"] if o["ticker"] == "ITSA4"]
    assert len(others) == 1
    assert "stimad" in others[0]["reason"]


def test_nobody_else_is_touched(
    api: TestClient, fake: FakeHistory, session_factory: sessionmaker[Session]
) -> None:
    login_as(api, "ana@example.com")
    buy(api, "HGLG11", "520")
    with session_factory.begin() as session:
        ana = UserRepository(session).get_by_email("ana@example.com")
        assert ana is not None
        anas = str(PortfolioRepository(session).add(ana.id, "Carteira 2").id)
    ana_cookies = dict(api.cookies)
    login_as(api, "bia@example.com")

    foreign = api.post(
        "/income/yahoo-check", json=ADD, headers={**WEB, "x-carteira-portfolio": anas}
    )

    assert foreign.status_code == 404
    assert fake.asked == []
    assert apply(api)["created"] == 0
    api.cookies.clear()
    api.cookies.update(ana_cookies)
    assert events(api) == []


def test_needs_session_web_header_and_a_choice(api: TestClient, fake: FakeHistory) -> None:
    api.cookies.clear()
    assert api.post("/income/yahoo-check", json=ADD, headers=WEB).status_code == 401
    login_as(api, "ana@example.com")
    cross = api.post("/income/yahoo-check", json=ADD, headers={"sec-fetch-site": "cross-site"})
    assert cross.status_code == 403
    for body in ({"months": 240}, {"months": 241, "add_missing": True}):
        assert api.post("/income/yahoo-check", json=body, headers=WEB).status_code == 422
    assert fake.asked == []


def proposals(api: TestClient) -> list[dict[str, Any]]:
    response = api.get("/income/yahoo-check?months=240", headers=WEB)
    assert response.status_code == 200, response.text
    found: list[dict[str, Any]] = response.json()["dates"]
    return found


def seen(proposal: dict[str, Any], *, com_date: str | None = None) -> list[dict[str, str]]:
    """O que a tela devolve: o id de cada lançamento e a data com que a pessoa viu."""
    return [{"id": id_, "com_date": com_date or proposal["com_date"]} for id_ in proposal["ids"]]


def dated(api: TestClient, chosen: list[dict[str, str]]) -> int:
    count: int = apply(api, {"months": 240, "dated": chosen})["dated"]
    return count


def ex_dates(api: TestClient) -> list[str | None]:
    return [e["ex_date"] for e in api.get("/income").json()["events"]]


def itsa4(api: TestClient, *amounts: str) -> None:
    """Compra 100 e lança dividendos no mesmo dia de pagamento, sem data com."""
    buy(api, "ITSA4", "100")
    for amount in amounts:
        record(api, ticker="ITSA4", kind="dividendo", pay_date="2026-12-15", amount=amount)


def test_the_data_com_is_proposed_and_only_the_chosen_one_is_written(
    api: TestClient, fake: FakeHistory
) -> None:
    """O extrato da B3 não traz a data com: o Yahoo explica o valor e a pessoa aceita."""
    login_as(api, "ana@example.com")
    itsa4(api, "10.00")

    (proposal,) = proposals(api)

    assert (proposal["ticker"], proposal["ex_date"], proposal["com_date"]) == (
        "ITSA4",
        "2026-12-01",
        "2026-11-30",
    )
    assert (proposal["quantity"], proposal["per_share"], proposal["recorded"]) == (
        "100",
        "0.1",
        "10.00",
    )
    assert ex_dates(api) == [None]  # só ver a proposta não grava nada

    assert dated(api, seen(proposal)) == 1

    (event,) = api.get("/income").json()["events"]
    assert (event["ex_date"], event["amount"], event["pay_date"]) == (
        "2026-11-30",
        "10.00",
        "2026-12-15",
    )
    assert proposals(api) == []
    assert dated(api, seen(proposal)) == 0


def test_a_value_the_ledger_does_not_explain_gets_no_proposal(
    api: TestClient, fake: FakeHistory
) -> None:
    login_as(api, "ana@example.com")
    buy(api, "ITSA4", "100")
    record(api, ticker="ITSA4", kind="jcp", pay_date="2026-12-15", amount="8.50")  # líquido do IR

    assert proposals(api) == []


def test_another_persons_income_cannot_be_dated(api: TestClient, fake: FakeHistory) -> None:
    login_as(api, "ana@example.com")
    itsa4(api, "10.00")
    (anas,) = proposals(api)
    ana_cookies = dict(api.cookies)
    login_as(api, "bia@example.com")
    buy(api, "ITSA4", "100")

    assert dated(api, seen(anas)) == 0

    api.cookies.clear()
    api.cookies.update(ana_cookies)
    assert ex_dates(api) == [None]
    assert len(proposals(api)) == 1


def test_an_income_of_another_portfolio_cannot_be_dated(
    api: TestClient, fake: FakeHistory, session_factory: sessionmaker[Session]
) -> None:
    login_as(api, "ana@example.com")
    itsa4(api, "10.00")
    (proposal,) = proposals(api)
    with session_factory.begin() as session:
        ana = UserRepository(session).get_by_email("ana@example.com")
        assert ana is not None
        other = str(PortfolioRepository(session).add(ana.id, "Carteira 2").id)

    body = {"months": 240, "dated": seen(proposal)}
    response = api.post(
        "/income/yahoo-check", json=body, headers={**WEB, "x-carteira-portfolio": other}
    )

    assert response.status_code == 200, response.text
    assert response.json()["dated"] == 0
    assert ex_dates(api) == [None]


def test_the_client_cannot_choose_the_date(api: TestClient, fake: FakeHistory) -> None:
    """O corpo leva a data que a pessoa viu: se não é a que o servidor calcula, nada grava."""
    login_as(api, "ana@example.com")
    itsa4(api, "10.00")
    (proposal,) = proposals(api)

    assert dated(api, seen(proposal, com_date="2020-01-01")) == 0
    assert ex_dates(api) == [None]
    assert dated(api, seen(proposal)) == 1
    assert ex_dates(api) == ["2026-11-30"]


def test_a_payment_with_two_entries_is_dated_whole_or_not_at_all(
    api: TestClient, fake: FakeHistory
) -> None:
    login_as(api, "ana@example.com")
    itsa4(api, "6.00", "4.00")
    (proposal,) = proposals(api)
    assert len(proposal["ids"]) == 2

    assert dated(api, seen(proposal)[:1]) == 0
    assert ex_dates(api) == [None, None]
    assert dated(api, seen(proposal)) == 2
    assert ex_dates(api) == ["2026-11-30", "2026-11-30"]


def test_dating_cannot_come_with_the_other_options(api: TestClient, fake: FakeHistory) -> None:
    login_as(api, "ana@example.com")
    itsa4(api, "10.00")
    (proposal,) = proposals(api)

    both = {"months": 240, "add_missing": True, "dated": seen(proposal)}

    assert api.post("/income/yahoo-check", json=both, headers=WEB).status_code == 422
    assert ex_dates(api) == [None]


@pytest.mark.fiscal
def test_dollar_estimate_is_net_of_the_us_withholding_and_follows_the_position(
    api: TestClient, fake: FakeHistory
) -> None:
    """Caso exterior-004: 100 ações a US$ 0,50 = 50,00 brutos, 35,00 depois dos 30%."""
    fake.series = {"ZZZZ": [(date(2026, 12, 1), Decimal("0.50"))]}
    login_as(api, "ana@example.com")
    buy(api, "ZZZZ", "100", currency="USD")
    [item] = api.get("/income/yahoo-check?months=240", headers=WEB).json()["items"]
    assert (item["status"], item["expected"], item["gross"]) == ("missing", "35.00", "50.00")

    assert apply(api, ADD)["created"] == 1
    again = apply(api, ADD)
    assert (again["created"], again["removed"]) == (0, 0)  # pedir de novo não muda nada

    def stored() -> tuple[str, str, str]:
        [event] = api.get("/income").json()["events"]
        return event["amount"], event["gross_amount"], event["currency"]

    assert stored() == ("35.00", "50.00", "USD")
    buy(api, "ZZZZ", "100", currency="USD")  # compra esquecida: líquido e bruto sobem juntos
    assert stored() == ("70.00", "100.00", "USD")

    # O valor real substitui a estimativa; digitado líquido ou bruto, a conferência fecha.
    for amount in ("70.00", "100.00"):
        for event in api.get("/income").json()["events"]:
            assert api.delete(f"/income/{event['id']}", headers=WEB).status_code == 204
        record(
            api,
            ticker="ZZZZ",
            kind="dividendo",
            currency="USD",
            pay_date="2026-12-15",
            amount=amount,
        )
        assert statuses(api) == []


class FakePayments:
    def __init__(self, found: dict[str, dict[date, date]]) -> None:
        self.found = found
        self.asked: list[tuple[list[str], date]] = []

    def payment_dates(self, tickers: Collection[str], since: date) -> dict[str, dict[date, date]]:
        self.asked.append((sorted(tickers), since))
        return self.found


def test_the_payment_day_of_a_us_asset_comes_from_the_second_source(
    api: TestClient, fake: FakeHistory
) -> None:
    fake.series = {
        "ZZZZ": [(date(2026, 12, 11), Decimal("0.50"))],
        "OLDX": [(date(2020, 3, 2), Decimal("0.50"))],  # sem provento recente: não é perguntado
        "ITSA4": [(date(2026, 12, 1), Decimal("0.10"))],
    }
    login_as(api, "ana@example.com")
    buy(api, "ZZZZ", "100", currency="USD")
    buy(api, "OLDX", "100", currency="USD")
    buy(api, "ITSA4", "100")

    def days() -> dict[str, str]:
        return {ticker: day for ticker, day, *_ in events(api)}

    assert apply(api, ADD)["created"] == 3  # sem a chave: fica na data-ex
    assert days()["ZZZZ"] == "2026-12-11"

    payments = FakePayments({"ZZZZ": {date(2026, 12, 11): date(2026, 12, 18)}})
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_payment_date_provider] = lambda: payments
    try:
        assert apply(api, ADD)["created"] == 1  # só o que ganhou o dia (e ainda vai cair)
        assert days() == {"ZZZZ": "2026-12-18", "OLDX": "2020-03-02", "ITSA4": "2026-12-01"}
        assert payments.asked == [(["ZZZZ"], date(2024, 12, 15))]

        payments.found = {}  # não respondeu: o dia já sabido fica
        again = apply(api, ADD)
        assert (again["created"], again["removed"]) == (0, 0)
        assert days()["ZZZZ"] == "2026-12-18"
    finally:
        overrides.pop(get_payment_date_provider, None)


def test_apply_only_the_chosen_dates_keeps_the_rest(api: TestClient, fake: FakeHistory) -> None:
    login_as(api, "ana@example.com")
    buy(api, "HGLG11", "10")
    november = {"months": 1, "start": "2026-11-01", "end": "2026-11-30", "add_missing": True}

    assert apply(api, november)["created"] == 1
    assert [day for _, day, *_ in events(api)] == ["2026-11-03"]
    # O de dezembro entra pelo período dele e não sai quando se busca novembro de novo.
    assert apply(api, {"months": 1, "add_missing": True})["created"] == 1
    again = apply(api, november)
    assert (again["created"], again["removed"]) == (0, 0)
    assert [day for _, day, *_ in events(api)] == ["2026-11-03", "2026-12-01"]


def test_the_weekend_between_the_end_and_the_ex_date(api: TestClient, fake: FakeHistory) -> None:
    """Fim no sábado e data-ex na segunda: as duas têm a mesma data com, e nada é apagado."""
    login_as(api, "ana@example.com")
    buy(api, "HGLG11", "10")
    fake.series["HGLG11"] = [(date(2026, 11, 9), Decimal("1.17"))]
    assert apply(api, {"months": 2, "add_missing": True})["created"] == 1

    body = {"months": 1, "start": "2026-11-01", "end": "2026-11-07", "add_missing": True}
    result = apply(api, body)
    assert (result["created"], result["removed"]) == (0, 0)
    assert [day for _, day, *_ in events(api)] == ["2026-11-09"]
