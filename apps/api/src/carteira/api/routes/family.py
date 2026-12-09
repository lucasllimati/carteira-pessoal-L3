"""Visão consolidada da família (ADR 0021).

- `GET /family/overview?quotes=&share=<id>&share=<id>`: o patrimônio da pessoa (todas as
  carteiras dela) somado às carteiras que outras pessoas compartilharam com ela, por
  pessoa e por classe, em cada moeda (a tela converte o dólar pela PTAX, ADR 0016).
  `share` escolhe quais compartilhadas somar (sem ele, todas); um id que não é acesso
  recebido por quem pede (alheio, revogado ou inventado) = 404.

Só leitura. Cada carteira alheia é registrada na auditoria do dono **antes** da leitura
(transação própria) e conferida de novo na hora de ler: acesso tirado = fora da soma. Uma
leitura por pessoa de cada vez (a mesma trava da `/shared/{id}`), header anti-CSRF e
`Cache-Control: no-store`. Da carteira alheia saem só somas por classe.
"""

import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.db import transaction
from carteira.api.deps import (
    get_session_factory,
    logged_in_user_id,
    require_web_client,
    share_repositories,
)
from carteira.api.routes.portfolio import get_quote_provider
from carteira.api.routes.shares import shared_slot
from carteira.application import family as cases
from carteira.application.shares import (
    InvalidShareError,
    ShareNotFoundError,
    TooManyViewsError,
)
from carteira.domain.errors import DomainError
from carteira.domain.family import MAX_FAMILY_SHARES
from carteira.domain.market import QuoteProvider
from carteira.domain.money import Money

_CENTS = Decimal("0.01")


def _no_store(response: Response) -> None:
    # Dados de outras pessoas: nada fica no cache depois de o acesso sair.
    response.headers["Cache-Control"] = "no-store"


def _amount(money: Money) -> str:
    return str(money.amount.quantize(_CENTS, rounding=ROUND_HALF_EVEN))


router = APIRouter(
    prefix="/family",
    tags=["visão da família"],
    dependencies=[Depends(require_web_client), Depends(_no_store)],
)


class ClassOut(BaseModel):
    currency: str
    asset_class: str
    current_value: str


class PortfolioPartOut(BaseModel):
    name: str
    share_id: uuid.UUID | None
    quotes_used: bool


class PersonOut(BaseModel):
    is_self: bool
    email: str | None
    portfolios: list[PortfolioPartOut]
    classes: list[ClassOut]


class SkippedOut(BaseModel):
    share_id: uuid.UUID
    portfolio_name: str
    owner_email: str
    reason: str


class FamilyOverviewOut(BaseModel):
    quotes_requested: bool
    people: list[PersonOut]
    skipped: list[SkippedOut]


def _person_out(person: cases.Person) -> PersonOut:
    return PersonOut(
        is_self=person.is_self,
        email=person.email,
        portfolios=[
            PortfolioPartOut(name=p.name, share_id=p.share_id, quotes_used=p.quotes_used)
            for p in person.portfolios
        ],
        classes=[
            ClassOut(
                currency=c.amount.currency.value,
                asset_class=c.asset_class.value,
                current_value=_amount(c.amount),
            )
            for c in person.classes
        ],
    )


@router.get("/overview", dependencies=[Depends(shared_slot)])
def family_overview(
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    quotes: Annotated[bool, Query()] = False,  # noqa: FBT002 - parâmetro da URL
    share: Annotated[list[uuid.UUID] | None, Query(max_length=MAX_FAMILY_SHARES)] = None,
) -> FamilyOverviewOut:
    try:
        # Primeiro registra e grava: nada alheio é lido sem a abertura ficar anotada.
        with transaction(factory) as session:
            opened = cases.open_for_family(
                share_repositories(session), user_id, share, datetime.now(UTC)
            )
        with transaction(factory) as session:
            overview = cases.build_overview(
                session,
                share_repositories(session),
                user_id,
                opened,
                provider=provider,
                quotes=quotes,
            )
    except ShareNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except TooManyViewsError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from None
    except InvalidShareError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (ArithmeticError, DomainError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valores fora do intervalo aceito."
        ) from None
    return FamilyOverviewOut(
        quotes_requested=overview.quotes_requested,
        people=[_person_out(p) for p in overview.people],
        skipped=[
            SkippedOut(
                share_id=s.share_id,
                portfolio_name=s.portfolio_name,
                owner_email=s.owner_email,
                reason=s.reason,
            )
            for s in overview.skipped
        ],
    )
