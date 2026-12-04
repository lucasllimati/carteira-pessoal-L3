"""Metas salvas da pessoa (patrimônio líquido e renda passiva por mês), em reais.

Uma por tipo; o progresso é calculado na tela com os números que ela já tem. Sempre da
pessoa da sessão; apagar o que não existe = 404.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import AuditRepository, ReserveRepository
from carteira.api.deps import CurrentUserId, audit, require_web_client, reserve

router = APIRouter(prefix="/goals", tags=["metas"], dependencies=[Depends(require_web_client)])
Goals = Annotated[ReserveRepository, Depends(reserve)]
Audit = Annotated[AuditRepository, Depends(audit)]
Kind = Literal["net_worth", "passive_income"]
# Só dígitos ASCII: `\d` aceitaria outros alfabetos e a data estouraria em 500.
_MONTH = r"^20[0-9]{2}-(0[1-9]|1[0-2])$"


class GoalIn(BaseModel):
    target: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    target_month: str | None = Field(default=None, pattern=_MONTH)


class GoalOut(BaseModel):
    kind: Kind
    target: str
    target_month: str | None


@router.get("")
def list_goals(user_id: CurrentUserId, repo: Goals) -> list[GoalOut]:
    return [
        GoalOut(
            kind=row.kind,
            target=f"{row.target:.2f}",
            target_month=None if row.target_month is None else row.target_month.isoformat()[:7],
        )
        for row in repo.financial_goals(user_id)
    ]


@router.put("/{kind}", status_code=status.HTTP_204_NO_CONTENT)
def set_goal(
    kind: Kind, body: GoalIn, user_id: CurrentUserId, repo: Goals, audit_repo: Audit
) -> Response:
    month = None if body.target_month is None else date.fromisoformat(f"{body.target_month}-01")
    repo.set_financial_goal(user_id, kind, body.target, month)
    audit_repo.record(user_id, "goal.set", "meta salva")  # sem valor
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{kind}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(kind: Kind, user_id: CurrentUserId, repo: Goals, audit_repo: Audit) -> Response:
    if not repo.delete_financial_goal(user_id, kind):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meta não encontrada.")
    audit_repo.record(user_id, "goal.deleted", "meta apagada")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
