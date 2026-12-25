"""Eventos da B3 (desdobro, grupamento, bonificação, subscrição, amortização): listar e manter.

- Importados vêm do extrato de Movimentação; manuais são lançados pela pessoa.
- O custo por ação de bonificação e subscrição pode ser informado em qualquer evento,
  inclusive importado: o extrato não traz esse valor, então informar só completa o
  lançamento (o PM continua derivado do ledger). A chave de deduplicação não inclui
  o custo, então reimportar o extrato não duplica o evento.
- Editar vale para todos e é no lugar (o id não muda). O do extrato mantém a importação e a
  chave: reimportar acha a linha e não traz a versão do arquivo de volta. O manual ganha a
  chave dos campos novos, então importar depois o mesmo evento não duplica.
- Excluir vale para todos. O manual some; o do extrato deixa a chave lembrada
  (`import_exclusions`), então importar de novo, ou outro arquivo com a mesma linha, não o
  traz de volta. Toda mudança trava o usuário, revalida o ledger inteiro e vai para a
  auditoria (ativo e tipo, sem valores).
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    CorporateEventRepository,
    LedgerRepository,
    to_corporate_event,
)
from carteira.application.asset_settings import forget_orphans
from carteira.application.dedupe import event_fields, first_free_key
from carteira.application.limits import (
    MAX_EVENTS_PER_USER,
    MAX_IMPORT_EXCLUSIONS_PER_USER,
    check_event_ranges,
    require_room,
)
from carteira.application.revalidate import revalidate
from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.ledger import COST_BEARING_EVENTS, CorporateEvent, CorporateEventKind
from carteira.domain.money import Money
from carteira.domain.ticker_alias import resolve

EVENT_LABEL = {
    CorporateEventKind.SPLIT: "desdobro",
    CorporateEventKind.REVERSE_SPLIT: "grupamento",
    CorporateEventKind.BONUS: "bonificação",
    CorporateEventKind.SUBSCRIPTION: "subscrição",
    CorporateEventKind.AMORTIZATION: "amortização",
}


class EventNotFoundError(DomainError):
    """Evento inexistente ou de outro usuário."""


class EventInUseError(DomainError):
    """Excluir deixaria uma venda posterior maior que a posição."""


@dataclass(frozen=True, slots=True)
class EventView:
    id: uuid.UUID
    event: CorporateEvent
    import_id: uuid.UUID | None
    import_file_name: str | None
    created_at: datetime


def _summary(event: CorporateEvent) -> str:
    return f"{event.ticker} {EVENT_LABEL[event.kind]} em {event.event_date:%d/%m/%Y}"


def list_events(
    ledger_repo: LedgerRepository, repo: CorporateEventRepository, user_id: uuid.UUID
) -> list[EventView]:
    names = {row.id: row.file_name for row in ledger_repo.list_imports(user_id)}
    return [
        EventView(
            id=row.id,
            event=to_corporate_event(row),
            import_id=row.import_id,
            import_file_name=names.get(row.import_id) if row.import_id else None,
            created_at=row.created_at,
        )
        for row in repo.list_rows(user_id)
    ]


def create_event(
    ledger_repo: LedgerRepository,
    repo: CorporateEventRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    event: CorporateEvent,
) -> uuid.UUID:
    check_event_ranges([event])
    ledger_repo.lock_user(user_id)
    require_room(repo.count(user_id), 1, MAX_EVENTS_PER_USER)
    key = first_free_key(event_fields(event), lambda keys: repo.existing_keys(user_id, keys))
    event_id = repo.add_events(user_id, None, [(event, key)])[0]
    ledger_repo.reapply_aliases(user_id, {event.ticker})  # código de hoje (ADR 0013)
    revalidate(ledger_repo, user_id, {event.ticker})  # erro desfaz a transação inteira
    audit.record(user_id, "event.created", _summary(event))
    return event_id


def update_event(  # noqa: PLR0917 - repositórios + dados da mudança
    ledger_repo: LedgerRepository,
    repo: CorporateEventRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
    event: CorporateEvent,
) -> None:
    """Corrige data, ativo, tipo, quantidade, moeda e custo de um evento, manual ou do
    extrato. O ledger do ativo (e do código antigo, se mudou) é conferido de novo: se uma
    venda posterior deixar de fechar, nada é gravado."""
    check_event_ranges([event])
    ledger_repo.lock_user(user_id)
    row = repo.get(user_id, event_id)
    if row is None:
        raise EventNotFoundError("Evento não encontrado.")
    old_ticker = row.ticker  # a edição no lugar atualiza `row`: guarda o código de antes
    before = _summary(to_corporate_event(row))
    # O código digitado é o mesmo papel da linha (troca de código, ADR 0013): fica o original.
    same_asset = resolve(ledger_repo.ticker_aliases(user_id), event.ticker) == old_ticker
    original = (row.ticker_before or old_ticker) if same_asset else event.ticker
    key = None
    if row.import_id is None:
        own = row.dedupe_key
        key = first_free_key(
            event_fields(replace(event, ticker=original)),
            lambda keys: repo.existing_keys(user_id, keys) - {own},
        )
    repo.edit(row, event, ticker=original, key=key)
    ledger_repo.reapply_aliases(user_id, {original})
    revalidate(ledger_repo, user_id, {old_ticker, original})  # erro desfaz a transação inteira
    forget_orphans(ledger_repo, audit, user_id)  # o código do ativo pode ter mudado
    audit.record(
        user_id,
        "event.updated",
        f"{before} → {_summary(event)}" + (" (do arquivo)" if row.import_id is not None else ""),
    )


def set_unit_cost(  # noqa: PLR0917 - repositórios + dados da mudança
    ledger_repo: LedgerRepository,
    repo: CorporateEventRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
    unit_cost: Money | None,
) -> None:
    """Informa (ou volta a deixar pendente) o custo por ação de um evento."""
    ledger_repo.lock_user(user_id)
    row = repo.get(user_id, event_id)
    if row is None:
        raise EventNotFoundError("Evento não encontrado.")
    current = to_corporate_event(row)
    if current.kind not in COST_BEARING_EVENTS:
        raise InvalidTransactionError("Só bonificação e subscrição têm custo por ação.")
    updated = CorporateEvent(
        event_date=current.event_date,
        ticker=current.ticker,
        kind=current.kind,
        quantity=current.quantity,
        currency=current.currency,
        unit_cost=unit_cost,
    )
    check_event_ranges([updated])
    row.unit_cost = None if unit_cost is None else unit_cost.amount
    audit.record(user_id, "event.cost_set", _summary(updated))


def delete_event(
    ledger_repo: LedgerRepository,
    repo: CorporateEventRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
) -> None:
    ledger_repo.lock_user(user_id)
    row = repo.get(user_id, event_id)
    if row is None:
        raise EventNotFoundError("Evento não encontrado.")
    summary = _summary(to_corporate_event(row))
    ticker = row.ticker  # código de hoje, guardado antes de apagar
    if row.import_id is None:
        repo.delete(user_id, event_id)
    else:
        require_room(ledger_repo.count_exclusions(user_id), 1, MAX_IMPORT_EXCLUSIONS_PER_USER)
        repo.exclude_event(user_id, row)
        summary += " (do arquivo)"
    try:
        revalidate(ledger_repo, user_id, {ticker})
    except DomainError:
        raise EventInUseError(
            "Não dá para excluir: vendas posteriores dependem deste evento."
        ) from None
    forget_orphans(ledger_repo, audit, user_id)
    audit.record(user_id, "event.deleted", summary)
