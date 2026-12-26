"""`POST /income/auto-sync`: proventos estimados dos anúncios públicos da B3 (provedor
falso, sem rede), com a quantidade na data com e sem duplicar o real."""

import io
from collections.abc import Iterable, Iterator
from dataclasses import replace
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
        self.announced = list(ANNOUNCED)

    def announcements(self, *, companies: Iterable[str], funds: Iterable[str]) -> AnnouncementFetch:
        self.asked.append((sorted(companies), sorted(funds)))
        return AnnouncementFetch(list(self.announced), list(self.failing), 2)


@pytest.fixture
def b3(api: TestClient) -> Iterator[FakeB3]:
    fake = FakeB3()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: date(2026, 11, 20)
    overrides[get_income_provider] = lambda: fake
    yield fake
    for dependency in (today, get_income_provider):
        overrides.pop(dependency, None)


def login_with_trades(api: TestClient, email: str = "ana@example.com") -> str:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    sent = api.post(
        "/imports", files={"file": ("lancamentos.csv", TRADES, "text/csv")}, headers=WEB
    )
    assert sent.status_code == 201, sent.text
    return str(sent.json()["import_id"])


def sync(api: TestClient, headers: dict[str, str] | None = None) -> dict[str, object]:
    response = api.post("/income/auto-sync", headers={**WEB, **(headers or {})})
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def events(api: TestClient, headers: dict[str, str] | None = None) -> list[dict[str, object]]:
    response = api.get("/income", headers={**WEB, **(headers or {})})
    return response.json()["events"]  # type: ignore[no-any-return]


def auto(api: TestClient, ticker: str = "ITSA4") -> list[dict[str, object]]:
    return [e for e in events(api) if e["source"] == "auto" and e["ticker"] == ticker]


