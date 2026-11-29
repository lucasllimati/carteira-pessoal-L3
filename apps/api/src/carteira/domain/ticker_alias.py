"""Troca de código (de-para), ADR 0013: o mesmo papel passou a negociar com outro código
(TRPL4 → ISAE4, NUBR33 → ROXO34), na proporção de 1 para 1.

- `resolve`: o código de hoje, seguindo cadeias (A → B → C).
- `check_alias`: recusa trocar um código por ele mesmo, trocas que voltariam ao começo
  (ciclo, de qualquer tamanho), cadeias com mais de `MAX_CHAIN` trocas e papéis com mais
  de `MAX_GROUP` códigos, considerando as já registradas. Com isso `resolve` sempre chega
  ao fim da cadeia e o custo de conferir uma linha em todos os códigos fica limitado.
- `equivalents`: todos os códigos do mesmo papel (os antigos e o de hoje).
- `code_groups`: o mesmo, montado uma vez para todos os códigos que têm troca.
Troca com proporção diferente de 1 para 1 não é isto: é um desdobro ou grupamento.
"""

from collections.abc import Mapping

from carteira.domain.errors import DomainError

MAX_CHAIN = 20
MAX_GROUP = 10  # códigos por papel; na vida real são 2 ou 3


class InvalidAliasError(DomainError):
    """Troca de código que não faz sentido (mesmo código, ciclo ou cadeia longa demais)."""


def _walk(aliases: Mapping[str, str], ticker: str) -> list[str]:
    """Os códigos a partir de `ticker` até o fim da cadeia (parando se repetir)."""
    path = [ticker]
    seen = {ticker}
    while (following := aliases.get(path[-1])) is not None and following not in seen:
        path.append(following)
        seen.add(following)
    return path


def resolve(aliases: Mapping[str, str], ticker: str) -> str:
    return _walk(aliases, ticker)[-1]


def _depth_into(aliases: Mapping[str, str], ticker: str) -> int:
    """Quantas trocas, no máximo, levam até `ticker` (a cadeia mais longa que chega nele)."""
    depth = 0
    for code in aliases:
        path = _walk(aliases, code)
        if ticker in path[1:]:
            depth = max(depth, path.index(ticker))
    return depth


def check_alias(aliases: Mapping[str, str], old: str, new: str) -> None:
    if old == new:
        msg = "O código novo precisa ser diferente do antigo."
        raise InvalidAliasError(msg)
    ahead = _walk(aliases, new)
    if old in ahead:
        msg = f"{new} já leva a {old}: essa troca faria um ciclo."
        raise InvalidAliasError(msg)
    if _depth_into(aliases, old) + len(ahead) > MAX_CHAIN:
        msg = f"Cadeia de trocas longa demais (mais de {MAX_CHAIN})."
        raise InvalidAliasError(msg)
    if len(equivalents({**aliases, old: new}, new)) > MAX_GROUP:
        msg = f"No máximo {MAX_GROUP} códigos para o mesmo papel."
        raise InvalidAliasError(msg)


def equivalents(aliases: Mapping[str, str], ticker: str) -> set[str]:
    target = resolve(aliases, ticker)
    return {target} | {code for code in aliases if resolve(aliases, code) == target}


def code_groups(aliases: Mapping[str, str]) -> dict[str, frozenset[str]]:
    """Para cada código que aparece numa troca, todos os códigos do mesmo papel."""
    members: dict[str, set[str]] = {}
    for code in aliases:
        target = resolve(aliases, code)
        members.setdefault(target, {target}).add(code)
    groups: dict[str, frozenset[str]] = {}
    for codes in members.values():
        group = frozenset(codes)
        for code in codes:
            groups[code] = group
    return groups
