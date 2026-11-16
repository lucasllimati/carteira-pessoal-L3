"""Metas de alocação por classe e o plano de aporte (rebalancear só comprando).

Regra do plano: com o aporte, o total da moeda vira `atual + aporte`; a meta de cada
classe é `total x meta%`. O aporte é dividido na proporção do que falta para cada
classe chegar à meta (classes na meta ou acima não recebem nada). Como as metas
somam 100%, o que falta somado é sempre pelo menos o valor do aporte, então a divisão
proporcional nunca passa do aporte. Os centavos são arredondados para baixo e as
sobras distribuídas pelo maior resto, para a soma bater exatamente com o aporte.
"""

from collections.abc import Mapping
from decimal import ROUND_DOWN, Decimal, localcontext

from carteira.domain.errors import CurrencyMismatchError, InvalidTransactionError
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Money
from carteira.domain.portfolio.classes import AssetClass

_HUNDRED = Decimal(100)
_CENT = Decimal("0.01")


def validate_targets(targets: Mapping[AssetClass, Decimal]) -> None:
    """Metas de uma moeda: cada uma entre 0 e 100, com no máximo 2 casas, somando 100."""
    if not targets:
        raise InvalidTransactionError("Defina a meta de pelo menos uma classe.")
    for value in targets.values():
        if not value.is_finite() or value < 0 or value > _HUNDRED:
            raise InvalidTransactionError("Cada meta deve ficar entre 0% e 100%.")
        if value != value.quantize(_CENT):
            raise InvalidTransactionError("Use no máximo duas casas decimais nas metas.")
    if sum(targets.values(), Decimal(0)) != _HUNDRED:
        raise InvalidTransactionError("As metas precisam somar 100%.")


def plan_contribution(
    current: Mapping[AssetClass, Money],
    targets: Mapping[AssetClass, Decimal],
    contribution: Money,
) -> dict[AssetClass, Money]:
    """Quanto do aporte vai para cada classe com meta (ordem das metas preservada)."""
    validate_targets(targets)
    currency = contribution.currency
    if contribution.amount <= 0 or contribution.amount != contribution.amount.quantize(_CENT):
        raise InvalidTransactionError("O aporte deve ser positivo, em centavos.")
    if any(value.currency != currency for value in current.values()):
        raise CurrencyMismatchError("Aporte e carteira precisam estar na mesma moeda.")

    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        total = sum((value.amount for value in current.values()), Decimal(0)) + contribution.amount
        missing = {
            asset_class: max(total * target / _HUNDRED - _held(current, asset_class), Decimal(0))
            for asset_class, target in targets.items()
        }
        missing_total = sum(missing.values(), Decimal(0))
        raw = {
            asset_class: contribution.amount * value / missing_total
            for asset_class, value in missing.items()
        }
        return _to_cents(raw, contribution)


def _held(current: Mapping[AssetClass, Money], asset_class: AssetClass) -> Decimal:
    value = current.get(asset_class)
    return value.amount if value is not None else Decimal(0)


def _to_cents(raw: Mapping[AssetClass, Decimal], contribution: Money) -> dict[AssetClass, Money]:
    floors = {key: value.quantize(_CENT, rounding=ROUND_DOWN) for key, value in raw.items()}
    leftover = int((contribution.amount - sum(floors.values(), Decimal(0))) / _CENT)
    # Maior resto primeiro; quem não recebeu nada (resto zero) fica por último.
    by_remainder = sorted(raw, key=lambda key: (raw[key] - floors[key], raw[key]), reverse=True)
    for key in by_remainder[:leftover]:
        floors[key] += _CENT
    return {key: Money(floors[key], contribution.currency) for key in raw}
