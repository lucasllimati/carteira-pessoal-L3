"""Cashback, pontos e milhas em Finanças, sempre da pessoa da sessão.

- `GET`/`POST /finance/rewards`, `PUT`/`DELETE /finance/rewards/{id}`: o programa, o saldo, o que
  vence e, num ano, quanto o cartão devolveu contra a anuidade.

Programa de outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import require_web_client
from carteira.api.routes.finance import Fin, finance_errors, finance_id
from carteira.application.finance import rewards as cases

router = APIRouter(
    prefix="/finance/rewards", tags=["finanças"], dependencies=[Depends(require_web_client)]
)
_MISSING = "Programa não encontrado."
_FIRST_DAY, _LAST_DAY = date(1971, 1, 1), date(2099, 12, 31)


class RewardIn(BaseModel):
    name: str = Field(min_length=1, max_length=cases.MAX_NAME)
    kind: cases.RewardKind
    balance: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    # Quanto vence e quando: os dois ou nenhum.
    expiring: Decimal | None = Field(default=None, gt=0, max_digits=15, decimal_places=2)
    expires_on: date | None = Field(default=None, ge=_FIRST_DAY, le=_LAST_DAY)
    # Quanto voltou em reais e a anuidade do ano: os três ou nenhum.
    result_year: int | None = Field(default=None, ge=_FIRST_DAY.year, le=_LAST_DAY.year)
    returned: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    fee: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)

    def to_input(self) -> cases.RewardInput:
        return cases.RewardInput(**self.model_dump())


class RewardOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: cases.RewardKind
    balance: str
    expiring: str | None
    expires_on: date | None
    result_year: int | None
    returned: str | None
    fee: str | None


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _out(view: cases.RewardView) -> RewardOut:
    data = view.data
    return RewardOut(
        id=view.id,
        name=data.name,
        kind=data.kind,
        balance=f"{data.balance:.2f}",
        expiring=_money(data.expiring),
        expires_on=data.expires_on,
        result_year=data.result_year,
        returned=_money(data.returned),
        fee=_money(data.fee),
    )


@router.get("")
def list_rewards(fin: Fin) -> list[RewardOut]:
    with finance_errors():
        return [_out(view) for view in cases.list_rewards(fin)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_reward(body: RewardIn, fin: Fin) -> RewardOut:
    with finance_errors():
        return _out(cases.create_reward(fin, body.to_input()))


@router.put("/{reward_id}")
def update_reward(reward_id: str, body: RewardIn, fin: Fin) -> RewardOut:
    with finance_errors():
        return _out(cases.update_reward(fin, finance_id(reward_id, _MISSING), body.to_input()))


@router.delete("/{reward_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reward(reward_id: str, fin: Fin) -> Response:
    with finance_errors():
        cases.delete_reward(fin, finance_id(reward_id, _MISSING))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
