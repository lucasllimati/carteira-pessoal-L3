"""Escritas no ledger conferem só os ativos tocados, com as mesmas recusas de antes.

Importar, desfazer importação, lançar, editar e excluir negociações e eventos não releem
o ledger inteiro (`list_ledger`): leem só os ativos que mudaram, numa leitura por
conferência. Os erros continuam os mesmos (venda acima da posição, evento sem posição,
desfazer do qual outra importação depende).
"""

import io
from collections.abc import Collection
from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from openpyxl import Workbook

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.domain.ledger import LedgerEntry

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
HEADER = "data;ticker;operacao;quantidade;preco;custos"
OTHER = "\n".join([HEADER, "05/01/2026;WEGE3;compra;10;40,00;0"]).encode()
ITSA = "\n".join([HEADER, "10/01/2026;ITSA4;compra;100;10,00;0"]).encode()
ITSA_SALE = "\n".join([HEADER, "20/01/2026;ITSA4;venda;60;12,00;0"]).encode()
OVERSELL = "\n".join([HEADER, "21/01/2026;ITSA4;venda;500;12,00;0"]).encode()
BROKER = "CORRETORA EXEMPLO"
LIQ = "Transferência - Liquidação"


@dataclass
class Spy:
    whole: int = 0
    reads: list[set[str]] = field(default_factory=list)

    def reset(self) -> None:
        self.whole = 0
        self.reads = []


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> Spy:
    seen = Spy()
    whole = LedgerRepository.list_ledger
    some = LedgerRepository.list_ledger_of_tickers

    def list_ledger(self: LedgerRepository, user_id: object) -> list[LedgerEntry]:
        seen.whole += 1
        return whole(self, user_id)  # type: ignore[arg-type]

    def list_ledger_of_tickers(
        self: LedgerRepository, user_id: object, tickers: Collection[str]
    ) -> list[LedgerEntry]:
        seen.reads.append(set(tickers))
        return some(self, user_id, tickers)  # type: ignore[arg-type]

    monkeypatch.setattr(LedgerRepository, "list_ledger", list_ledger)
    monkeypatch.setattr(LedgerRepository, "list_ledger_of_tickers", list_ledger_of_tickers)
    return seen


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def upload(api: TestClient, content: bytes, name: str = "carteira.csv") -> Response:
    return api.post(
        "/imports", files={"file": (name, content, "application/octet-stream")}, headers=WEB
    )


def positions(api: TestClient) -> dict[str, str]:
    return {p["ticker"]: p["quantity"] for p in api.get("/portfolio").json()["positions"]}


def test_importing_reads_only_the_tickers_of_the_file(api: TestClient, spy: Spy) -> None:
    login_as(api, "ana@example.com")
    assert upload(api, OTHER).status_code == 201
    spy.reset()

    response = upload(api, ITSA, "b.csv")

    assert response.status_code == 201
    assert spy.whole == 0
    assert spy.reads == [{"ITSA4"}]


def test_an_oversell_in_the_file_is_still_refused_atomically(api: TestClient, spy: Spy) -> None:
    login_as(api, "ana@example.com")
    upload(api, OTHER)
    upload(api, ITSA, "b.csv")
    spy.reset()

    response = upload(api, OVERSELL, "c.csv")

    assert response.status_code == 422
    assert spy.whole == 0
    assert positions(api) == {"WEGE3": "10", "ITSA4": "100"}
    assert len(api.get("/imports").json()) == 2


def test_undoing_an_import_reads_only_its_tickers_and_keeps_the_same_refusal(
    api: TestClient, spy: Spy
) -> None:
    login_as(api, "ana@example.com")
    upload(api, OTHER)
    first = upload(api, ITSA, "b.csv").json()["import_id"]
    second = upload(api, ITSA_SALE, "c.csv").json()["import_id"]
    spy.reset()

    refused = api.delete(f"/imports/{first}", headers=WEB)

    assert refused.status_code == 409  # a venda da outra importação depende da compra
    assert spy.whole == 0
    assert spy.reads == [{"ITSA4"}]
    assert api.delete(f"/imports/{second}", headers=WEB).status_code == 204
    assert api.delete(f"/imports/{first}", headers=WEB).status_code == 204
    assert positions(api) == {"WEGE3": "10"}


