"""Cliente e leitura da Pluggy (transporte simulado, sem rede; dados sintéticos)."""

import json
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx
import pytest

from carteira.adapters.connectors.pluggy import client as pluggy
from carteira.adapters.connectors.pluggy.client import (
    BankKeys,
    BankProblem,
    BankSourceError,
    PluggySource,
)
from carteira.adapters.connectors.pluggy.reader import (
    institution_of,
    needs_renewal,
    read_accounts,
    read_statement,
)
from carteira.domain.finance.accounts import AccountKind, Institution

ITEM = UUID("00000000-0000-4000-8000-000000000001")
ACCOUNT = UUID("00000000-0000-4000-8000-000000000002")
CARD = UUID("00000000-0000-4000-8000-000000000003")
KEYS = BankKeys("00000000-0000-4000-8000-00000000000a", "segredo-de-teste")
SINCE, TODAY = date(2026, 12, 1), date(2026, 12, 27)


def source(answers: dict[str, Any], status: int = 200) -> tuple[PluggySource, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "acesso"})
        answer = answers[request.url.path]
        body = answer.pop(0) if isinstance(answer, list) else answer
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)

    return PluggySource(httpx.Client(transport=httpx.MockTransport(handler))), seen


def real(value: Any) -> Any:
    """Como chega do cliente: número com vírgula vira `Decimal`."""
    return json.loads(json.dumps(value), parse_float=Decimal)


def tx(number: int, on: str, amount: object, text: str = "Mercado", **more: Any) -> dict[str, Any]:
    base = {"id": str(UUID(int=number)), "date": on, "amount": amount, "description": text}
    return base | {"currencyCode": "BRL", "status": "POSTED"} | more


def bank_row(**more: Any) -> dict[str, Any]:
    row = {"id": str(ACCOUNT), "type": "BANK", "subtype": "CHECKING_ACCOUNT", "name": "Conta"}
    return row | {"balance": 1234.56, "currencyCode": "BRL"} | more


def card_row(**more: Any) -> dict[str, Any]:
    data = {"balanceCloseDate": "2026-12-03", "balanceDueDate": "2026-12-10T03:00:00.000Z"}
    row = {"id": str(CARD), "type": "CREDIT", "subtype": "CREDIT_CARD", "name": "Ultra"}
    return row | {"balance": 300, "currencyCode": "BRL", "creditData": data} | more


def item(name: str = "Nubank", **more: Any) -> dict[str, Any]:
    return {"id": str(ITEM), "status": "UPDATED", "connector": {"id": 1, "name": name}} | more


# --- Cliente --------------------------------------------------------------------------


def test_the_keys_go_in_the_body_and_the_token_in_the_header() -> None:
    page = "/v2/transactions"
    following = f"?accountId={ACCOUNT}&dateFrom=2026-12-01&after=abc%3D"
    found, seen = source(
        {
            page: [
                {"results": [tx(1, "2026-12-02", -1.1)], "next": following},
                {"results": [tx(2, "2026-12-03", -2)], "next": None},
            ]
        }
    )

    rows = found.open(KEYS).transactions(ACCOUNT, SINCE)

    assert [row["amount"] for row in rows] == [Decimal("-1.1"), -2]
    auth, first, second = seen
    assert auth.method == "POST"
    assert KEYS.client_secret.encode() in auth.content
    assert all(request.url.host == "api.pluggy.ai" for request in seen)
    assert all(KEYS.client_secret not in str(request.url) for request in seen)
    assert first.headers["x-api-key"] == "acesso"
    assert first.url.params["dateFrom"] == "2026-12-01"
    assert second.url.params["after"] == "abc="
    assert "cookie" not in second.headers
    assert "segredo" not in repr(KEYS)


@pytest.mark.parametrize(
    "following",
    [
        "https://exemplo.com/roubo",
        "?accountId=00000000-0000-4000-8000-000000000009&after=x",
        "/v1/items",
        "?after=x",
        7,
    ],
)
def test_the_next_page_has_to_be_of_the_same_account(following: object) -> None:
    found, seen = source({"/v2/transactions": {"results": [], "next": following}})

    with pytest.raises(BankSourceError):
        found.open(KEYS).transactions(ACCOUNT, SINCE)
    assert len(seen) == 2


def test_a_list_that_never_ends_is_refused_instead_of_cut() -> None:
    found, seen = source(
        {"/v2/transactions": {"results": [], "next": f"?accountId={ACCOUNT}&after=x"}}
    )

    with pytest.raises(BankSourceError):
        found.open(KEYS).transactions(ACCOUNT, SINCE)
    assert len(seen) == 1 + pluggy.MAX_PAGES


@pytest.mark.parametrize(
    ("status", "problem"),
    [
        (401, BankProblem.KEYS),
        (403, BankProblem.KEYS),
        (404, BankProblem.NOT_FOUND),
        (429, BankProblem.UNAVAILABLE),
        (500, BankProblem.UNAVAILABLE),
        (302, BankProblem.UNAVAILABLE),
    ],
)
def test_each_answer_says_what_went_wrong(status: int, problem: BankProblem) -> None:
    found, _ = source({f"/items/{ITEM}": {"message": "corpo que não sai"}}, status)

    with pytest.raises(BankSourceError) as error:
        found.open(KEYS).item(ITEM)
    assert error.value.problem is problem
    assert "corpo" not in str(error.value)


@pytest.mark.parametrize("answer", ["não é json", "[1]", "[" * 100_000])
def test_a_strange_answer_is_unavailable(answer: str) -> None:
    found, _ = source({f"/items/{ITEM}": answer})

    with pytest.raises(BankSourceError) as error:
        found.open(KEYS).item(ITEM)
    assert error.value.problem is BankProblem.UNAVAILABLE


