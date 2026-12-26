"""Classe criada pela pessoa ("Renda fixa EUA"), com uma classe-base.

A classe da pessoa separa pesos, metas e posições. A base manda em todo o resto: imposto,
IRPF e proventos usam sempre a base (`value`), e nunca o nome digitado.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field

from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass, classes_for


@dataclass(frozen=True, slots=True)
class CustomClass:
    id: uuid.UUID
    name: str
    currency: Currency
    base: AssetClass

    @property
    def value(self) -> str:
        """O nome da classe-base, como em `AssetClass.value`."""
        return self.base.value


class ClassNotFoundError(DomainError):
    """Classe criada inexistente ou de outra pessoa."""


type ClassKey = AssetClass | CustomClass


@dataclass(frozen=True, slots=True)
class PersonClasses:
    """As escolhas da pessoa: classe-base por ativo e, em alguns, a classe criada por ela."""

    overrides: Mapping[str, str] = field(default_factory=dict)
    custom: Mapping[uuid.UUID, CustomClass] = field(default_factory=dict)
    assigned: Mapping[str, uuid.UUID] = field(default_factory=dict)

    def custom_of(self, ticker: str, currency: Currency) -> CustomClass | None:
        """A classe criada do ativo; de outra moeda, não vale (como a escolha comum)."""
        class_id = self.assigned.get(ticker)
        found = None if class_id is None else self.custom.get(class_id)
        return found if found is not None and found.currency == currency else None

    def require(self, class_id: uuid.UUID, base: AssetClass, currency: Currency) -> CustomClass:
        """A classe criada, se é da pessoa e combina com a classe-base e a moeda pedidas."""
        found = self.mine(class_id)
        if found.currency != currency:
            raise InvalidTransactionError(
                f"A classe {found.name} é de investimentos em outra moeda."
            )
        if found.base != base:
            raise InvalidTransactionError("A classe escolhida não combina com a classe-base dela.")
        return found

    def mine(self, class_id: uuid.UUID) -> CustomClass:
        found = self.custom.get(class_id)
        if found is None:
            raise ClassNotFoundError("Classe não encontrada.")
        return found


def base_of(key: ClassKey) -> AssetClass:
    return key.base if isinstance(key, CustomClass) else key


def class_order(currency: Currency, key: ClassKey) -> tuple[str, int, bool, str, str]:
    """Moeda, ordem da classe-base e, depois dela, as criadas a partir dela, por nome."""
    position = classes_for(currency).index(base_of(key))
    if isinstance(key, CustomClass):
        return (currency.value, position, True, key.name.casefold(), str(key.id))
    return (currency.value, position, False, "", "")
