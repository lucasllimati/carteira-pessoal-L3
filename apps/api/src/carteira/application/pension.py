"""Previdência privada (caso previdencia-001): planos, aportes do ano e quanto ainda abate.

Os planos são investimentos acompanhados pelo valor com `pension_plan` preenchido. Só o
movimento "aporte" conta como contribuição: o saldo de partida não diz quando nem quanto foi
pago. O rendimento tributável vem no pedido e não é guardado.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.repositories import HoldingRepository
from carteira.application.holdings import HoldingView, list_holdings
from carteira.domain.holdings import HoldingEntryKind
from carteira.domain.tax.pension import (
    BracketTotal,
    Contribution,
    DeductionRoom,
    NextDrop,
    PensionPlan,
    PensionRegime,
    by_bracket,
    deduction_room,
)

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class PlanView:
    holding: HoldingView
    plan: PensionPlan
    contributed: Decimal  # soma dos aportes registrados
    contributed_year: Decimal
    # Faixas da tabela regressiva; None no regime progressivo ou quando já houve resgate
    # (não dá para saber de quais aportes ele saiu).
    brackets: tuple[BracketTotal, ...] | None
    next_drop: NextDrop | None


def _plan(view: HoldingView, plan: PensionPlan, today: date) -> PlanView:
    paid = [
        Contribution(e.entry.entry_date, e.entry.amount.amount)
        for e in view.entries
        if e.entry.kind is HoldingEntryKind.DEPOSIT and e.entry.entry_date <= today
    ]
    withdrawn = any(e.entry.kind is HoldingEntryKind.WITHDRAWAL for e in view.entries)
    unknown = withdrawn or not paid or view.pension_regime is PensionRegime.PROGRESSIVE
    brackets, drop = ([], None) if unknown else by_bracket(paid, today)
    return PlanView(
        holding=view,
        plan=plan,
        contributed=sum((c.amount for c in paid), _ZERO),
        contributed_year=sum((c.amount for c in paid if c.day.year == today.year), _ZERO),
        brackets=None if unknown else tuple(brackets),
        next_drop=drop,
    )


def list_plans(repo: HoldingRepository, user_id: uuid.UUID, today: date) -> list[PlanView]:
    views = list_holdings(repo, user_id)
    return [_plan(v, v.pension_plan, today) for v in views if v.pension_plan is not None]


def pgbl_of_year(plans: Sequence[PlanView]) -> Decimal:
    """O que foi pago no ano em PGBL, o único que abate."""
    return sum((p.contributed_year for p in plans if p.plan is PensionPlan.PGBL), _ZERO)


def room_left(
    repo: HoldingRepository, user_id: uuid.UUID, taxable_income: Decimal, today: date
) -> DeductionRoom:
    return deduction_room(taxable_income, pgbl_of_year(list_plans(repo, user_id, today)), today)