def test_a_huge_answer_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pluggy, "MAX_BYTES", 50)
    found, _ = source({f"/items/{ITEM}": {"id": "x" * 100}})

    with pytest.raises(BankSourceError):
        found.open(KEYS).item(ITEM)


def test_the_whole_reading_has_one_deadline() -> None:
    now = [0.0]
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"apiKey": "acesso"}))
    session = PluggySource(httpx.Client(transport=transport), clock=lambda: now[0]).open(KEYS)
    now[0] = pluggy.DEADLINE_SECONDS

    with pytest.raises(BankSourceError):
        session.item(ITEM)


def test_no_network_is_unavailable() -> None:
    def broken(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede")

    with pytest.raises(BankSourceError) as error:
        PluggySource(httpx.Client(transport=httpx.MockTransport(broken))).open(KEYS)
    assert error.value.problem is BankProblem.UNAVAILABLE


# --- Leitura --------------------------------------------------------------------------


def test_accounts_and_cards_are_read() -> None:
    other = [
        bank_row(id="não é uuid"),
        bank_row(currencyCode="EUR"),
        {"id": str(CARD), "type": "LOAN", "currencyCode": "BRL"},
    ]
    account, card = read_accounts(item(), real([bank_row(), card_row(), *other]))

    assert (account.kind, account.bank, account.institution) == (
        AccountKind.CHECKING,
        "Nubank",
        Institution.NUBANK,
    )
    assert account.balance == Decimal("1234.56")
    assert (card.kind, card.balance) == (AccountKind.CREDIT_CARD, None)
    assert (card.closing_day, card.due_day) == (3, 10)


def test_the_personal_connector_is_not_the_name_of_a_bank() -> None:
    (account,) = read_accounts(item("MeuPluggy"), [bank_row(name="Itaú Personnalité")])
    assert (account.bank, account.institution) == ("Itaú Personnalité", Institution.ITAU)


def test_short_names_only_match_the_whole_word() -> None:
    assert institution_of("Banco Inter") is Institution.INTER
    assert institution_of("XP Investimentos") is Institution.XP
    assert institution_of("Internacional") is Institution.OTHER
    assert institution_of("Expresso") is Institution.OTHER


def test_the_bank_statement_starts_on_the_chosen_day() -> None:
    (account,) = read_accounts(item(), real([bank_row()]))
    rows = [
        tx(1, "2026-11-30T12:00:00.000Z", -10, type="DEBIT"),
        tx(2, "2026-12-01T02:30:00.000Z", -11, type="DEBIT"),  # 30/11 às 23h30 em São Paulo
        tx(3, "2026-12-01T00:00:00.000Z", -12, type="DEBIT"),  # só a data
        tx(4, "2026-12-05T15:00:00.000Z", 50.5, "PIX RECEBIDO", type="CREDIT"),
        tx(5, "2026-12-06", 7, type="DEBIT"),  # sem sinal: o tipo diz que saiu
        tx(6, "2026-12-07", -8, type="DEBIT", status="PENDING"),
        tx(7, "2026-12-28", -9, type="DEBIT"),
        tx(8, "2026-12-08", 0),
        tx(9, "2026-12-08", -1, id="sem id"),
        tx(10, "ontem", -1),
        tx(11, "2026-12-09", -1, currencyCode="USD"),
        tx(12, "2026-12-09", -20, currencyCode="USD", amountInAccountCurrency=-100.1),
        tx(13, "2026-12-10", -1) | {"amount": "1"},
    ]

    statement, unread = read_statement(account, real(rows), since=SINCE, today=TODAY)

    assert [(i.posted.day, i.amount) for i in statement.transactions] == [
        (1, Decimal(-12)),
        (5, Decimal("50.50")),
        (6, Decimal(-7)),
        (9, Decimal("-100.10")),
    ]
    assert unread == 4
    assert (statement.balance, statement.balance_date) == (Decimal("1234.56"), TODAY)


def test_on_the_card_a_purchase_goes_out_and_the_open_bill_counts() -> None:
    (card,) = read_accounts(item(), [card_row()])

    def part(number: int, bought: str) -> dict[str, Any]:
        return {"installmentNumber": number, "totalInstallments": 10, "purchaseDate": bought}

    rows = [
        tx(1, "2026-12-02", 75, "MERCADO", type="CREDIT"),
        tx(2, "2026-12-10", -150, "Pagamento", type="DEBIT"),
        tx(3, "2026-12-20", 30, "LOJA", status="PENDING", creditCardMetadata=part(1, "2026-12-20")),
        tx(4, "2026-12-20", 30, "LOJA", status="PENDING", creditCardMetadata=part(2, "2026-12-20")),
        tx(5, "2026-12-21", 9, "LOJA 03/10", creditCardMetadata=part(3, "2026-10-21")),
    ]

    statement, _ = read_statement(card, real(rows), since=SINCE, today=TODAY)

    assert [(i.amount, i.description) for i in statement.transactions] == [
        (Decimal(-75), "MERCADO"),
        (Decimal(150), "Pagamento"),
        (Decimal(-30), "LOJA PARCELA 1/10"),
        (Decimal(-9), "LOJA 03/10"),
    ]
    assert (statement.kind, statement.balance) == ("card", None)


def test_an_expired_authorization_asks_to_renew() -> None:
    assert needs_renewal(item(status="LOGIN_ERROR"))
    assert needs_renewal(item(executionStatus="USER_AUTHORIZATION_EXPIRED"))
    assert not needs_renewal(item(status="UPDATING"))
