"""Plural em português para os textos que a pessoa lê (auditoria, notas de importação).

Nunca "lançamento(s)": o zero e o plural levam a forma do plural, só o 1 fica no singular
(mesma regra de `apps/web/src/lib/plural.ts`).
"""


def pick(n: int, singular: str, plural: str) -> str:
    """A forma certa para o número: verbos e adjetivos que concordam com ele."""
    return singular if n == 1 else plural


def count(n: int, singular: str, plural: str | None = None) -> str:
    """O número com a palavra: "1 lançamento", "3 lançamentos" (padrão: + "s")."""
    return f"{n} {pick(n, singular, plural if plural is not None else singular + 's')}"
