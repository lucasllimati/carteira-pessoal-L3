"""Comunicados oficiais dos ativos da pessoa, como lista de conferência (ADR 0060).

- `GET /notices` (header anti-CSRF): os dos últimos meses e os já marcados. A CVM é lida em
  arquivos inteiros: nenhum código sai. `available` falso = a fonte não respondeu; os marcados
  vêm do mesmo jeito.
- `PUT /notices/marks`: `{keys, status}`; `status` nulo desfaz. 404 se algum não é de um ativo
  da pessoa.
"""

import threading
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.market_data.cvm_notices import CvmNoticeProvider
from carteira.adapters.persistence.notices import NoticeMarkRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    LedgerRepository,
    WatchlistRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    audit,
    ledger,
    notice_marks,
    require_web_client,
    watchlist,
)
from carteira.application import notices as cases
from carteira.domain.errors import DomainError
from carteira.domain.portfolio.notices import MAX_KEY, NoticeKind, NoticeProvider, NoticeStatus

router = APIRouter(prefix="/notices", tags=["comunicados"])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Watchlist = Annotated[WatchlistRepository, Depends(watchlist)]
Marks = Annotated[NoticeMarkRepository, Depends(notice_marks)]

_PROVIDER: CvmNoticeProvider | None = None
_LOCK = threading.Lock()


def get_notice_provider() -> NoticeProvider:
    """Um por processo: o índice da CVM vale por um dia."""
    global _PROVIDER  # noqa: PLW0603 - índice baixado reaproveitado
    with _LOCK:
        if _PROVIDER is None:
            _PROVIDER = CvmNoticeProvider()
        return _PROVIDER


Provider = Annotated[NoticeProvider, Depends(get_notice_provider)]


class NoticeOut(BaseModel):
    key: str
    tickers: list[str]
    # Quatro letras: o nome que resta quando o ativo já foi vendido.
    code: str
    watched: bool
    day: date
    kind: NoticeKind
    title: str
    url: str
    event_day: date | None
    status: NoticeStatus | None


class NoticesOut(BaseModel):
    available: bool
    # Entrega mais recente do arquivo, de qualquer empresa ou fundo: até onde a CVM publicou.
    published_until: date | None
    items: list[NoticeOut]


class MarksIn(BaseModel):
    keys: list[Annotated[str, Field(min_length=1, max_length=MAX_KEY)]] = Field(
        min_length=1, max_length=cases.MAX_BATCH
    )
    status: NoticeStatus | None


def _out(view: cases.NoticeView) -> NoticeOut:
    notice = view.notice
    return NoticeOut(
        key=notice.key,
        tickers=list(view.tickers),
        code=view.code,
        watched=view.watched,
        day=notice.day,
        kind=notice.kind,
        title=notice.title,
        url=notice.url,
        event_day=notice.event_day,
        status=view.status,
    )


@router.get("", dependencies=[Depends(require_web_client)])
def list_notices(
    user_id: CurrentUserId,
    ledger_repo: Ledger,
    watch_repo: Watchlist,
    marks: Marks,
    provider: Provider,
) -> NoticesOut:
    found = provider.notices()
    return NoticesOut(
        available=bool(found),
        published_until=max((items[0].day for items in found.values() if items), default=None),
        items=[
            _out(view)
            for view in cases.list_notices(ledger_repo, watch_repo, marks, user_id, found)
        ],
    )


@router.put(
    "/marks",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def mark_notices(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: MarksIn,
    user_id: CurrentUserId,
    ledger_repo: Ledger,
    watch_repo: Watchlist,
    marks: Marks,
    audit_repo: Annotated[AuditRepository, Depends(audit)],
    provider: Provider,
) -> Response:
    context = cases.MarkContext(ledger_repo, watch_repo, marks, audit_repo, user_id)
    try:
        cases.mark_notices(context, provider.notices(), body.keys, body.status)
    except cases.NoticeNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
