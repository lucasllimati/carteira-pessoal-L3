"""Lembrete num lançamento e as pessoas ligadas a ele.

- **Lembrete:** o que a pessoa quer rever depois (dividir, decidir, acompanhar), com um dia se ela
  quiser. Fica no lançamento até ela dizer que resolveu.
- **Pessoas ligadas:** quem tem a ver com o lançamento. É só uma marca: não divide, não cobra e não
  entra em A receber.

Nada aqui muda saldo, renda nem gasto. O texto e os nomes ficam cifrados.
"""

import json
import uuid
from collections.abc import Sequence
from datetime import date

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import (
    RELATED,
    REMINDER,
    Finance,
    FinanceNotFoundError,
)
from carteira.application.finance.payables import WHO as OWED_TO
from carteira.application.finance.receivables import MAX_WHO
from carteira.application.finance.receivables import WHO as OWED_BY
from carteira.application.finance.transactions import (
    TransactionView,
    currencies,
    related_of,
    view,
)

MAX_REMINDER = 120
MAX_RELATED = 10


def put_reminder(
    fin: Finance, row: FinanceTransactionRow, raw: str | None, day: date | None
) -> None:
    """Vazio tira o lembrete, com o dia dele."""
    text = " ".join((raw or "").split())
    if len(text) > MAX_REMINDER:
        raise InvalidFinanceInputError(f"Lembrete: até {MAX_REMINDER} caracteres.")
    row.reminder = fin.seal(REMINDER, text) if text else None
    row.reminder_on = day if text else None


def clean_names(names: Sequence[str]) -> list[str]:
    """Sem repetir: "ana" e "Ana" são a mesma pessoa, com a grafia de quem veio antes."""
    found: dict[str, str] = {}
    for raw in names:
        name = " ".join(raw.split())
        if len(name) > MAX_WHO:
            raise InvalidFinanceInputError(f"Nome: até {MAX_WHO} caracteres.")
        if name:
            found.setdefault(name.casefold(), name)
    if len(found) > MAX_RELATED:
        raise InvalidFinanceInputError(f"Até {MAX_RELATED} pessoas por lançamento.")
    return list(found.values())


def put_related(fin: Finance, row: FinanceTransactionRow, names: Sequence[str]) -> None:
    cleaned = clean_names(names)
    row.related = fin.seal(RELATED, json.dumps(cleaned, ensure_ascii=False)) if cleaned else None


def set_reminder(
    fin: Finance, transaction_id: uuid.UUID, text: str | None, day: date | None
) -> None:
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    put_reminder(fin, row, text, day)
    # Sem o texto: a atividade só registra que mudou.
    fin.audit.record(fin.user_id, "finance.entry_reminder", "lembrete de um lançamento")


def reminders(fin: Finance) -> list[TransactionView]:
    """De qualquer mês: primeiro os que têm dia, do mais antigo ao mais novo; depois os sem dia."""
    money = currencies(fin)
    rows = sorted(
        fin.repo.entries_to_remember(fin.user_id),
        key=lambda r: (r.reminder_on is None, r.reminder_on or r.posted_on),
    )
    return [view(fin, row, money[row.account_id]) for row in rows]


def known_names(fin: Finance) -> list[str]:
    """Os nomes que a pessoa já usou, para não digitar de novo."""
    names = [
        *(
            name
            for row in fin.repo.entries_with_people(fin.user_id)
            for name in related_of(fin, row)
        ),
        *(fin.open(OWED_BY, r.who) for r in fin.repo.receivables(fin.user_id)),
        *(fin.open(OWED_TO, p.who) for p in fin.repo.payables(fin.user_id)),
    ]
    found: dict[str, str] = {}
    for name in names:
        found.setdefault(name.casefold(), name)
    return sorted(found.values(), key=str.casefold)
