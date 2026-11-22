"""Carteiras da pessoa da sessão (ADR 0009).

- `GET /portfolios`: a principal primeiro, com o número de ativos de cada uma.
- `POST /portfolios` (`{name}`): cria (até 10).
- `PATCH /portfolios/{id}` (`{name}`): renomeia.
- `POST /portfolios/{id}/main`: torna a principal (o imposto passa a ser calculado nela).
- `DELETE /portfolios/{id}`: apaga a carteira e tudo dela; a principal nunca (409).

O id no caminho só vale se a carteira for da pessoa da sessão: alheia ou inexistente = 404.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import AuditRepository
from carteira.api.deps import CurrentUserId, audit, portfolios, require_web_client
from carteira.application import portfolios as cases

router = APIRouter(
    prefix="/portfolios", tags=["portfolios"], dependencies=[Depends(require_web_client)]
)
Portfolios = Annotated[PortfolioRepository, Depends(portfolios)]
Audit = Annotated[AuditRepository, Depends(audit)]


class PortfolioIn(BaseModel):
    # O limite real (60, depois de normalizar) é conferido no caso de uso, com mensagem
    # em pt-BR; este só barra corpos absurdos antes.
    name: str = Field(max_length=200)


class PortfolioOut(BaseModel):
    id: uuid.UUID
    name: str
    is_main: bool
    assets: int
    created_at: datetime


def _out(view: cases.PortfolioView) -> PortfolioOut:
    return PortfolioOut(
        id=view.id,
        name=view.name,
        is_main=view.is_main,
        assets=view.assets,
        created_at=view.created_at,
    )


def _as_http(exc: Exception) -> HTTPException:
    if isinstance(exc, cases.PortfolioNotFoundError):
        return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    if isinstance(exc, cases.MainPortfolioError):
        return HTTPException(status.HTTP_409_CONFLICT, str(exc))
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


_ERRORS = (cases.PortfolioNotFoundError, cases.MainPortfolioError, cases.InvalidPortfolioError)


@router.get("")
def list_portfolios(user_id: CurrentUserId, repo: Portfolios) -> list[PortfolioOut]:
    return [_out(view) for view in cases.list_portfolios(repo, user_id)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create(
    body: PortfolioIn, user_id: CurrentUserId, repo: Portfolios, audit_repo: Audit
) -> PortfolioOut:
    try:
        return _out(cases.create(repo, audit_repo, user_id, body.name))
    except _ERRORS as exc:
        raise _as_http(exc) from None


@router.patch("/{portfolio_id}")
def rename(
    portfolio_id: uuid.UUID,
    body: PortfolioIn,
    user_id: CurrentUserId,
    repo: Portfolios,
    audit_repo: Audit,
) -> PortfolioOut:
    try:
        return _out(cases.rename(repo, audit_repo, user_id, portfolio_id, body.name))
    except _ERRORS as exc:
        raise _as_http(exc) from None


@router.post("/{portfolio_id}/main")
def make_main(
    portfolio_id: uuid.UUID, user_id: CurrentUserId, repo: Portfolios, audit_repo: Audit
) -> PortfolioOut:
    try:
        return _out(cases.make_main(repo, audit_repo, user_id, portfolio_id))
    except _ERRORS as exc:
        raise _as_http(exc) from None


@router.delete("/{portfolio_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(
    portfolio_id: uuid.UUID, user_id: CurrentUserId, repo: Portfolios, audit_repo: Audit
) -> None:
    try:
        cases.remove(repo, audit_repo, user_id, portfolio_id)
    except _ERRORS as exc:
        raise _as_http(exc) from None
