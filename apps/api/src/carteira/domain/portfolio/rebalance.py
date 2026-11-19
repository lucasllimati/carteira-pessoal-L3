"""Metas de alocação e o plano de aporte (rebalancear só comprando).

Regra do plano: com o aporte, o total vira `atual + aporte`; a meta de cada item é
`total x participação`. O aporte é dividido na proporção do que falta para cada item
chegar à meta (itens na meta ou acima não recebem nada). Como as participações somam
100%, o que falta somado é sempre pelo menos o valor do aporte, então a divisão
proporcional nunca passa do aporte. Os centavos são arredondados para baixo e as
sobras distribuídas pelo maior resto, para a soma bater exatamente com o aporte.

Vale para classes (metas da moeda) e para ativos dentro de uma classe (metas por
ativo). Nos ativos, alguns podem ficar de fora (acima do preço teto): o que faltava
para eles não entra na conta e o aporte vai para os outros; se ninguém elegível
estiver abaixo da meta, o aporte segue os pesos.
"""

from collections.abc import Hashable, Mapping, Set
from decimal import ROUND_DOWN, Decimal, localcontext

from carteira.domain.errors import CurrencyMismatchError, InvalidTransactionError
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Money

_HUNDRED = Decimal(100)
_CENT = Decimal("0.01")


def validate_targets[K: Hashable](targets: Mapping[K, Decimal]) -> None:
    """Metas: cada uma entre 0 e 100, com no máximo 2 casas, somando 100."""
    if not targets:
        raise InvalidTransactionError("Defina a meta de pelo menos um item.")
    for value in targets.values():
        if not value.is_finite() or value < 0 or value > _HUNDRED:
            raise InvalidTransactionError("Cada meta deve ficar entre 0% e 100%.")
        if value != value.quantize(_CENT):
            raise InvalidTransactionError("Use no máximo duas casas decimais nas metas.")
    if sum(targets.values(), Decimal(0)) != _HUNDRED:
        raise InvalidTransactionError("As metas precisam somar 100%.")


def plan_contribution[K: Hashable](
    current: Mapping[K, Money],
    targets: Mapping[K, Decimal],
    contribution: Money,
) -> dict[K, Money]:
    """Quanto do aporte vai para cada item com meta (ordem das metas preservada)."""
    validate_targets(targets)
    _check_contribution(current, contribution)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        shares = {key: target / _HUNDRED for key, target in targets.items()}
    return _plan(current, shares, contribution, set(targets))


def split_by_weights[K: Hashable](
    current: Mapping[K, Money],
    weights: Mapping[K, Decimal],
    contribution: Money,
    *,
    eligible: Set[K],
) -> dict[K, Money]:
    """Divide o aporte entre os itens elegíveis pelo que falta para a participação de
    cada um (pesos em qualquer escala). Sem elegíveis, nada é dividido."""
    _check_contribution(current, contribution)
    if any(not w.is_finite() or w < 0 for w in weights.values()):
        raise InvalidTransactionError("Pesos devem ser números positivos.")
    keys = [key for key in weights if key in eligible]
    if not keys:
        return {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        total_weight = sum(weights.values(), Decimal(0))
        if total_weight <= 0:
            return {}
        shares = {key: weight / total_weight for key, weight in weights.items()}
    return _plan(current, shares, contribution, set(keys))


def _check_contribution[K: Hashable](current: Mapping[K, Money], contribution: Money) -> None:
    if contribution.amount <= 0 or contribution.amount != contribution.amount.quantize(_CENT):
        raise InvalidTransactionError("O aporte deve ser positivo, em centavos.")
    if any(value.currency != contribution.currency for value in current.values()):
        raise CurrencyMismatchError("Aporte e carteira precisam estar na mesma moeda.")


def _plan[K: Hashable](
    current: Mapping[K, Money],
    shares: Mapping[K, Decimal],
    contribution: Money,
    eligible: Set[K],
) -> dict[K, Money]:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        total = sum((value.amount for value in current.values()), Decimal(0)) + contribution.amount
        missing = {
            key: max(total * share - _held(current, key), Decimal(0))
            for key, share in shares.items()
            if key in eligible
        }
        missing_total = sum(missing.values(), Decimal(0))
        basis = missing if missing_total > 0 else {key: shares[key] for key in missing}
        basis_total = sum(basis.values(), Decimal(0))
        if basis_total <= 0:
            basis = dict.fromkeys(missing, Decimal(1))
            basis_total = Decimal(len(basis))
        raw = {key: contribution.amount * value / basis_total for key, value in basis.items()}
        return _to_cents(raw, contribution)


def _held[K: Hashable](current: Mapping[K, Money], key: K) -> Decimal:
    value = current.get(key)
    return value.amount if value is not None else Decimal(0)


def _to_cents[K: Hashable](raw: Mapping[K, Decimal], contribution: Money) -> dict[K, Money]:
    floors = {key: value.quantize(_CENT, rounding=ROUND_DOWN) for key, value in raw.items()}
    leftover = int((contribution.amount - sum(floors.values(), Decimal(0))) / _CENT)
    # Maior resto primeiro; quem não recebeu nada (resto zero) fica por último.
    by_remainder = sorted(raw, key=lambda key: (raw[key] - floors[key], raw[key]), reverse=True)
    for key in by_remainder[:leftover]:
        floors[key] += _CENT
    return {key: Money(floors[key], contribution.currency) for key in raw}
