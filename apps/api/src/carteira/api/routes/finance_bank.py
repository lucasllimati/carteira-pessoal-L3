"""Open Finance pela Pluggy (ADR 0046), sempre da pessoa da sessão.

- `GET /finance/bank`: se está ligado e as contas ligadas. As chaves nunca voltam.
- `PUT /finance/bank/access` e `DELETE /finance/bank/access`: guarda (depois de conferir) ou
  apaga as chaves. Guardar exige o aceite do envio à Pluggy.
- `POST /finance/bank/accounts`: as contas de uma conexão, para escolher onde cada uma entra.
- `POST /finance/bank/preview`: o que ligar traria, sem gravar.
- `POST /finance/bank/links` e `DELETE /finance/bank/links/{id}`: liga (e já traz) ou desliga.
- `POST /finance/bank/investments`: compara os investimentos do banco com os do app, sem gravar.
- `GET /finance/bank/boxes`: o total das caixinhas na última leitura, por banco e taxa.
- `POST /finance/bank/sync`: traz o que é novo; `only_due` pula o que foi lido há pouco.

Uma consulta por pessoa de cada vez e o limite de alterações pesadas. Anti-CSRF no roteador.
"""

import uuid
from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field, SecretStr

from carteira.adapters.connectors.pluggy.client import BankKeys, BankSource, PluggySource
from carteira.adapters.persistence.repositories import HoldingRepository, LedgerRepository
from carteira.api.deps import DbSession, Today, require_web_client
from carteira.api.report_gate import ReportGate, get_finance_bank_gate
from carteira.api.routes.finance import Fin, finance_errors, finance_id, finance_slot
from carteira.application.finance import bank
from carteira.application.finance.bank_investments import compare_investments

router = APIRouter(
    prefix="/finance/bank", tags=["finanças"], dependencies=[Depends(require_web_client)]
)

_NO_CONTENT = status.HTTP_204_NO_CONTENT


@lru_cache(maxsize=1)
def get_bank_source() -> BankSource:
    return PluggySource()


Gate = Annotated[ReportGate, Depends(get_finance_bank_gate)]
Source = Annotated[BankSource, Depends(get_bank_source)]


class AccessIn(BaseModel):
    client_id: uuid.UUID
    client_secret: SecretStr = Field(min_length=8, max_length=200)
    consent: Literal[True]  # aceitou que o extrato passe pela Pluggy


class LinkOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    bank: str
    since: date
    status: str
    synced_at: datetime
    due: bool


class BankOut(BaseModel):
    connected: bool
    links: list[LinkOut]


class ConnectionIn(BaseModel):
    item_id: uuid.UUID


class OfferOut(BaseModel):
    external_id: uuid.UUID
    kind: str
    bank: str
    currency: str
    balance: str | None
    linked_to: uuid.UUID | None


class ChoiceIn(BaseModel):
    external_id: uuid.UUID
    account_id: uuid.UUID | None = None
    name: str | None = Field(default=None, max_length=60)  # o da conta nova


class LinkIn(ConnectionIn):
    since: date
    accounts: list[ChoiceIn] = Field(min_length=1, max_length=bank.MAX_LINKS)


class SyncIn(BaseModel):
    only_due: bool = False


class SyncedOut(BaseModel):
    account_id: uuid.UUID
    bank: str
    status: str
    inserted: int
    already: int
    unread: int


def _synced(items: list[bank.Synced]) -> list[SyncedOut]:
    return [
        SyncedOut(
            account_id=item.account_id,
            bank=item.bank,
            status=item.status,
            inserted=item.inserted,
            already=item.already,
            unread=item.unread,
        )
        for item in items
    ]


@router.get("")
def overview(fin: Fin) -> BankOut:
    links = bank.list_links(fin, datetime.now(UTC))
    return BankOut(
        connected=bank.is_connected(fin),
        links=[
            LinkOut(
                id=item.id,
                account_id=item.account_id,
                bank=item.bank,
                since=item.since,
                status=item.status,
                synced_at=item.synced_at,
                due=item.due,
            )
            for item in links
        ],
    )


@router.put("/access", status_code=_NO_CONTENT)
def save_access(body: AccessIn, fin: Fin, gate: Gate, source: Source) -> Response:
    keys = BankKeys(str(body.client_id), body.client_secret.get_secret_value())
    with finance_slot(gate, fin.user_id), finance_errors():
        bank.save_access(fin, source, keys)
    return Response(status_code=_NO_CONTENT)


@router.delete("/access", status_code=_NO_CONTENT)
def forget_access(fin: Fin) -> Response:
    with finance_errors():
        bank.forget_access(fin)
    return Response(status_code=_NO_CONTENT)


