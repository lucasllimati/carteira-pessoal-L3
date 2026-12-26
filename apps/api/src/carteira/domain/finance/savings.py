"""Dinheiro guardado e resgatado (caixinha, cofrinho, porquinho, RDB automático).

Guardar e tirar é o mesmo dinheiro mudando de lugar: não é gasto nem receita. O extrato da
conta mostra só o lado dela (sai para a caixinha, volta da caixinha), então não há par para
ligar como transferência; quem reconhece é o texto do lançamento.

Os textos são os que os bancos usam no extrato, já normalizados (`text.normalize`). O que o
banco escreve de outro jeito a pessoa informa. Nada muda sem ela confirmar.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from carteira.domain.finance.rules import strip_numbers

STORED_CATEGORY = "Guardado na caixinha"
TAKEN_CATEGORY = "Retirado da caixinha"

type Side = Literal["out", "in"]


@dataclass(frozen=True, slots=True)
class BoxText:
    """Um texto do extrato e o lado em que ele aparece (`None`: nos dois)."""

    pattern: str
    side: Side | None = None


# A ordem decide quando dois casam: do mais específico para o mais geral.
BOX_TEXTS: tuple[BoxText, ...] = (
    BoxText("APLICACAO RDB", "out"),
    BoxText("RESGATE RDB", "in"),
    BoxText("RESGATE DE RDB", "in"),
    BoxText("DINHEIRO GUARDADO"),
    BoxText("DINHEIRO RESERVADO"),
    BoxText("DINHEIRO RESGATADO", "in"),
    BoxText("DINHEIRO RETIRADO"),
    BoxText("CAIXINHA"),
    BoxText("COFRINHO"),
    BoxText("PORQUINHO"),
)


def matches(box: BoxText, text: str, amount: Decimal) -> bool:
    """`text` já normalizado; os números que mudam no meio do texto não atrapalham."""
    if (box.side == "out" and amount > 0) or (box.side == "in" and amount < 0):
        return False
    return box.pattern in text or box.pattern in strip_numbers(text)


def find_box(texts: tuple[BoxText, ...], text: str, amount: Decimal) -> BoxText | None:
    return next((box for box in texts if matches(box, text, amount)), None)


def box_text(pattern: str) -> BoxText:
    """O texto conhecido, com o lado dele; o que a pessoa escreveu vale para os dois."""
    return next((box for box in BOX_TEXTS if box.pattern == pattern), BoxText(pattern))