def test_manual_trades_read_only_their_tickers(api: TestClient, spy: Spy) -> None:
    login_as(api, "ana@example.com")
    upload(api, OTHER)
    buy = {
        "trade_date": "2026-01-10",
        "ticker": "ITSA4",
        "side": "buy",
        "quantity": "100",
        "unit_price": "10.00",
        "fees": "0",
    }
    spy.reset()

    created = api.post("/trades", json=buy, headers=WEB)
    oversell = {**buy, "trade_date": "2026-01-12", "side": "sell", "quantity": "101"}
    refused = api.post("/trades", json=oversell, headers=WEB)
    trade_id = created.json()["id"]
    moved = api.put(f"/trades/{trade_id}", json={**buy, "ticker": "BBAS3"}, headers=WEB)
    deleted = api.delete(f"/trades/{moved.json()['id']}", headers=WEB)

    assert (created.status_code, refused.status_code) == (201, 422)
    assert (moved.status_code, deleted.status_code) == (200, 204)
    assert spy.whole == 0
    assert spy.reads == [{"ITSA4"}, {"ITSA4"}, {"ITSA4", "BBAS3"}, {"BBAS3"}]


def test_manual_events_read_only_their_ticker(api: TestClient, spy: Spy) -> None:
    login_as(api, "ana@example.com")
    upload(api, OTHER)
    upload(api, ITSA, "b.csv")
    split = {"event_date": "2026-02-02", "ticker": "ITSA4", "kind": "split", "quantity": "100"}
    orphan = {"event_date": "2026-02-02", "ticker": "BBAS3", "kind": "split", "quantity": "1"}
    spy.reset()

    created = api.post("/corporate-events", json=split, headers=WEB)
    refused = api.post("/corporate-events", json=orphan, headers=WEB)
    deleted = api.delete(f"/corporate-events/{created.json()['id']}", headers=WEB)

    assert (created.status_code, refused.status_code, deleted.status_code) == (201, 422, 204)
    assert spy.whole == 0
    assert spy.reads == [{"ITSA4"}, {"BBAS3"}, {"ITSA4"}]
    assert positions(api) == {"WEGE3": "10", "ITSA4": "100"}


def test_editing_an_event_to_another_ticker_reads_the_old_and_the_new_one(
    api: TestClient, spy: Spy
) -> None:
    login_as(api, "ana@example.com")
    upload(api, OTHER)
    upload(api, ITSA, "b.csv")
    split = {"event_date": "2026-02-02", "ticker": "ITSA4", "kind": "split", "quantity": "100"}
    event_id = api.post("/corporate-events", json=split, headers=WEB).json()["id"]
    spy.reset()

    moved = api.put(
        f"/corporate-events/{event_id}",
        json={**split, "ticker": "WEGE3", "quantity": "10"},
        headers=WEB,
    )

    assert moved.status_code == 200
    assert spy.whole == 0
    assert {"ITSA4", "WEGE3"} in spy.reads
    assert positions(api) == {"WEGE3": "20", "ITSA4": "100"}


def test_moving_an_event_a_later_sale_needs_is_refused_and_changes_nothing(
    api: TestClient, spy: Spy
) -> None:
    login_as(api, "ana@example.com")
    upload(api, OTHER)
    upload(api, ITSA, "b.csv")
    split = {"event_date": "2026-02-02", "ticker": "ITSA4", "kind": "split", "quantity": "100"}
    event_id = api.post("/corporate-events", json=split, headers=WEB).json()["id"]
    sale = {
        "trade_date": "2026-02-20",
        "ticker": "ITSA4",
        "side": "sell",
        "quantity": "150",
        "unit_price": "12.00",
        "fees": "0",
    }
    assert api.post("/trades", json=sale, headers=WEB).status_code == 201
    spy.reset()

    refused = api.put(
        f"/corporate-events/{event_id}",
        json={**split, "ticker": "WEGE3", "quantity": "10"},
        headers=WEB,
    )

    assert refused.status_code == 422  # a venda de ITSA4 deixaria de fechar
    assert spy.whole == 0
    assert spy.reads == [{"ITSA4", "WEGE3"}]
    assert positions(api) == {"WEGE3": "10", "ITSA4": "50"}


def movimentacao(*rows: list[object]) -> bytes:
    book = Workbook()
    sheet = book.active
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
            "Ticket",
        ]
    )
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_a_statement_checks_only_the_tickers_it_brings_and_refuses_the_same_lines(
    api: TestClient, spy: Spy
) -> None:
    login_as(api, "ana@example.com")
    upload(api, OTHER)
    statement = movimentacao(
        ["Credito", "12/01/2026", LIQ, "ITSA4 - ITAUSA", BROKER, 100, 10, 1000, "ITSA4"],
        ["Debito", "10/02/2026", LIQ, "PETR4 - PETROBRAS", BROKER, 10, 30, 300, "PETR4"],
    )
    spy.reset()

    result = upload(api, statement, "extrato.xlsx")

    assert result.status_code == 201
    body = result.json()
    assert any("PETR4" in line["message"] for line in body["rejected"])  # venda sem compra
    assert spy.whole == 0
    assert spy.reads == [{"ITSA4", "PETR4"}, {"ITSA4"}]
    assert positions(api) == {"WEGE3": "10", "ITSA4": "100"}
