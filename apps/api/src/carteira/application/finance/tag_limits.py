"""Teto por etiqueta (ideia K8): quanto a pessoa quer gastar numa viagem ou numa obra.

O período é opcional: sem começo ou fim, conta tudo o que tem a etiqueta daquele lado. Só
gastos em reais entram, e o que voltou com a mesma etiqueta (estorno) abate. Uma etiqueta tem
um teto só; maiúsculas não diferenciam. Dos gastos divididos conta a parte da pessoa, e quem ainda
deve aparece junto (`owed`).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final

from carteira.adapters.persistence.models import FinanceTagLimitRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import Finance, FinanceNotFoundError
from carteira.application.finance.receivables import ReceivableView, list_receivables
from carteira.application.finance.tags import clean_tags
from carteira.application.finance.transactions import currencies
from carteira.application.limits import require_room
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

MAX_LIMITS: Final = 50
_ZERO = Decimal("0.00")


@dataclass(frozen=True, slots=True)
class Owed:
    who: str | None
    amount: Decimal


@dataclass(frozen=True, slots=True)
class TagLimitView:
    id: uuid.UUID
    tag: str
    amount: Decimal
    starts_on: date | None
    ends_on: date | None
    spent: Decimal
    owed: list[Owed]  # o que os outros ainda devem destes gastos

    @property
    def left(self) -> Decimal:
        """Negativo quando passou do teto."""
        return self.amount - self.spent


def _owed(open_items: Sequence[ReceivableView], row: FinanceTagLimitRow) -> list[Owed]:
    """Quem ainda deve dos gastos da etiqueta no período; sem nome, o que ninguém assumiu."""
    totals: dict[str, Owed] = {}
    for item in open_items:
        expense = item.expense
        if expense is None or item.currency is not Currency.BRL:
            continue
        if row.tag.casefold() not in {tag.casefold() for tag in expense.tags}:
            continue
        if not (row.starts_on or date.min) <= expense.posted_on <= (row.ends_on or date.max):
            continue
        key = normalize(item.who or "")
        before = totals.get(key)
        totals[key] = Owed(
            before.who if before else item.who, item.amount + (before.amount if before else _ZERO)
        )
    return sorted(totals.values(), key=lambda one: (-one.amount, one.who or ""))


def list_limits(fin: Finance, today: date) -> list[TagLimitView]:
    rows = fin.repo.tag_limits(fin.user_id)
    if not rows:
        return []
    money = currencies(fin)
    waiting = list_receivables(fin, today).open
    first = min((row.starts_on or date.min for row in rows), default=date.min)
    last = max((row.ends_on or date.max for row in rows), default=date.max)
    used = [
        (day, amount, {tag.casefold() for tag in tags})
        for day, account_id, amount, tags in fin.repo.tagged_days(
            fin.user_id, start=first, end=last
        )
        if money[account_id] is Currency.BRL
    ]
    return [
        TagLimitView(
            id=row.id,
            tag=row.tag,
            amount=row.amount,
            starts_on=row.starts_on,
            ends_on=row.ends_on,
            owed=_owed(waiting, row),
            spent=max(
                _ZERO,
                -sum(
                    (
                        amount
                        for day, amount, tags in used
                        if row.tag.casefold() in tags
                        and (row.starts_on or date.min) <= day <= (row.ends_on or date.max)
                    ),
                    _ZERO,
                ),
            ),
        )
        for row in rows
    ]


def save_limit(
    fin: Finance, tag: str, amount: Decimal, starts_on: date | None, ends_on: date | None
) -> None:
    """Cria ou troca o teto da etiqueta."""
    name = clean_tags([tag])[0]
    if starts_on is not None and ends_on is not None and starts_on > ends_on:
        raise InvalidFinanceInputError("O fim não pode ser antes do começo.")
    fin.repo.lock_user(fin.user_id)
    rows = fin.repo.tag_limits(fin.user_id)
    row = next((r for r in rows if r.tag.casefold() == name.casefold()), None)
    if row is None:
        require_room(len(rows), 1, MAX_LIMITS)
        fin.repo.add_tag_limit(
            FinanceTagLimitRow(
                user_id=fin.user_id, tag=name, amount=amount, starts_on=starts_on, ends_on=ends_on
            )
        )
    else:
        row.amount, row.starts_on, row.ends_on = amount, starts_on, ends_on
    fin.audit.record(fin.user_id, "finance.tag_limit_saved", "teto de etiqueta")


def delete_limit(fin: Finance, limit_id: uuid.UUID) -> None:
    if not fin.repo.delete_tag_limit(fin.user_id, limit_id):
        raise FinanceNotFoundError("Teto não encontrado.")
    fin.audit.record(fin.user_id, "finance.tag_limit_deleted", "teto de etiqueta")
