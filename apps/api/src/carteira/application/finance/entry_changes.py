"""O que mudou em cada lançamento, do mais novo ao mais antigo.

Quem escreve é um gatilho do banco (migração 0107): pega a tela, as regras e a importação. Aqui
só se lê. Vários passos do mesmo pedido viram uma linha por campo, do valor de antes ao de depois,
e o que terminou igual some. Categoria e conta saem pelo nome de hoje; dos textos cifrados (nome,
observação e descrição) só se sabe que mudaram.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from carteira.application.finance.context import Finance, FinanceNotFoundError

MAX_SHOWN: Final = 200
_SEALED = {"description", "title", "note"}
_GONE = "apagada"


@dataclass(frozen=True, slots=True)
class Change:
    changed_at: datetime
    field: str
    before: str | None  # nos textos cifrados, nulo dos dois lados
    after: str | None


def _names(fin: Finance) -> dict[str, dict[str, str]]:
    return {
        "category_id": {str(c.id): c.name for c in fin.repo.categories(fin.user_id)},
        "subcategory_id": {str(s.id): s.name for s in fin.repo.subcategories(fin.user_id)},
        "account_id": {str(a.id): a.name for a in fin.repo.accounts(fin.user_id)},
    }


def entry_changes(fin: Finance, transaction_id: uuid.UUID) -> list[Change]:
    if fin.repo.transaction(fin.user_id, transaction_id) is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    merged: dict[tuple[datetime, str], tuple[str | None, str | None]] = {}
    for row in fin.repo.entry_changes(fin.user_id, transaction_id):
        key = (row.changed_at, row.field)
        before = merged[key][0] if key in merged else row.before
        merged[key] = (before, row.after)
    names = _names(fin)
    found = []
    for (when, field), (before, after) in merged.items():
        if before == after and field not in _SEALED:
            continue
        known = names.get(field)
        old, new = (
            known.get(value, _GONE) if known is not None and value else value
            for value in (before, after)
        )
        found.append(Change(when, field, old, new))
    found.reverse()
    return found[:MAX_SHOWN]
