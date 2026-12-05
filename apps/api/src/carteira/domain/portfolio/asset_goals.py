"""Metas por ativo, por quantidade ou por valor, em etapas.

Cada ativo tem um tipo de meta e de 1 a 10 etapas crescentes (ex.: 5 mil, 10 mil e
20 mil). A etapa que vale é a primeira ainda não alcançada: quando a pessoa chega nela,
a seguinte passa a valer sozinha. Nada do progresso é gravado: vem da quantidade do
ledger e do preço de hoje.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum

from carteira.domain.errors import DomainError
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Money

MAX_STEPS = 10
_MAX_TARGET = Decimal(10) ** 15
_CENT = Decimal("0.01")
_HUNDRED = Decimal(100)


class GoalKind(StrEnum):
    QUANTITY = "quantity"
    VALUE = "value"


_PRECISION = {GoalKind.QUANTITY: Decimal("1E-10"), GoalKind.VALUE: _CENT}
_PRECISION_TEXT = {GoalKind.QUANTITY: "10", GoalKind.VALUE: "2"}


class InvalidGoalError(DomainError):
    """Meta por ativo com etapas fora do aceito."""


@dataclass(frozen=True, slots=True)
class GoalStep:
    target: Decimal
    reached: bool


@dataclass(frozen=True, slots=True)
class GoalProgress:
    """Onde a pessoa está em relação à etapa que vale. `current`, `active` e `missing`
    ficam na unidade da meta (quantidade ou dinheiro); `None` quando não há como saber."""

    kind: GoalKind
    steps: tuple[GoalStep, ...]
    current: Decimal | None
    active: Decimal | None
    progress_pct: Decimal | None
    missing: Decimal | None
    missing_quantity: Decimal | None
    missing_cost: Money | None
    done: bool


def validate_steps(kind: GoalKind, steps: Sequence[Decimal]) -> tuple[Decimal, ...]:
    if not 1 <= len(steps) <= MAX_STEPS:
        raise InvalidGoalError(f"A meta tem de 1 a {MAX_STEPS} etapas.")
    precision = _PRECISION[kind]
    previous = Decimal(0)
    for step in steps:
        if not step.is_finite() or not 0 < step < _MAX_TARGET:
            raise InvalidGoalError("Cada etapa precisa ser um número maior que zero.")
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            exact = step == step.quantize(precision)
        if not exact:
            raise InvalidGoalError(f"Use no máximo {_PRECISION_TEXT[kind]} casas decimais.")
        if step <= previous:
            raise InvalidGoalError("As etapas precisam estar em ordem, cada uma maior.")
        previous = step
    return tuple(steps)


def goal_progress(
    kind: GoalKind,
    steps: Sequence[Decimal],
    *,
    quantity: Decimal,
    value: Money | None,
    price: Money | None,
) -> GoalProgress:
    """`value` é quanto a posição vale (mercado ou valor aplicado); `price`, o de uma
    unidade. Ativo que a pessoa não tem mais vale zero mesmo sem preço."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        current = _current(kind, quantity, value)
        marked = tuple(
            GoalStep(step, current is not None and current >= step) for step in sorted(steps)
        )
        unknown = GoalProgress(
            kind=kind,
            steps=marked,
            current=current,
            active=None,
            progress_pct=None,
            missing=None,
            missing_quantity=None,
            missing_cost=None,
            done=False,
        )
        if current is None:
            return unknown
        active = next((step.target for step in marked if not step.reached), None)
        if active is None:
            zero = None if price is None else Money.zero(price.currency)
            return replace(
                unknown,
                progress_pct=_HUNDRED,
                missing=Decimal(0),
                missing_quantity=Decimal(0),
                missing_cost=zero,
                done=True,
            )
        missing = active - current
        units, cost = _missing_units(kind, missing, price)
        return replace(
            unknown,
            active=active,
            progress_pct=current / active * _HUNDRED,
            missing=missing,
            missing_quantity=units,
            missing_cost=cost,
        )


def _current(kind: GoalKind, quantity: Decimal, value: Money | None) -> Decimal | None:
    if kind is GoalKind.QUANTITY:
        return quantity
    if value is not None:
        # Ao centavo, como aparece na tela: "faltam R$ 0,00" seria uma meta alcançada.
        return value.amount.quantize(_CENT, rounding=ROUND_HALF_EVEN)
    return Decimal(0) if quantity == 0 else None


def _missing_units(
    kind: GoalKind, missing: Decimal, price: Money | None
) -> tuple[Decimal | None, Money | None]:
    """(Unidades que faltam, quanto custam). Na meta por valor, unidades inteiras."""
    if kind is GoalKind.QUANTITY:
        return missing, None if price is None else price * missing
    if price is None or price.amount <= 0:
        return None, None
    units = (missing / price.amount).to_integral_value(rounding=ROUND_CEILING)
    return units, Money(missing, price.currency)
