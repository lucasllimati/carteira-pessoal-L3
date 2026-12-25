"""Cashback, pontos e milhas (ideia B7): o saldo de cada programa, o que vence e, num ano, quanto
o cartão devolveu contra a anuidade.

- Tudo digitado pela pessoa: nenhum programa é consultado. Nome cifrado; teto de `MAX_REWARDS`.
- Pontos e milhas são inteiros; o cashback é em reais.
- O valor devolvido é o que a pessoa diz que recebeu, em reais: o app não dá preço ao ponto.
- Não entra no patrimônio nem nos gastos.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from carteira.adapters.persistence.models import FinanceRewardRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.budgets import MAX_AMOUNT
from carteira.application.finance.context import Finance, FinanceNotFoundError
from carteira.application.limits import require_room

NAME = "finance_rewards.name"
MAX_REWARDS = 50
MAX_NAME = 80
_CENT = Decimal("0.01")


class RewardKind(StrEnum):
    POINTS = "points"
    MILES = "miles"
    CASHBACK = "cashback"


@dataclass(frozen=True, slots=True)
class RewardInput:
    name: str
    kind: RewardKind
    balance: Decimal
    expiring: Decimal | None = None
    expires_on: date | None = None
    result_year: int | None = None
    returned: Decimal | None = None
    fee: Decimal | None = None


@dataclass(frozen=True, slots=True)
class RewardView:
    id: uuid.UUID
    data: RewardInput


def _validate(data: RewardInput) -> str:
    name = data.name.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise InvalidFinanceInputError(f"Programa: dê um nome de até {MAX_NAME} caracteres.")
    amounts = [v for v in (data.balance, data.expiring, data.returned, data.fee) if v is not None]
    if any(not 0 <= v <= MAX_AMOUNT or v != v.quantize(_CENT) for v in amounts):
        raise InvalidFinanceInputError("Programa: valores a partir de zero, até 2 casas.")
    whole = [v for v in (data.balance, data.expiring) if v is not None]
    if data.kind is not RewardKind.CASHBACK and any(v != v.to_integral_value() for v in whole):
        raise InvalidFinanceInputError("Programa: pontos e milhas são números inteiros.")
    if (data.expiring is None) != (data.expires_on is None):
        raise InvalidFinanceInputError("Programa: informe quanto vence junto com a data.")
    if data.expiring is not None and not 0 < data.expiring <= data.balance:
        raise InvalidFinanceInputError("Programa: o que vence não pode passar do saldo.")
    if len({v is None for v in (data.result_year, data.returned, data.fee)}) > 1:
        raise InvalidFinanceInputError(
            "Programa: informe o ano, quanto voltou e a anuidade, ou deixe os três vazios."
        )
    return name


def _data(fin: Finance, row: FinanceRewardRow) -> RewardInput:
    return RewardInput(
        name=fin.open(NAME, row.name),
        kind=RewardKind(row.kind),
        balance=row.balance,
        expiring=row.expiring,
        expires_on=row.expires_on,
        result_year=row.result_year,
        returned=row.returned,
        fee=row.fee,
    )


def _row(fin: Finance, reward_id: uuid.UUID) -> FinanceRewardRow:
    row = fin.repo.reward(fin.user_id, reward_id)
    if row is None:
        raise FinanceNotFoundError("Programa não encontrado.")
    return row


def _fill(fin: Finance, row: FinanceRewardRow, data: RewardInput, name: str) -> None:
    row.name = fin.seal(NAME, name)
    row.kind = data.kind.value
    row.balance = data.balance
    row.expiring = data.expiring
    row.expires_on = data.expires_on
    row.result_year = data.result_year
    row.returned = data.returned
    row.fee = data.fee


def list_rewards(fin: Finance) -> list[RewardView]:
    """O que vence primeiro em cima; sem validade, por nome."""
    views = [RewardView(row.id, _data(fin, row)) for row in fin.repo.rewards(fin.user_id)]
    return sorted(
        views, key=lambda v: (v.data.expires_on or date.max, v.data.name.casefold(), str(v.id))
    )


def reward_inputs(fin: Finance) -> list[RewardInput]:
    return [_data(fin, row) for row in fin.repo.rewards(fin.user_id)]


def create_reward(fin: Finance, data: RewardInput) -> RewardView:
    fin.repo.lock_user(fin.user_id)  # pedidos em paralelo não passam do teto
    name = _validate(data)
    require_room(fin.repo.count_rewards(fin.user_id), 1, MAX_REWARDS)
    row = FinanceRewardRow(user_id=fin.user_id)
    _fill(fin, row, data, name)
    fin.repo.add_reward(row)
    fin.audit.record(fin.user_id, "finance.reward_created", "programa")
    return RewardView(row.id, _data(fin, row))


def update_reward(fin: Finance, reward_id: uuid.UUID, data: RewardInput) -> RewardView:
    fin.repo.lock_user(fin.user_id)
    row = _row(fin, reward_id)
    _fill(fin, row, data, _validate(data))
    fin.audit.record(fin.user_id, "finance.reward_updated", "programa")
    return RewardView(row.id, _data(fin, row))


def delete_reward(fin: Finance, reward_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    fin.repo.delete_reward(_row(fin, reward_id))
    fin.audit.record(fin.user_id, "finance.reward_deleted", "programa")
