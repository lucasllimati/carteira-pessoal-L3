"""Open Finance (ADR 0046): chaves, ligação, começo na data escolhida e isolamento.
A Pluggy é de mentira: nada sai do teste. Dados sintéticos."""

import base64
import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.connectors.pluggy.client import BankKeys, BankProblem, BankSourceError
from carteira.adapters.persistence.repositories import UserRepository
from carteira.api.deps import today as today_dep
from carteira.api.routes.finance_bank import get_bank_source
from carteira.application.phone_notices import due_notices
from carteira.core.crypto import Keys

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
ITEM = "00000000-0000-4000-8000-000000000001"
BANK = "00000000-0000-4000-8000-000000000002"
CARD = "00000000-0000-4000-8000-000000000003"
ACCESS = {
    "client_id": "00000000-0000-4000-8000-00000000000a",
    "client_secret": "segredo-de-teste",
    "consent": True,
}
TODAY = date(2026, 12, 27)


def real(value: Any) -> Any:
    """Como chega do cliente: número com vírgula vira `Decimal`."""
    return json.loads(json.dumps(value), parse_float=Decimal)


def tx(number: int, on: str, amount: float, what: str = "Mercado", **more: Any) -> dict[str, Any]:
    row = {"id": str(UUID(int=number)), "date": on, "amount": amount, "description": what}
    return row | {"currencyCode": "BRL", "status": "POSTED"} | more