@router.post("/accounts")
def offers(body: ConnectionIn, fin: Fin, gate: Gate, source: Source) -> list[OfferOut]:
    with finance_slot(gate, fin.user_id), finance_errors():
        found = bank.offers(fin, source, body.item_id)
    return [
        OfferOut(
            external_id=item.account.external_id,
            kind=item.account.kind.value,
            bank=item.account.bank,
            currency=item.account.currency,
            balance=None if item.account.balance is None else f"{item.account.balance:.2f}",
            linked_to=item.linked_to,
        )
        for item in found
    ]


@router.post("/links", status_code=status.HTTP_201_CREATED)
def link(body: LinkIn, fin: Fin, gate: Gate, source: Source, today: Today) -> list[SyncedOut]:
    with finance_slot(gate, fin.user_id), finance_errors():
        done = bank.link_accounts(
            fin,
            source,
            body.item_id,
            [bank.Choice(item.external_id, item.account_id, item.name) for item in body.accounts],
            since=body.since,
            now=datetime.now(UTC),
            today=today,
        )
    return _synced(done)


class PreviewLineOut(BaseModel):
    posted_on: date
    description: str
    amount: str


class PreviewOut(BaseModel):
    external_id: uuid.UUID
    name: str
    new_account: bool
    inserted: int
    already: int
    unread: int
    currency: str
    balance: str
    bank_balance: str | None
    lines: list[PreviewLineOut]


@router.post("/preview")
def preview(body: LinkIn, fin: Fin, gate: Gate, source: Source, today: Today) -> list[PreviewOut]:
    """O que `POST /links` com o mesmo corpo traria. Nada fica gravado."""
    with finance_slot(gate, fin.user_id), finance_errors():
        found = bank.preview_links(
            fin,
            source,
            body.item_id,
            [bank.Choice(item.external_id, item.account_id, item.name) for item in body.accounts],
            since=body.since,
            now=datetime.now(UTC),
            today=today,
        )
    return [
        PreviewOut(
            external_id=item.external_id,
            name=item.name,
            new_account=item.new_account,
            inserted=item.inserted,
            already=item.already,
            unread=item.unread,
            currency=item.currency.value,
            balance=f"{item.balance:.2f}",
            bank_balance=None if item.bank_balance is None else f"{item.bank_balance:.2f}",
            lines=[
                PreviewLineOut(
                    posted_on=line.posted_on,
                    description=line.description,
                    amount=f"{line.amount:.2f}",
                )
                for line in item.lines
            ],
        )
        for item in found
    ]


class DifferenceOut(BaseModel):
    code: str
    name: str
    bank_quantity: str
    app_quantity: str


class UncomparedOut(BaseModel):
    name: str
    balance: str | None
    currency: str


class InvestmentsOut(BaseModel):
    same: int
    different: list[DifferenceOut]
    uncompared: list[UncomparedOut]


@router.post("/investments")
def investments(fin: Fin, db: DbSession, gate: Gate, source: Source) -> InvestmentsOut:
    ledger, holdings = LedgerRepository(db, None), HoldingRepository(db, None)
    with finance_slot(gate, fin.user_id), finance_errors():
        found = compare_investments(fin, source, ledger, holdings)
    return InvestmentsOut(
        same=found.same,
        different=[
            DifferenceOut(
                code=item.code,
                name=item.name,
                bank_quantity=f"{item.bank.normalize():f}",
                app_quantity=f"{item.app.normalize():f}",
            )
            for item in found.different
        ],
        uncompared=[
            UncomparedOut(
                name=item.name,
                balance=None if item.balance is None else f"{item.balance:.2f}",
                currency=item.currency,
            )
            for item in found.uncompared
        ],
    )


class BoxesOut(BaseModel):
    """As caixinhas do banco com a mesma taxa; `cdi_pct` nulo = sem taxa conhecida."""

    bank: str
    cdi_pct: str | None
    gross: str
    net: str
    deposits: int
    seen_at: datetime


@router.get("/boxes")
def boxes(fin: Fin) -> list[BoxesOut]:
    return [
        BoxesOut(
            bank=row.bank,
            cdi_pct=None if row.cdi_pct is None else f"{row.cdi_pct.normalize():f}",
            gross=f"{row.gross:.2f}",
            net=f"{row.net:.2f}",
            deposits=row.deposits,
            seen_at=row.seen_at,
        )
        for row in fin.repo.bank_boxes(fin.user_id)
    ]


@router.post("/sync")
def sync(body: SyncIn, fin: Fin, gate: Gate, source: Source, today: Today) -> list[SyncedOut]:
    with finance_slot(gate, fin.user_id), finance_errors():
        done = bank.sync(fin, source, now=datetime.now(UTC), today=today, only_due=body.only_due)
    return _synced(done)


@router.delete("/links/{link_id}", status_code=_NO_CONTENT)
def unlink(link_id: str, fin: Fin) -> Response:
    with finance_errors():
        bank.unlink(fin, finance_id(link_id, "Ligação não encontrada."))
    return Response(status_code=_NO_CONTENT)
