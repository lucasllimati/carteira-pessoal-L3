"""Lista de acompanhamento (ativos para comprar depois ou ver se compensam).

- `GET /watchlist[?quotes=true]`: os itens da pessoa; com `quotes=true` (header
  anti-CSRF), cotação, variação do dia e distância até o preço teto. Só os códigos
  vão ao provedor. A classe é a que a pessoa escolheu ou, sem escolha, a sugerida pelo código.
- `PUT /watchlist/{ticker}`: cria ou atualiza (moeda, preço teto, P/VP máximo, nota de 1 a 5,
  anotação). 422 para dado inválido ou lista cheia.
- `DELETE /watchlist/{ticker}`: 404 se o ativo não está na lista desta pessoa.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    AuditRepository,
    LedgerRepository,
    WatchlistRepository,
)
from carteira.api.custom_class_out import CustomClassRef, custom_ref
from carteira.api.deps import (
    CurrentUserId,
    assets,
    audit,
    person_ledger,
    require_web_client,
    watchlist,
)
from carteira.api.formatting import money_out, pct_out, plain
from carteira.api.routes.portfolio import get_quote_provider
from carteira.application import watchlist as cases
from carteira.application.allocation import load_classes, resolve_keys
from carteira.domain.errors import DomainError
from carteira.domain.market import QuoteProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.custom_classes import PersonClasses, base_of

router = APIRouter(prefix="/watchlist", tags=["acompanhamento"])
Ledger = Annotated[LedgerRepository, Depends(person_ledger)]
Watchlist = Annotated[WatchlistRepository, Depends(watchlist)]
Assets = Annotated[AssetRepository, Depends(assets)]
Audit = Annotated[AuditRepository, Depends(audit)]


class WatchIn(BaseModel):
    currency: Literal["BRL", "USD"]
    ceiling_price: Decimal | None = Field(
        default=None, gt=0, lt=Decimal(10) ** 12, max_digits=20, decimal_places=8
    )
    max_price_to_book: Decimal | None = Field(default=None, gt=0, lt=1000, decimal_places=2)
    priority: int | None = Field(default=None, ge=1, le=5)
    note: str | None = Field(default=None, max_length=200)


class WatchOut(BaseModel):
    ticker: str
    currency: str
    # A escolhida pela pessoa ou a sugerida pelo código; com uma classe criada, a base dela.
    asset_class: str
    custom_class: CustomClassRef | None = None
    ceiling_price: str | None
    max_price_to_book: str | None
    # Quanto a pessoa quer comprar, de 1 a 5 (5 = o que mais quer).
    priority: int | None
    note: str | None
    market_price: str | None = None
    # De quando é a cotação: parada, a distância até o teto pode não valer mais.
    quote_as_of: datetime | None = None
    day_change_pct: str | None = None
    # (teto - cotação) / teto x 100: positivo = abaixo do teto.
    ceiling_gap_pct: str | None = None


class WatchlistOut(BaseModel):
    quotes_requested: bool
    items: list[WatchOut]


def _out(item: cases.WatchItem, classes: PersonClasses) -> WatchOut:
    quote = item.quote
    key = resolve_keys([(item.ticker, item.currency)], classes)[item.ticker]
    return WatchOut(
        ticker=item.ticker,
        currency=item.currency,
        asset_class=base_of(key).value,
        custom_class=custom_ref(key),
        ceiling_price=None if item.ceiling is None else plain(item.ceiling.amount),
        max_price_to_book=None if item.max_price_to_book is None else plain(item.max_price_to_book),
        priority=item.priority,
        note=item.note,
        market_price=None if quote is None else money_out(quote.price),
        quote_as_of=None if quote is None else quote.as_of,
        day_change_pct=None if quote is None else pct_out(quote.day_change_pct),
        ceiling_gap_pct=pct_out(item.ceiling_gap_pct),
    )


@router.get("")
def list_watchlist(
    *,
    user_id: CurrentUserId,
    repo: Watchlist,
    asset_repo: Assets,
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    quotes: Annotated[bool, Query(description="Busca cotações (envia só os tickers)")] = False,
    x_carteira_client: Annotated[str | None, Header()] = None,
    sec_fetch_site: Annotated[str | None, Header()] = None,
) -> WatchlistOut:
    if quotes:
        require_web_client(x_carteira_client, sec_fetch_site)
    items = cases.list_items(repo, user_id)
    found = (
        provider.get_quotes({item.ticker: item.currency for item in items})
        if quotes and items
        else {}
    )
    classes = load_classes(asset_repo, user_id)
    return WatchlistOut(
        quotes_requested=quotes,
        items=[_out(item, classes) for item in cases.list_items(repo, user_id, found)],
    )


@router.put("/{ticker}", dependencies=[Depends(require_web_client)])
def save_item(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    ticker: str,
    body: WatchIn,
    user_id: CurrentUserId,
    ledger_repo: Ledger,
    repo: Watchlist,
    asset_repo: Assets,
    audit_repo: Audit,
) -> WatchOut:
    change = cases.WatchChange(
        ticker=ticker,
        currency=Currency(body.currency),
        ceiling_price=body.ceiling_price,
        max_price_to_book=body.max_price_to_book,
        priority=body.priority,
        note=body.note,
    )
    try:
        item = cases.save_item(ledger_repo, repo, audit_repo, user_id, change)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return _out(item, load_classes(asset_repo, user_id))


@router.delete(
    "/{ticker}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def remove_item(
    ticker: str, user_id: CurrentUserId, ledger_repo: Ledger, repo: Watchlist, audit_repo: Audit
) -> Response:
    try:
        cases.remove_item(ledger_repo, repo, audit_repo, user_id, ticker)
    except cases.WatchItemNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