class FakeBank:
    """A Pluggy de mentira: guarda o que foi pedido e responde o que o teste pôs."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, date]] = []
        self.problem: BankProblem | None = None
        self.status = "UPDATED"
        self.balance = 1000.0
        self.consent_ends: str | None = None
        self.invested: list[dict[str, Any]] | None = []
        self.rows: dict[str, list[dict[str, Any]]] = {
            BANK: [
                tx(1, "2026-11-20", -999, "Antigo"),
                tx(2, "2026-12-02", -200, "Padaria"),
                tx(3, "2026-12-05", 700, "Salário"),
            ],
            CARD: [tx(4, "2026-12-03", 80, "Livraria", status="PENDING")],
        }

    def open(self, keys: BankKeys) -> "FakeBank":
        assert keys.client_secret == ACCESS["client_secret"]
        if self.problem:
            raise BankSourceError(self.problem)
        return self

    def item(self, item_id: UUID) -> dict[str, Any]:
        if str(item_id) != ITEM:
            raise BankSourceError(BankProblem.NOT_FOUND)
        return {
            "status": self.status,
            "connector": {"name": "Nubank"},
            "consentExpiresAt": self.consent_ends,
        }

    def accounts(self, _: UUID) -> list[dict[str, Any]]:
        return [
            {
                "id": BANK,
                "type": "BANK",
                "balance": Decimal(str(self.balance)),
                "currencyCode": "BRL",
            },
            {"id": CARD, "type": "CREDIT", "balance": 80, "currencyCode": "BRL"},
        ]

    def transactions(self, account_id: UUID, since: date) -> list[dict[str, Any]]:
        self.asked.append((str(account_id), since))
        return real(self.rows[str(account_id)])  # type: ignore[no-any-return]

    def investments(self, _: UUID) -> list[dict[str, Any]]:
        if self.invested is None:
            raise BankSourceError(BankProblem.KEYS)
        return real(self.invested)  # type: ignore[no-any-return]


@pytest.fixture
def bank(api: TestClient) -> FakeBank:
    fake = FakeBank()
    app: FastAPI = api.app  # type: ignore[assignment]
    app.dependency_overrides[get_bank_source] = lambda: fake
    app.dependency_overrides[today_dep] = lambda: TODAY
    return fake


def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    ok(api.post("/auth/register", json=body, headers=WEB), 201)


def connect(api: TestClient) -> None:
    ok(api.put("/finance/bank/access", json=ACCESS, headers=WEB), 204)


def link(api: TestClient, *accounts: tuple[str, str | None], since: str = "2026-12-01") -> Any:
    chosen = [{"external_id": ext, "account_id": own} for ext, own in accounts]
    body = {"item_id": ITEM, "since": since, "accounts": chosen}
    return api.post("/finance/bank/links", json=body, headers=WEB)


def sync(api: TestClient, *, only_due: bool = False) -> Any:
    return ok(api.post("/finance/bank/sync", json={"only_due": only_due}, headers=WEB))


def rows(api: TestClient, month: str = "2026-12") -> dict[str, dict[str, Any]]:
    found = ok(api.get("/finance/transactions", params={"month": month}, headers=WEB))
    return {t["description"]: t for t in found}


def accounts(api: TestClient) -> dict[str, dict[str, Any]]:
    return {a["name"]: a for a in ok(api.get("/finance/accounts", headers=WEB))}


def test_it_is_off_until_the_person_accepts(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    assert ok(api.get("/finance/bank", headers=WEB)) == {"connected": False, "links": []}
    assert link(api, (BANK, None)).status_code == 409
    refused = api.put("/finance/bank/access", json=ACCESS | {"consent": False}, headers=WEB)
    assert refused.status_code == 422
    assert ACCESS["client_secret"] not in refused.text

    bank.problem = BankProblem.KEYS
    assert api.put("/finance/bank/access", json=ACCESS, headers=WEB).status_code == 409
    assert ok(api.get("/finance/bank", headers=WEB))["connected"] is False


def test_the_keys_are_sealed_and_never_come_back(
    api: TestClient, bank: FakeBank, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)

    with session_factory() as session:
        access = session.execute(text("SELECT * FROM finance_bank_access")).one()
        linked = session.execute(text("SELECT * FROM finance_bank_links")).one()
        audit = session.execute(text("SELECT string_agg(detail, ' ') FROM audit_events")).scalar()
    for secret in (*map(str, ACCESS.values()), ITEM, BANK):
        assert secret.encode() not in bytes(access.client_id) + bytes(access.client_secret)
        assert secret.encode() not in bytes(linked.item_id) + bytes(linked.external_id)
        assert secret not in str(audit)
    shown = api.get("/finance/bank", headers=WEB).text
    exported = ok(api.post("/account/export", json={"password": PASSWORD}, headers=WEB))
    exported = json.dumps(exported)
    for secret in (ACCESS["client_secret"], ACCESS["client_id"], ITEM, BANK):
        assert str(secret) not in shown + exported
    assert '"bank_links"' in exported


def test_nothing_before_the_chosen_day_comes_and_the_balance_matches(
    api: TestClient, bank: FakeBank
) -> None:
    sign_up(api)
    connect(api)
    offered = ok(api.post("/finance/bank/accounts", json={"item_id": ITEM}, headers=WEB))
    assert [(o["kind"], o["balance"]) for o in offered] == [
        ("checking", "1000.00"),
        ("credit_card", None),
    ]

    done = ok(link(api, (BANK, None), (CARD, None)), 201)

    assert [item["inserted"] for item in done] == [2, 1]
    assert bank.asked == [(BANK, date(2026, 12, 1)), (CARD, date(2026, 12, 1))]
    assert rows(api, "2026-11") == {}
    found = rows(api)
    assert {name: t["amount"] for name, t in found.items()} == {
        "Padaria": "-200.00",
        "Salário": "700.00",
        "Livraria": "-80.00",
    }
    own = accounts(api)
    checking, card = own["Nubank conta"], own["Nubank cartão"]
    assert (checking["opening_balance"], checking["opening_date"]) == ("500.00", "2026-12-01")
    assert (checking["balance"], checking["bank_balance"]) == ("1000.00", "1000.00")
    assert (card["balance"], card["institution"]) == ("-80.00", "nubank")


def test_reading_again_brings_only_what_is_new(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)
    assert sync(api, only_due=True) == []  # acabou de ler

    assert [item["inserted"] for item in sync(api)] == [0]
    bank.rows[BANK].append(tx(9, "2026-12-26", -5, "Café"))
    bank.balance = 995.0
    assert [item["inserted"] for item in sync(api)] == [1]

    assert len(rows(api)) == 3
    assert accounts(api)["Nubank conta"]["balance"] == "995.00"
    assert all(since >= date(2026, 12, 1) for _, since in bank.asked)
    assert len(ok(api.get("/finance/imports", headers=WEB))) == 2


def test_a_confirmed_purchase_follows_the_bank(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (CARD, None)), 201)
    bank.rows[CARD] = [tx(4, "2026-12-04", 82.5, "Livraria")]

    sync(api)

    (found,) = rows(api).values()
    assert (found["amount"], found["posted_on"]) == ("-82.50", "2026-12-04")


def test_what_was_typed_or_came_with_another_id_is_not_repeated(
    api: TestClient, bank: FakeBank
) -> None:
    sign_up(api)
    connect(api)
    body = {"name": "Minha conta", "institution": "nubank", "opening_date": "2026-12-01"}
    mine = ok(api.post("/finance/accounts", json=body, headers=WEB), 201)["id"]
    typed = {"account_id": mine, "posted_on": "2026-12-02", "amount": "-200", "description": "Pão"}
    ok(api.post("/finance/transactions", json=typed, headers=WEB), 201)

    (done,) = ok(link(api, (BANK, mine)), 201)
    assert (done["inserted"], done["already"]) == (1, 1)

    # Reconectar na Pluggy troca os ids dos lançamentos.
    bank.rows[BANK] = [tx(52, "2026-12-02", -200, "Padaria"), tx(53, "2026-12-05", 700, "Salário")]
    assert [item["inserted"] for item in sync(api)] == [0]
    assert len(rows(api)) == 2


@pytest.mark.parametrize(
    "change",
    [
        lambda fake: setattr(fake, "status", "LOGIN_ERROR"),
        lambda fake: setattr(fake, "problem", BankProblem.KEYS),
    ],
)
def test_an_expired_authorization_is_shown_and_keeps_the_rest(
    api: TestClient, bank: FakeBank, change: Callable[[FakeBank], None]
) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)
    change(bank)

    assert [item["status"] for item in sync(api)] == ["renew"]
    (shown,) = ok(api.get("/finance/bank", headers=WEB))["links"]
    assert (shown["status"], shown["due"]) == ("renew", False)
    assert len(rows(api)) == 2


def test_a_long_failure_leaves_no_hole(
    api: TestClient, bank: FakeBank, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None), since="2026-01-05"), 201)
    last = datetime.now(UTC) - timedelta(days=100)
    with session_factory.begin() as session:
        session.execute(
            text("UPDATE finance_bank_links SET synced_at = :at, tried_at = now()"), {"at": last}
        )
    bank.asked.clear()

    sync(api)

    assert bank.asked == [(BANK, max(date(2026, 1, 5), last.date() - timedelta(days=60)))]


def test_choices_that_do_not_fit_are_refused_and_nothing_is_kept(
    api: TestClient, bank: FakeBank
) -> None:
    sign_up(api)
    connect(api)
    body = {"name": "Minha conta", "institution": "nubank", "opening_date": "2026-12-01"}
    mine = ok(api.post("/finance/accounts", json=body, headers=WEB), 201)["id"]
    unknown = "00000000-0000-4000-8000-0000000000ff"

    assert link(api, (BANK, None), since="2026-12-28").status_code == 422
    assert link(api, (BANK, None), since="2025-12-01").status_code == 422
    assert link(api, (BANK, None), (BANK, None)).status_code == 422
    assert link(api, (BANK, mine), (CARD, mine)).status_code == 422
    assert link(api, (BANK, None), (CARD, mine)).status_code == 409  # cartão em conta
    assert link(api, (unknown, None)).status_code == 404
    assert link(api, (BANK, unknown)).status_code == 404
    assert list(accounts(api)) == ["Minha conta"]

    ok(link(api, (BANK, mine)), 201)
    assert link(api, (BANK, None)).status_code == 409


def test_undoing_asks_to_unlink_and_leaving_keeps_the_entries(
    api: TestClient, bank: FakeBank
) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)
    (made,) = ok(api.get("/finance/imports", headers=WEB))
    undo = f"/finance/imports/{made['id']}"
    assert api.delete(undo, headers=WEB).status_code == 409

    (shown,) = ok(api.get("/finance/bank", headers=WEB))["links"]
    ok(api.delete(f"/finance/bank/links/{shown['id']}", headers=WEB), 204)
    assert len(rows(api)) == 2
    ok(api.delete(undo, headers=WEB), 204)
    assert rows(api) == {}

    ok(link(api, (BANK, accounts(api)["Nubank conta"]["id"])), 201)
    assert len(rows(api)) == 2
    ok(api.delete("/finance/bank/access", headers=WEB), 204)
    assert ok(api.get("/finance/bank", headers=WEB)) == {"connected": False, "links": []}
    assert len(rows(api)) == 2
    assert api.delete("/finance/bank/access", headers=WEB).status_code == 404


def test_another_person_sees_and_changes_nothing(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)
    (shown,) = ok(api.get("/finance/bank", headers=WEB))["links"]

    sign_up(api, "bia@example.com")
    assert ok(api.get("/finance/bank", headers=WEB)) == {"connected": False, "links": []}
    assert api.delete(f"/finance/bank/links/{shown['id']}", headers=WEB).status_code == 404
    assert sync(api) == []
    connect(api)
    assert link(api, (BANK, shown["account_id"])).status_code == 404

    api.cookies.clear()
    for method, path in (
        ("GET", ""),
        ("PUT", "/access"),
        ("DELETE", "/access"),
        ("POST", "/accounts"),
        ("POST", "/links"),
        ("POST", "/sync"),
        ("DELETE", f"/links/{shown['id']}"),
    ):
        answer = api.request(method, f"/finance/bank{path}", json={}, headers=WEB)
        assert answer.status_code == 401, path


def test_changes_need_the_web_header(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    assert api.post("/finance/bank/sync", json={}).status_code == 403


def preview(api: TestClient, *accounts: tuple[str, str | None], since: str = "2026-12-01") -> Any:
    chosen = [{"external_id": ext, "account_id": own} for ext, own in accounts]
    body = {"item_id": ITEM, "since": since, "accounts": chosen}
    return api.post("/finance/bank/preview", json=body, headers=WEB)


def test_the_preview_shows_what_linking_brings_and_saves_nothing(
    api: TestClient, bank: FakeBank
) -> None:
    sign_up(api)
    connect(api)

    account, card = ok(preview(api, (BANK, None), (CARD, None)))

    assert (account["new_account"], account["inserted"], account["already"]) == (True, 2, 0)
    assert (account["balance"], account["bank_balance"]) == ("1000.00", "1000.00")
    assert [(line["description"], line["amount"]) for line in account["lines"]] == [
        ("Salário", "700.00"),
        ("Padaria", "-200.00"),
    ]
    assert card["bank_balance"] is None
    assert accounts(api) == {}
    assert ok(api.get("/finance/bank", headers=WEB))["links"] == []
    assert ok(api.get("/finance/imports", headers=WEB)) == []
    # Ligar depois traz exatamente o que a prévia disse.
    linked = ok(link(api, (BANK, None), (CARD, None)), 201)
    assert [item["inserted"] for item in linked] == [2, card["inserted"]]


def test_the_preview_counts_what_is_already_there(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)
    own = next(iter(accounts(api).values()))["id"]
    link_id = ok(api.get("/finance/bank", headers=WEB))["links"][0]["id"]
    ok(api.delete(f"/finance/bank/links/{link_id}", headers=WEB), 204)

    (found,) = ok(preview(api, (BANK, own)))

    assert (found["new_account"], found["inserted"], found["already"]) == (False, 0, 2)
    assert found["lines"] == []


def test_a_linked_account_says_so_and_is_not_deleted(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)
    ((name, linked),) = accounts(api).items()
    delete = {"confirmation": "APAGAR"}

    assert linked["source"] == "bank"
    refused = api.request("DELETE", f"/finance/accounts/{linked['id']}", json=delete, headers=WEB)
    assert refused.status_code == 409
    assert "Open Finance" in refused.json()["detail"]

    link_id = ok(api.get("/finance/bank", headers=WEB))["links"][0]["id"]
    ok(api.delete(f"/finance/bank/links/{link_id}", headers=WEB), 204)
    assert accounts(api)[name]["source"] == "bank_off"
    ok(api.request("DELETE", f"/finance/accounts/{linked['id']}", json=delete, headers=WEB), 204)


def test_the_preview_refuses_another_persons_account(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)
    hers = next(iter(accounts(api).values()))["id"]
    sign_up(api, "bia@example.com")
    connect(api)

    assert preview(api, (BANK, hers)).status_code == 404


def notices(factory: sessionmaker[Session], bank: FakeBank) -> list[str]:
    keys = Keys(master=base64.b64encode(b"k" * 32).decode(), hashing="")
    with factory.begin() as session:
        user = UserRepository(session).get_by_email("ana@example.com")
        assert user is not None
        found = due_notices(session, keys, user.id, TODAY, bank)
    return [item.title for item in found]


def test_the_phone_warns_before_and_after_the_consent_ends(
    api: TestClient, bank: FakeBank, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)
    bank.asked.clear()
    assert notices(session_factory, bank) == []

    bank.consent_ends = "2027-01-02T15:00:00.000Z"
    assert notices(session_factory, bank) == ["A autorização de um banco acaba em 02/01"]
    bank.problem = BankProblem.UNAVAILABLE  # sem resposta não é autorização vencida
    assert notices(session_factory, bank) == []
    bank.problem = None

    bank.consent_ends = "2026-12-20T15:00:00.000Z"
    assert notices(session_factory, bank) == ["Um banco parou de atualizar: renove a autorização"]
    assert ok(api.get("/finance/bank", headers=WEB))["links"][0]["status"] == "renew"
    assert bank.asked == []  # só pergunta pela autorização: nenhum lançamento foi pedido


def buy(api: TestClient, ticker: str, quantity: str) -> None:
    body = {
        "trade_date": "2026-01-10",
        "ticker": ticker,
        "side": "buy",
        "quantity": quantity,
        "unit_price": "10.00",
        "fees": "0.00",
    }
    ok(api.post("/trades", json=body, headers=WEB), 201)


def test_investments_show_only_what_differs(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    connect(api)
    nothing = api.post("/finance/bank/investments", headers=WEB)
    assert nothing.status_code == 409
    ok(link(api, (BANK, None)), 201)
    buy(api, "ITSA4", "100")
    buy(api, "HGLG11", "10")
    buy(api, "WEGE3", "5")
    bank.invested = [
        {"code": "ITSA4", "name": "ITAUSA PN", "quantity": 90, "balance": 900},
        {"code": "ITSA4F", "name": "ITAUSA PN", "quantity": 10, "balance": 100},
        {"code": "HGLG11", "name": "CSHG LOG", "quantity": 12, "balance": 1900.5},
        {"code": "PETR4", "name": "PETROBRAS PN", "quantity": 0, "balance": 0},
        {"code": "0001-02", "name": "CDB BANCO X", "balance": 2000, "currencyCode": "BRL"},
        {"code": "VALE3", "quantity": 3, "balance": 9, "status": "TOTAL_WITHDRAWAL"},
    ]

    found = ok(api.post("/finance/bank/investments", headers=WEB))

    assert found == {
        "same": 1,
        "different": [
            {
                "code": "HGLG11",
                "name": "CSHG LOG",
                "bank_quantity": "12",
                "app_quantity": "10",
            }
        ],
        "uncompared": [{"name": "CDB BANCO X", "balance": "2000.00", "currency": "BRL"}],
    }


def test_connection_without_investments_says_so(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    connect(api)
    ok(link(api, (BANK, None)), 201)
    bank.invested = None

    refused = api.post("/finance/bank/investments", headers=WEB)

    assert refused.status_code == 409
    assert "não liberou os investimentos" in refused.json()["detail"]


def test_the_new_account_takes_the_chosen_name_and_can_be_renamed(
    api: TestClient, bank: FakeBank
) -> None:
    sign_up(api)
    connect(api)
    chosen = [{"external_id": BANK, "name": "Conta do dia a dia"}, {"external_id": CARD}]
    body = {"item_id": ITEM, "since": "2026-12-01", "accounts": chosen}
    ok(api.post("/finance/bank/links", json=body, headers=WEB), 201)
    accounts = {a["kind"]: a for a in ok(api.get("/finance/accounts", headers=WEB))}
    assert accounts["checking"]["name"] == "Conta do dia a dia"
    assert accounts["credit_card"]["name"] == "Nubank cartão"

    path = f"/finance/accounts/{accounts['credit_card']['id']}/name"
    ok(api.put(path, json={"name": "  Cartão da casa "}, headers=WEB), 204)
    after = {a["kind"]: a for a in ok(api.get("/finance/accounts", headers=WEB))}
    assert after["credit_card"] == accounts["credit_card"] | {"name": "Cartão da casa"}

    taken = api.put(path, json={"name": "conta do DIA a dia"}, headers=WEB)
    assert (taken.status_code, taken.json()["detail"]) == (
        409,
        "Já existe uma conta com esse nome.",
    )
    sign_up(api, "bia@example.com")
    ok(api.put(path, json={"name": "Minha"}, headers=WEB), 404)
