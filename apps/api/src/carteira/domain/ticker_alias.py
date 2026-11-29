"""Troca de código (de-para), ADR 0013: o mesmo papel passou a negociar com outro código
(TRPL4 → ISAE4, NUBR33 → ROXO34), na proporção de 1 para 1.

- `resolve`: o código de hoje, seguindo cadeias (A → B → C), com teto de passos.
- `check_alias`: recusa trocar um código por ele mesmo e trocas que voltariam ao
  começo (ciclo), considerando as trocas já registradas.
Troca com proporção diferente de 1 para 1 não é isto: é um desdobro ou grupamento.
"""

from collections.abc import Mapping

from carteira.domain.errors import DomainError

_MAX_STEPS = 20


class InvalidAliasError(DomainError):
    """Troca de código que não faz sentido (mesmo código ou ciclo)."""


def resolve(aliases: Mapping[str, str], ticker: str) -> str:
    current = ticker
    for _ in range(_MAX_STEPS):
        following = aliases.get(current)
        if following is None or following == ticker:
            return current
        current = following
    return current


def check_alias(aliases: Mapping[str, str], old: str, new: str) -> None:
    if old == new:
        msg = "O código novo precisa ser diferente do antigo."
        raise InvalidAliasError(msg)
    if resolve(aliases, new) == old:
        msg = f"{new} já leva a {old}: essa troca faria um ciclo."
        raise InvalidAliasError(msg)
