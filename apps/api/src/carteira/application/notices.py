"""Comunicados dos ativos da pessoa, com o que ela já viu (ADR 0060).

- Valem os ativos abertos na carteira em uso e os acompanhados, em reais. PETR3 e PETR4 são da
  mesma empresa: o comunicado aparece uma vez, com os dois códigos.
- Marcar guarda uma cópia do título e do link, tirados da CVM e nunca do pedido: o histórico
  fica depois que o comunicado sai do arquivo.
- Marcado continua na lista mesmo que o ativo tenha sido vendido.
"""

import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from carteira.adapters.persistence.models import NoticeMarkRow
from carteira.adapters.persistence.notices import NoticeMarkRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    LedgerRepository,
    WatchlistRepository,
)
from carteira.application.limits import require_room
from carteira.application.price_ranges import open_tickers
from carteira.domain.errors import DomainError
from carteira.domain.money import Currency
from carteira.domain.portfolio.notices import CODE_LENGTH, Notice, NoticeKind, NoticeStatus

MAX_MARKS = 5000
MAX_BATCH = 500


class NoticeNotFoundError(DomainError):
    """Comunicado que não é de um ativo da pessoa."""


@dataclass(frozen=True, slots=True)
class NoticeView:
    notice: Notice
    tickers: tuple[str, ...]  # vazio = o ativo não está mais na carteira nem na lista
    code: str
    watched: bool  # só acompanhado, sem posição aberta
    status: NoticeStatus | None


def _of_row(row: NoticeMarkRow) -> Notice:
    return Notice(row.key, row.day, NoticeKind(row.kind), row.title, row.url, row.event_day)


def _codes(
    ledger: LedgerRepository, watchlist: WatchlistRepository, user_id: uuid.UUID
) -> tuple[dict[str, list[str]], set[str]]:
    held = open_tickers(ledger, user_id, Currency.BRL)
    watched = {
        row.ticker for row in watchlist.list_rows(user_id) if row.currency == Currency.BRL.value
    }
    codes: dict[str, list[str]] = {}
    for ticker in sorted(held | watched):
        codes.setdefault(ticker[:CODE_LENGTH], []).append(ticker)
    return codes, {ticker[:CODE_LENGTH] for ticker in held}


def list_notices(
    ledger: LedgerRepository,
    watchlist: WatchlistRepository,
    marks: NoticeMarkRepository,
    user_id: uuid.UUID,
    found: Mapping[str, Sequence[Notice]],
) -> list[NoticeView]:
    codes, held = _codes(ledger, watchlist, user_id)
    rows = {row.key: row for row in marks.list_rows(user_id)}
    views = {
        notice.key: NoticeView(
            notice,
            tuple(tickers),
            code,
            code not in held,
            NoticeStatus(rows[notice.key].status) if notice.key in rows else None,
        )
        for code, tickers in codes.items()
        for notice in found.get(code, ())
    }
    for key, row in rows.items():
        if key not in views:
            views[key] = NoticeView(
                _of_row(row),
                tuple(codes.get(row.code, ())),
                row.code,
                row.code not in held,
                NoticeStatus(row.status),
            )
    return sorted(views.values(), key=lambda v: (v.notice.day, v.notice.key), reverse=True)


@dataclass(frozen=True, slots=True)
class MarkContext:
    ledger: LedgerRepository
    watchlist: WatchlistRepository
    marks: NoticeMarkRepository
    audit: AuditRepository
    user_id: uuid.UUID


def mark_notices(
    ctx: MarkContext,
    found: Mapping[str, Sequence[Notice]],
    keys: Collection[str],
    status: NoticeStatus | None,
) -> None:
    """Marca os comunicados; sem `status`, voltam a ser novos."""
    ctx.ledger.lock_user(ctx.user_id)  # o limite não estoura com dois envios ao mesmo tempo
    views = {
        view.notice.key: view
        for view in list_notices(ctx.ledger, ctx.watchlist, ctx.marks, ctx.user_id, found)
    }
    wanted = set(keys)
    if not wanted <= views.keys():
        raise NoticeNotFoundError("Comunicado não encontrado.")
    if status is None:
        ctx.marks.delete(ctx.user_id, wanted)
    else:
        new = sum(1 for key in wanted if views[key].status is None)
        require_room(ctx.marks.count(ctx.user_id), new, MAX_MARKS)
        ctx.marks.save(
            ctx.user_id,
            [
                {
                    "key": key,
                    "code": views[key].code,
                    "status": status.value,
                    "kind": views[key].notice.kind.value,
                    "title": views[key].notice.title,
                    "url": views[key].notice.url,
                    "day": views[key].notice.day,
                    "event_day": views[key].notice.event_day,
                }
                for key in sorted(wanted)
            ],
        )
    ctx.audit.record(ctx.user_id, "notices.marked", str(len(wanted)))
