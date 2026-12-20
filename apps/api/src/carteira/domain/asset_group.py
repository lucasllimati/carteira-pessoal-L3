"""Códigos agrupados (ADR 0029): direitos e recibos de subscrição contam com o ativo
principal nos totais de proventos (HGLG13 → HGLG11), sem virar o mesmo código.

É diferente da troca de código (ADR 0013): a troca junta tudo como se fosse um papel só,
inclusive posição, preço médio e IR. O agrupamento só soma os proventos na visão; cada
código continua separado no extrato, no detalhe e no IRPF.

- `code_parts` (raiz e final) e `rights_target` (o código que o direito vira pelo
  final), usados também pela posição de direitos (ADR 0030).
- `is_rights_code`: código de direito (1 e 2 nas ações, 12 nos FIIs) ou recibo de
  subscrição (9 e 10 nas ações, 13 a 15 nos FIIs), pelo final do código B3.
- `parents`: para cada código que se junta a outro, o principal. Automático pela raiz
  (os quatro primeiros caracteres): o final esperado (1 e 9 → 3, 2 e 10 → 4, 12 a 15 →
  11) ou, sem ele, o único código da mesma raiz que não é direito. A escolha da pessoa
  (`manual`) vence; código apontando para si mesmo = fica separado.
- `check_group`: recusa código vazio, cadeias feitas à mão (agrupar com quem já está
  agrupado, ou agrupar quem já tem outros agrupados nele) e o ciclo com o automático
  (agrupar o principal com o próprio direito).
- `grouped`: os mesmos proventos com o código do principal.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace

from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent

MAX_GROUPS = 200
MAX_DEPTH = 5
_B3_CODE = re.compile(r"([A-Z]{3}[A-Z0-9])(\d{1,2})")
# Final do direito ou recibo → final do papel que ele vira.
_RIGHTS_TARGET = {
    "1": "3",
    "9": "3",
    "2": "4",
    "10": "4",
    "12": "11",
    "13": "11",
    "14": "11",
    "15": "11",
}


class InvalidGroupError(DomainError):
    """Agrupamento que não faz sentido (código vazio ou cadeia)."""


def _split(code: str) -> tuple[str, str] | None:
    match = _B3_CODE.fullmatch(code)
    return (match.group(1), match.group(2)) if match else None


def code_parts(code: str) -> tuple[str, str] | None:
    """(raiz, final) de um código B3 ("HGLG13" → ("HGLG", "13")); None se não for."""
    return _split(code)


def rights_target(code: str) -> str | None:
    """O código que o direito ou recibo vira pelo final (HGLG13 → HGLG11), ou None."""
    parts = _split(code)
    if parts is None or parts[1] not in _RIGHTS_TARGET:
        return None
    return parts[0] + _RIGHTS_TARGET[parts[1]]


def is_rights_code(code: str) -> bool:
    parts = _split(code)
    return parts is not None and parts[1] in _RIGHTS_TARGET


def _automatic(code: str, codes: set[str]) -> str | None:
    parts = _split(code)
    if parts is None or parts[1] not in _RIGHTS_TARGET:
        return None
    root, suffix = parts
    expected = root + _RIGHTS_TARGET[suffix]
    if expected in codes:
        return expected
    same_root = [
        other
        for other in codes
        if other != code and (found := _split(other)) and found[0] == root
        if not is_rights_code(other)
    ]
    return same_root[0] if len(same_root) == 1 else None


def parents(codes: Iterable[str], manual: Mapping[str, str]) -> dict[str, str]:
    """Código → principal, só dos códigos que se juntam a outro."""
    known = set(codes)
    direct: dict[str, str] = {}
    for code in known:
        chosen = manual.get(code)
        target = chosen if chosen is not None else _automatic(code, known)
        if target is not None and target != code:
            direct[code] = target
    return {code: _top(direct, code) for code in direct}


def _top(direct: Mapping[str, str], code: str) -> str:
    """O fim da cadeia (à mão + automático), parando em ciclo ou em `MAX_DEPTH`."""
    current, seen = direct[code], {code}
    for _ in range(MAX_DEPTH):
        following = direct.get(current)
        if following is None or following in seen:
            break
        seen.add(current)
        current = following
    return current


def check_group(
    manual: Mapping[str, str],
    code: str,
    parent: str,
    current: Mapping[str, str] | None = None,
) -> None:
    """`current`: o que vale hoje (`parents`, automático incluído)."""
    if not code or not parent:
        raise InvalidGroupError("Informe os dois códigos.")
    if parent == code:
        return  # deixar separado
    if (current or {}).get(parent) == code:
        msg = f"{parent} já conta com {code}: não dá para agrupar {code} com {parent}."
        raise InvalidGroupError(msg)
    above = manual.get(parent)
    if above is not None and above != parent:
        msg = f"{parent} já está agrupado com {above}: agrupe com {above}."
        raise InvalidGroupError(msg)
    below = sorted(other for other, target in manual.items() if target == code and other != code)
    if below:
        msg = f"{', '.join(below)} está agrupado com {code}: desfaça antes."
        raise InvalidGroupError(msg)


def grouped(events: Sequence[IncomeEvent], mapping: Mapping[str, str]) -> list[IncomeEvent]:
    if not mapping:
        return list(events)
    return [
        replace(event, ticker=mapping[event.ticker]) if event.ticker in mapping else event
        for event in events
    ]