def test_estimates_from_the_position_at_the_record_date(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)

    result = sync(api)

    assert result == {
        "created": 2,
        "updated": 0,
        "removed": 0,
        "already": 0,
        "without_position": 1,
        "upcoming": 0,
        "ignored": 2,
        "dated": 0,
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


def test_a_rescheduled_payment_replaces_the_old_estimate(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    sync(api)
    b3.announced[0] = announcement(
        "ITSA4",
        IncomeKind.JCP,
        "0.0242425",
        date(2026, 2, 13),
        date(2026, 4, 1),
        approved=date(2026, 1, 20),
    )

    result = sync(api)

    assert (result["created"], result["removed"]) == (1, 1)
    assert [e["pay_date"] for e in auto(api)] == ["2026-04-01"]


def test_a_position_change_updates_the_estimate(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    sync(api)
    sale = {
        "trade_date": "2026-02-02",
        "ticker": "ITSA4",
        "side": "sell",
        "quantity": "500",
        "unit_price": "11.00",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.post("/trades", json=sale, headers=WEB).status_code == 201

    result = sync(api)

    assert (result["created"], result["updated"]) == (0, 1)
    [jcp] = auto(api)
    assert (jcp["quantity"], jcp["gross_amount"], jcp["amount"]) == ("500", "12.12", "10.00")


def test_a_record_date_still_ahead_is_not_estimated(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.announced.append(
        announcement("ITSA4", IncomeKind.DIVIDEND, "0.02", date(2026, 12, 1), date(2026, 12, 20))
    )

    result = sync(api)

    assert (result["created"], result["upcoming"]) == (2, 1)
    assert all(e["pay_date"] != "2026-12-20" for e in events(api))


def test_a_deleted_estimate_does_not_come_back(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    sync(api)
    [jcp] = auto(api)
    assert api.delete(f"/income/{jcp['id']}", headers=WEB).status_code == 204

    result = sync(api)

    assert result["created"] == 0
    assert auto(api) == []


def test_income_entered_by_hand_replaces_the_estimate(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    sync(api)
    manual = {"pay_date": "2026-03-02", "ticker": "ITSA4", "kind": "jcp", "amount": "20.01"}

    assert api.post("/income", json=manual, headers=WEB).status_code == 201

    itsa = [e for e in events(api) if e["ticker"] == "ITSA4"]
    assert [(e["source"], e["amount"]) for e in itsa] == [("manual", "20.01")]
    assert sync(api)["created"] == 0


def test_two_jcps_paid_together_and_one_real_keep_the_other(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.announced.append(
        announcement(
            "ITSA4",
            IncomeKind.JCP,
            "0.05",
            date(2026, 2, 13),
            date(2026, 3, 2),
            approved=date(2026, 1, 20),
        )
    )
    # 1.000 x R$ 0,05 = R$ 50,00 bruto; 17,5% = R$ 8,75; R$ 41,25 líquido.
    manual = {"pay_date": "2026-03-02", "ticker": "ITSA4", "kind": "jcp", "amount": "41.25"}
    assert api.post("/income", json=manual, headers=WEB).status_code == 201

    sync(api)

    assert [e["amount"] for e in auto(api)] == ["20.00"]


def test_undoing_the_import_brings_the_estimate_back(api: TestClient, b3: FakeB3) -> None:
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
    assert auto(api) == []
    assert api.delete(f"/imports/{sent.json()['import_id']}", headers=WEB).status_code == 204

    result = sync(api)

    assert result["created"] == 1
    assert [e["amount"] for e in auto(api)] == ["20.00"]


def test_estimates_stay_in_their_portfolio(api: TestClient, b3: FakeB3) -> None:
    """Isolamento entre carteiras da mesma pessoa: a busca e o arquivo de uma carteira não
    leem nem apagam o estimado da outra."""
    login_with_trades(api)
    sync(api)
    created = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB)
    assert created.status_code == 201, created.text
    other = {"X-Carteira-Portfolio": created.json()["id"]}
    sent = api.post(
        "/imports",
        files={"file": ("lancamentos.csv", TRADES, "text/csv")},
        headers={**WEB, **other},
    )
    assert sent.status_code == 201, sent.text
    statement = movimentacao(
        ["Credito", "02/03/2026", "Juros Sobre Capital Próprio", "ITSA4 - ITAUSA", "X", 1000, 0, 20]
    )
    api.post(
        "/imports",
        files={"file": ("mov.xlsx", statement, "application/octet-stream")},
        headers={**WEB, **other},
    )

    in_other = sync(api, other)

    assert in_other["created"] == 1  # o HGLG11; o JCP já tem o real nesta carteira
    assert [e["source"] for e in events(api) if e["ticker"] == "ITSA4"] == ["auto"]
    assert len(events(api, other)) == 2


def test_an_unknown_portfolio_is_not_found(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)

    response = api.post(
        "/income/auto-sync",
        headers={**WEB, "X-Carteira-Portfolio": "00000000-0000-0000-0000-000000000000"},
    )

    assert response.status_code == 404
    assert b3.asked == []


def test_the_export_carries_the_origin_and_the_gross(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    sync(api)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    found = {(e["ticker"], e["origin"], e["gross_amount"]) for e in body["income_events"]}
    assert found == {("ITSA4", "auto", "24.24"), ("HGLG11", "auto", "35.10")}
    assert all("dedupe_key" not in e for e in body["income_events"])


@pytest.mark.fiscal
def test_estimates_stay_out_of_the_irpf_lines(api: TestClient, b3: FakeB3) -> None:
    """Caso irpf-005 (decisão do dono em 28/11/2026): o estimado do anúncio da B3 não vai
    para as linhas do IRPF (nem para o botão de copiar); fica em "fora destas linhas" com
    o motivo, porque a declaração usa o valor do informe de rendimentos."""
    login_with_trades(api)
    sync(api)
    manual = {"pay_date": "2026-05-04", "ticker": "ITSA4", "kind": "jcp", "amount": "7.00"}
    assert api.post("/income", json=manual, headers=WEB).status_code == 201

    body = api.get("/tax/irpf", params={"year": 2026}, headers=WEB).json()

    assert body["income"]["jcp"]["items"] == [{"ticker": "ITSA4", "amount": "7.00"}]
    assert body["income"]["fii_income"]["items"] == []
    out = {(o["ticker"], o["amount"]): o["reason"] for o in body["other_income"]}
    assert set(out) == {("ITSA4", "20.00"), ("HGLG11", "35.10")}
    assert all(reason.startswith("Estimado (anúncio da B3") for reason in out.values())
    # Ficha por ativo (irpf-006): o estimado não entra nem no ano nem no histórico.
    itsa = next(a for a in body["assets"] if a["ticker"] == "ITSA4")
    assert [(i["code"], i["amount"]) for i in itsa["income"]] == [("10", "7.00")]
    assert itsa["history"][-1]["income"] == "7.00"


def test_the_export_carries_the_dismissed_estimates(api: TestClient, b3: FakeB3) -> None:
    """LGPD: os estimados excluídos (só a carteira e a chave do anúncio) saem na exportação."""
    login_with_trades(api)
    sync(api)
    [jcp] = auto(api)
    assert api.delete(f"/income/{jcp['id']}", headers=WEB).status_code == 204

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 63
    # A chave do anúncio e a da data com (para o Yahoo também não o trazer, ADR 0025).
    first, second = body["income_auto_dismissals"]
    for dismissed in (first, second):
        assert set(dismissed) == {"portfolio_id", "key", "created_at"}
        assert len(dismissed["key"]) == 64
    assert first["key"] != second["key"]


def test_a_deleted_estimate_stays_deleted_after_a_ticker_change(
    api: TestClient, b3: FakeB3
) -> None:
    """Troca de código (ADR 0013): a B3 passa a anunciar pelo código novo, e a chave do
    estimado leva o código; o excluído com o código antigo continua excluído."""
    login_with_trades(api)
    sync(api)
    [jcp] = auto(api)
    assert api.delete(f"/income/{jcp['id']}", headers=WEB).status_code == 204
    alias = api.put("/assets/aliases", json={"old": "ITSA4", "new": "ITSX4"}, headers=WEB)
    assert alias.status_code == 200, alias.text
    b3.announced = [replace(a, ticker="ITSX4") for a in ANNOUNCED if a.ticker == "ITSA4"]

    result = sync(api)

    assert result["created"] == 0
    assert auto(api, "ITSX4") == []


def test_an_estimate_cannot_be_edited(api: TestClient, b3: FakeB3) -> None:
    """O estimado sai da B3: exclui-se ou lança-se o valor recebido."""
    login_with_trades(api)
    sync(api)
    [jcp] = auto(api)
    body = {"pay_date": "2026-03-02", "ticker": "ITSA4", "kind": "jcp", "amount": "30.00"}

    response = api.put(f"/income/{jcp['id']}", json=body, headers=WEB)

    assert response.status_code == 409
    assert auto(api)[0]["amount"] == jcp["amount"]


FUTURE = announcement("ITSA4", IncomeKind.DIVIDEND, "0.05", date(2026, 11, 30), date(2026, 12, 21))


def announced(api: TestClient, headers: dict[str, str] | None = None) -> list[dict[str, object]]:
    response = api.get("/income", headers={**WEB, **(headers or {})})
    return response.json()["announced"]  # type: ignore[no-any-return]


def test_an_announcement_before_the_record_date_is_kept_for_the_agenda(
    api: TestClient, b3: FakeB3
) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]

    result = sync(api)
    sync(api)

    assert result["upcoming"] == 1
    assert events(api) == []
    assert announced(api) == [
        {
            "ticker": "ITSA4",
            "kind": "dividendo",
            "com_date": "2026-11-30",
            "pay_date": "2026-12-21",
            "rate": "0.05",
            "quantity": "1000",
            "amount": "50.00",
        }
    ]


def test_an_announcement_b3_no_longer_shows_leaves_the_agenda(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    b3.announced = []

    sync(api)

    assert announced(api) == []


def test_a_code_b3_did_not_answer_keeps_its_announcements(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    b3.announced, b3.failing = [], ["ITSA"]

    sync(api)

    assert [item["ticker"] for item in announced(api)] == ["ITSA4"]


def test_after_the_record_date_the_value_waits_for_a_new_search(
    api: TestClient, b3: FakeB3
) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]

    overrides[today] = lambda: date(2026, 12, 2)
    [waiting] = announced(api)
    sync(api)

    assert (waiting["quantity"], waiting["amount"]) == (None, None)
    assert announced(api) == []
    assert [e["amount"] for e in auto(api)] == ["50.00"]


def test_announcements_are_private_and_leave_in_the_export(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    login_with_trades(api, "bia@example.com")

    assert announced(api) == []
    assert body["version"] == 63
    [exported] = body["income_announcements"]
    assert (exported["ticker"], exported["rate"], exported["com_date"]) == (
        "ITSA4",
        "0.05",
        "2026-11-30",
    )


def test_a_search_in_another_portfolio_leaves_my_announcements(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    created = api.post("/portfolios", json={"name": "Outra"}, headers=WEB)
    assert created.status_code == 201, created.text
    other = {"x-carteira-portfolio": str(created.json()["id"])}
    b3.announced = []

    sync(api, other)

    assert announced(api, other) == []
    assert [item["ticker"] for item in announced(api)] == ["ITSA4"]


def test_the_cap_counts_the_announcements_that_stayed(
    api: TestClient, b3: FakeB3, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("carteira.application.income_auto.MAX_ANNOUNCEMENTS", 1)
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    fii = announcement(
        "HGLG11", IncomeKind.FII_INCOME, "1.10", date(2026, 11, 30), date(2026, 12, 14)
    )
    b3.announced, b3.failing = [fii], ["ITSA"]

    sync(api)

    assert [item["ticker"] for item in announced(api)] == ["ITSA4"]


def december(api: TestClient, headers: dict[str, str] | None = None) -> dict[str, object]:
    response = api.get("/income", headers={**WEB, **(headers or {})})
    outlook = response.json()["outlook"]
    return next(m for m in outlook if m["month"] == "2026-12")  # type: ignore[no-any-return]


def test_the_outlook_shows_the_announcement_apart(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)

    month = december(api)

    assert (month["recorded"], month["estimated"], month["announced"]) == (
        "0.00",
        "0.00",
        "50.00",
    )
    assert month["expected"] == "50.00"


def test_after_the_record_date_the_announcement_becomes_the_estimate_once(
    api: TestClient, b3: FakeB3
) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: date(2026, 12, 2)

    sync(api)
    sync(api)

    # Dezembro já é o mês corrente (a projeção começa em janeiro): o estimado vai para
    # "a receber" e nada fica como anunciado.
    body = api.get("/income", headers=WEB).json()
    assert {m["announced"] for m in body["outlook"]} == {"0.00"}
    assert [s["upcoming"] for s in body["summary"]] == ["50.00"]
    assert [e["amount"] for e in auto(api)] == ["50.00"]
    assert announced(api) == []


def test_a_corrected_announcement_replaces_the_old_one(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    b3.announced = [replace(FUTURE, rate=Decimal("0.07"), source_ref="corrigido")]

    sync(api)

    assert [item["amount"] for item in announced(api)] == ["70.00"]
    assert december(api)["announced"] == "70.00"


def test_a_cancelled_announcement_leaves_the_outlook(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    b3.announced = []

    sync(api)

    # Sem o anúncio não sobra nada esperado: o mês some da projeção ou fica sem anunciado.
    outlook = api.get("/income", headers=WEB).json()["outlook"]
    assert all(month["announced"] == "0.00" for month in outlook)


def test_the_announced_outlook_stays_with_its_owner_and_portfolio(
    api: TestClient, b3: FakeB3
) -> None:
    login_with_trades(api)
    b3.announced = [FUTURE]
    sync(api)
    created = api.post("/portfolios", json={"name": "Outra"}, headers=WEB)
    assert created.status_code == 201, created.text
    other = {"x-carteira-portfolio": str(created.json()["id"])}

    assert api.get("/income", headers={**WEB, **other}).json()["outlook"] == []
    login_with_trades(api, "bia@example.com")
    assert api.get("/income", headers=WEB).json()["outlook"] == []


@pytest.mark.fiscal
def test_jcp_goes_to_the_year_of_the_b3_approval(api: TestClient, b3: FakeB3) -> None:
    """Caso jcp-002 (dúvida 18): aprovado em 20/12/2025 e pago em 15/01/2026, o JCP lançado
    entra no IRPF de 2025 (ano do crédito). A data fica guardada só para quem buscou."""
    b3.announced.append(
        announcement(
            "ITSA4",
            IncomeKind.JCP,
            "0.015",
            date(2025, 12, 22),
            date(2026, 1, 15),
            approved=date(2025, 12, 20),
        )
    )
    real = {"pay_date": "2026-01-15", "ticker": "ITSA4", "kind": "jcp", "amount": "15.00"}
    login_with_trades(api, "bia@example.com")
    assert api.post("/income", json=real, headers=WEB).status_code == 201
    login_with_trades(api)
    sync(api)
    assert api.post("/income", json=real, headers=WEB).status_code == 201

    year_2025 = api.get("/tax/irpf", params={"year": 2025}, headers=WEB).json()
    year_2026 = api.get("/tax/irpf", params={"year": 2026}, headers=WEB).json()

    assert year_2025["income"]["jcp"]["items"] == [{"ticker": "ITSA4", "amount": "15.00"}]
    assert year_2025["jcp_moved"] == [
        {
            "ticker": "ITSA4",
            "pay_date": "2026-01-15",
            "credit_date": "2025-12-20",
            "amount": "15.00",
        }
    ]
    assert 2025 in year_2025["years"]
    assert any("pergunta 320" in s["citation"] for s in year_2025["sources"])
    assert {"ticker": "ITSA4", "amount": "15.00"} not in year_2026["income"]["jcp"]["items"]
    assert year_2026["jcp_moved"] == year_2025["jcp_moved"]
    # Dúvida 30: em 31/12/2025 era um valor a receber; lembrete sem código.
    (reminder,) = [p for p in year_2025["pending"] if p["receivable"] is not None]
    assert (reminder["name"], reminder["code_hint"], reminder["receivable"]) == (
        "ITSA4",
        None,
        "15.00",
    )
    assert all(p["receivable"] is None for p in year_2026["pending"])
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert {"ticker": "ITSA4", "pay_date": "2026-01-15", "approved_on": "2025-12-20"} in exported[
        "jcp_approvals"
    ]

    api.cookies.clear()
    entered = api.post(
        "/auth/login", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB
    )
    assert entered.status_code == 200, entered.text
    other = api.get("/tax/irpf", params={"year": 2025}, headers=WEB).json()
    assert (other["income"]["jcp"]["items"], other["jcp_moved"]) == ([], [])
    assert all(p["receivable"] is None for p in other["pending"])


@pytest.mark.fiscal
def test_a_corrected_announcement_updates_or_clears_the_jcp_approval(
    api: TestClient, b3: FakeB3
) -> None:
    """jcp-002: a busca seguinte troca a data; anúncio sem aprovação apaga a guardada; dois
    JCPs no mesmo pagamento com aprovações em anos diferentes não guardam nada."""
    pay = date(2026, 1, 15)
    first = announcement(
        "ITSA4", IncomeKind.JCP, "0.015", date(2025, 12, 22), pay, approved=date(2025, 12, 20)
    )
    b3.announced.append(first)
    login_with_trades(api)
    sync(api)

    def saved() -> list[dict[str, object]]:
        found = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
            "jcp_approvals"
        ]
        return [item for item in found if item["pay_date"] == "2026-01-15"]

    assert [item["approved_on"] for item in saved()] == ["2025-12-20"]
    b3.announced[-1] = replace(first, approved_on=date(2026, 1, 2))
    sync(api)
    assert [item["approved_on"] for item in saved()] == ["2026-01-02"]
    b3.announced[-1] = replace(first, approved_on=None)
    sync(api)
    assert saved() == []
    b3.announced[-1] = replace(first, approved_on=date(2025, 12, 20))
    b3.announced.append(
        replace(first, rate=Decimal("0.02"), approved_on=date(2026, 1, 3), source_ref="other")
    )
    sync(api)
    assert saved() == []


def test_the_b3_statement_income_takes_the_record_date_and_the_alert_goes_away(
    api: TestClient, b3: FakeB3
) -> None:
    """O extrato só traz o pagamento. Com uma compra entre a data com e o pagamento, a
    conferência sem data com acusa diferença; a busca na B3 traz a data com e o aviso some."""
    login_with_trades(api)
    more = "data;ticker;operacao;quantidade;preco;custos\n02/03/2026;ITSA4;compra;500;10,00;0"
    sent = api.post(
        "/imports", files={"file": ("mais.csv", more.encode(), "text/csv")}, headers=WEB
    )
    assert sent.status_code == 201, sent.text
    statement = movimentacao(
        ["Credito", "04/05/2026", "Dividendo", "ITSA4 - ITAUSA", "CORRETORA", 1000, 0.05, 50]
    )
    sent = api.post(
        "/imports", files={"file": ("mov.xlsx", statement, "application/octet-stream")}, headers=WEB
    )
    assert sent.status_code == 201, sent.text

    def mismatches() -> list[object]:
        response = api.get("/portfolio/issues", headers=WEB)
        assert response.status_code == 200, response.text
        return [i for i in response.json()["items"] if i["kind"] == "income_quantity_mismatch"]

    assert len(mismatches()) == 1
    b3.announced = [
        announcement("ITSA4", IncomeKind.DIVIDEND, "0.05", date(2026, 2, 13), date(2026, 5, 4))
    ]

    assert sync(api)["dated"] == 1
    (dividend,) = [e for e in events(api) if e["ticker"] == "ITSA4" and e["kind"] == "dividendo"]
    assert (dividend["source"], dividend["ex_date"]) == ("import", "2026-02-13")
    assert mismatches() == []
    assert sync(api)["dated"] == 0  # a data já gravada não muda


def test_a_record_date_entered_by_hand_is_never_replaced(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    statement = movimentacao(
        ["Credito", "04/05/2026", "Dividendo", "ITSA4 - ITAUSA", "CORRETORA", 1000, 0.05, 50]
    )
    api.post(
        "/imports", files={"file": ("mov.xlsx", statement, "application/octet-stream")}, headers=WEB
    )
    (dividend,) = [e for e in events(api) if e["ticker"] == "ITSA4" and e["kind"] == "dividendo"]
    body = {
        "ticker": "ITSA4",
        "kind": "dividendo",
        "pay_date": "2026-05-04",
        "ex_date": "2026-02-20",
        "amount": "50.00",
        "currency": "BRL",
        "quantity": "1000",
    }
    edited = api.put(f"/income/{dividend['id']}", json=body, headers=WEB)
    assert edited.status_code == 200, edited.text
    b3.announced = [
        announcement("ITSA4", IncomeKind.DIVIDEND, "0.05", date(2026, 2, 13), date(2026, 5, 4))
    ]

    assert sync(api)["dated"] == 0
    (after,) = [e for e in events(api) if e["ticker"] == "ITSA4" and e["kind"] == "dividendo"]
    assert after["ex_date"] == "2026-02-20"


def test_another_persons_income_never_gets_my_record_date(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    statement = movimentacao(
        ["Credito", "04/05/2026", "Dividendo", "ITSA4 - ITAUSA", "CORRETORA", 1000, 0.05, 50]
    )
    api.post(
        "/imports", files={"file": ("mov.xlsx", statement, "application/octet-stream")}, headers=WEB
    )
    login_with_trades(api, "bia@example.com")
    b3.announced = [
        announcement("ITSA4", IncomeKind.DIVIDEND, "0.05", date(2026, 2, 13), date(2026, 5, 4))
    ]

    assert sync(api)["dated"] == 0


def test_a_search_in_one_portfolio_never_dates_the_other(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    created = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB)
    assert created.status_code == 201, created.text
    other = {"X-Carteira-Portfolio": created.json()["id"]}
    api.post(
        "/imports",
        files={"file": ("lancamentos.csv", TRADES, "text/csv")},
        headers={**WEB, **other},
    )
    statement = movimentacao(
        ["Credito", "04/05/2026", "Dividendo", "ITSA4 - ITAUSA", "CORRETORA", 1000, 0.05, 50]
    )
    sent = api.post(
        "/imports",
        files={"file": ("mov.xlsx", statement, "application/octet-stream")},
        headers={**WEB, **other},
    )
    assert sent.status_code == 201, sent.text
    b3.announced = [
        announcement("ITSA4", IncomeKind.DIVIDEND, "0.05", date(2026, 2, 13), date(2026, 5, 4))
    ]

    assert sync(api)["dated"] == 0
    (dividend,) = [e for e in events(api, other) if e["kind"] == "dividendo"]
    assert dividend["ex_date"] is None


# --- Reembolso de ação alugada: o tomador repassa o provento a quem emprestou ---

PAID = "02/03/2026"


def paid_row(movement: str, quantity: int, value: float) -> list[object]:
    return ["Credito", PAID, movement, "ITSA4 - ITAUSA", "CORRETORA", quantity, "-", value]


def send(api: TestClient, content: bytes) -> dict[str, object]:
    files = {"file": ("mov.xlsx", content, "application/octet-stream")}
    response = api.post("/imports", files=files, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def itsa_rows(api: TestClient) -> list[tuple[object, ...]]:
    found = [e for e in events(api) if e["ticker"] == "ITSA4"]
    return sorted((e["source"], e["kind"], e["amount"], e["reimbursement"]) for e in found)


def test_it_takes_the_place_and_the_kind_of_the_estimate(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    sync(api)
    assert len(auto(api)) == 1
    statement = movimentacao(paid_row("Reembolso", 1000, 20.01))

    send(api, statement)

    assert itsa_rows(api) == [("import", "jcp", "20.01", True)]
    sync(api)  # a busca seguinte não traz o estimado de volta
    assert itsa_rows(api) == [("import", "jcp", "20.01", True)]


def test_partly_lent_shares_add_up_and_raise_no_quantity_warning(
    api: TestClient, b3: FakeB3
) -> None:
    login_with_trades(api)
    statement = movimentacao(
        paid_row("Juros Sobre Capital Próprio", 400, 8.0), paid_row("Reembolso", 600, 12.0)
    )

    send(api, statement)

    assert itsa_rows(api) == [("import", "jcp", "12.00", True), ("import", "jcp", "8.00", False)]
    sync(api)
    assert len(itsa_rows(api)) == 2
    kinds = {i["kind"] for i in api.get("/portfolio/issues", headers=WEB).json()["items"]}
    assert "income_quantity_mismatch" not in kinds


def test_imported_before_the_search_it_still_covers_the_announcement(
    api: TestClient, b3: FakeB3
) -> None:
    login_with_trades(api)
    send(api, movimentacao(paid_row("Reembolso", 1000, 20.01)))
    assert itsa_rows(api) == [("import", "outro", "20.01", True)]

    sync(api)

    assert itsa_rows(api) == [("import", "outro", "20.01", True)]


def test_equal_halves_are_both_kept_and_the_same_file_adds_nothing(
    api: TestClient, b3: FakeB3
) -> None:
    login_with_trades(api)
    lines = [paid_row("Juros Sobre Capital Próprio", 500, 10.0), paid_row("Reembolso", 500, 10.0)]
    send(api, movimentacao(*lines))
    # Outro arquivo com as mesmas linhas: o tipo descoberto na importação não muda a chave.
    send(api, movimentacao(*lines, paid_row("Dividendo", 1000, 1.0)))

    assert itsa_rows(api) == [
        ("import", "dividendo", "1.00", False),
        ("import", "jcp", "10.00", False),
        ("import", "jcp", "10.00", True),
    ]


def test_by_hand_it_stays_out_of_the_irpf_lines(api: TestClient, b3: FakeB3) -> None:
    login_with_trades(api)
    body = {
        "pay_date": "2026-05-04",
        "ticker": "ITSA4",
        "kind": "jcp",
        "amount": "7.00",
        "reimbursement": True,
    }
    created = api.post("/income", json=body, headers=WEB)
    assert created.status_code == 201
    for wrong in ({"currency": "USD"}, {"amount": None, "per_share": "1", "ex_date": "2026-04-01"}):
        assert api.post("/income", json={**body, **wrong}, headers=WEB).status_code == 422

    report = api.get("/tax/irpf", params={"year": 2026}, headers=WEB).json()

    assert report["income"]["jcp"]["items"] == []
    [other] = report["other_income"]
    assert (other["ticker"], other["amount"]) == ("ITSA4", "7.00")
    assert other["reason"].startswith("Reembolso de ação alugada")
    # Desmarcar na edição devolve o provento às linhas.
    path = f"/income/{created.json()['id']}"
    assert api.put(path, json={**body, "reimbursement": False}, headers=WEB).status_code == 200
    again = api.get("/tax/irpf", params={"year": 2026}, headers=WEB).json()
    assert again["income"]["jcp"]["items"] == [{"ticker": "ITSA4", "amount": "7.00"}]
