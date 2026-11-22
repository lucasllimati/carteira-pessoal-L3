"""Carteiras da pessoa da sessão (ADR 0009).

- `GET /portfolios`: a principal primeiro, com o número de ativos de cada uma.
- `POST /portfolios` (`{name}`): cria (até 10).
- `PATCH /portfolios/{id}` (`{name}`): renomeia.
- `POST /portfolios/{id}/main`: torna a principal (o imposto passa a ser calculado nela).
- `DELETE /portfolios/{id}` (`{password, code?}`): apaga a carteira e tudo dela; pede a
  senha (e o código, com o 2FA ligado), pelo limitador de reautenticação; a principal
  nunca (409).

O id no caminho só vale se a carteira for da pessoa da sessão: alheia ou inexistente = 404.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    TwoFactorRepository,
    UserRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    app_settings,
    audit,
    portfolios,
    require_web_client,
    two_factor,
    users,
)
from carteira.api.reauth import confirm_code_if_enabled, password_check
from carteira.application import portfolios as cases
from carteira.core.config import Settings

router = APIRouter(
    prefix="/portfolios", tags=["portfolios"], dependencies=[Depends(require_web_client)]
)
Portfolios = Annotated[PortfolioRepository, Depends(portfolios)]
Audit = Annotated[AuditRepository, Depends(audit)]
Users = Annotated[UserRepository, Depends(users)]
TwoFactor = Annotated[TwoFactorRepository, Depends(two_factor)]
AppSettings = Annotated[Settings, Depends(app_settings)]


class PortfolioIn(BaseModel):
    # O limite real (60, depois de normalizar) é conferido no caso de uso, com mensagem
    # em pt-BR; este só barra corpos absurdos antes.
    name: str = Field(max_length=200)


class DeleteIn(BaseModel):
    password: str = Field(max_length=256)
    # Obrigatório só com o 2FA ligado (aplicativo ou recuperação).
    code: str | None = Field(default=None, max_length=32)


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
def delete(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    portfolio_id: uuid.UUID,
    body: DeleteIn,
    request: Request,
    user_id: CurrentUserId,
    repo: Portfolios,
    audit_repo: Audit,
    user_repo: Users,
    second_repo: TwoFactor,
    settings: AppSettings,
) -> None:
    try:
        with password_check(request, user_id):
            confirm_code_if_enabled(
                request,
                user_id,
                settings=settings,
                users=user_repo,
                repo=second_repo,
                code=body.code,
            )
            cases.remove(
                repo, audit_repo, user_id, portfolio_id, users=user_repo, password=body.password
            )
    except _ERRORS as exc:
        raise _as_http(exc) from None
