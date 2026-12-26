"""Classes criadas pela pessoa (ADR 0035), em `/allocation/classes`.

- `GET` lista; `POST` cria (nome, moeda e classe-base, que manda no imposto); `PUT /{id}` só
  renomeia; `DELETE /{id}` devolve ativos, investimentos e meta à classe-base.
- Sempre da pessoa da sessão; classe de outra pessoa = 404.
"""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.api.custom_class_out import CustomClassOut, custom_out
from carteira.api.deps import CurrentUserId, assets, audit, person_ledger, require_web_client
from carteira.api.routes.holdings import ClassName
from carteira.application import custom_classes as cases
from carteira.domain.errors import DomainError
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.custom_classes import ClassNotFoundError

router = APIRouter(
    prefix="/allocation/classes", tags=["alocação"], dependencies=[Depends(require_web_client)]
)
Assets = Annotated[AssetRepository, Depends(assets)]
Ledger = Annotated[LedgerRepository, Depends(person_ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
_NOT_FOUND = "Classe não encontrada."

Name = Annotated[str, Field(min_length=1, max_length=cases.MAX_NAME * 2)]


class ClassIn(BaseModel):
    name: Name
    currency: Literal["BRL", "USD"]
    base_class: ClassName


class RenameIn(BaseModel):
    name: Name


def _parse_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None


@router.get("")
def list_classes(user_id: CurrentUserId, asset_repo: Assets) -> list[CustomClassOut]:
    return [custom_out(item) for item in cases.list_classes(asset_repo, user_id)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_class(
    body: ClassIn, user_id: CurrentUserId, repo: Ledger, asset_repo: Assets, audit_repo: Audit
) -> CustomClassOut:
    try:
        created = cases.create_class(
            repo,
            asset_repo,
            audit_repo,
            user_id,
            body.name,
            Currency(body.currency),
            AssetClass(body.base_class),
        )
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return custom_out(created)


@router.put("/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def rename_class(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    class_id: str,
    body: RenameIn,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    audit_repo: Audit,
) -> Response:
    try:
        cases.rename_class(repo, asset_repo, audit_repo, user_id, _parse_id(class_id), body.name)
    except ClassNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_class(
    class_id: str, user_id: CurrentUserId, repo: Ledger, asset_repo: Assets, audit_repo: Audit
) -> Response:
    try:
        cases.delete_class(repo, asset_repo, audit_repo, user_id, _parse_id(class_id))
    except ClassNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
