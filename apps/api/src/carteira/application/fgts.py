"""Saldo do FGTS (ideia K9), informado pela pessoa por empregador e dia.

Fica fora do patrimônio, da reserva e dos objetivos: o dinheiro é da pessoa, mas só sai nos
casos da lei (Lei 8.036/1990, art. 20). O app não calcula rendimento nem multa.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final

from carteira.adapters.persistence.fgts import FgtsRepository
from carteira.adapters.persistence.models import FgtsBalanceRow
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.application.holdings import clean_text, looks_like_account
from carteira.application.limits import require_room
from carteira.domain.errors import DomainError, InvalidTransactionError

MAX_BALANCES: Final = 600
MAX_EMPLOYER: Final = 60


class FgtsNotFoundError(DomainError):
    """Saldo que a pessoa não tem."""


@dataclass(slots=True)
class Fgts:
    repo: FgtsRepository
    ledger: LedgerRepository
    audit: AuditRepository
    user_id: uuid.UUID


def list_balances(ctx: Fgts) -> Sequence[FgtsBalanceRow]:
    return ctx.repo.list_for(ctx.user_id)


def total(rows: Sequence[FgtsBalanceRow]) -> Decimal:
    """Soma do saldo mais novo de cada empregador (as linhas vêm do mais novo ao mais antigo)."""
    latest: dict[str, Decimal] = {}
    for row in rows:
        latest.setdefault(row.employer, row.balance)
    return sum(latest.values(), Decimal("0.00"))


def save_balance(ctx: Fgts, employer: str, on_date: date, balance: Decimal, today: date) -> None:
    """Guarda o saldo do dia; o mesmo empregador no mesmo dia troca o valor."""
    name = clean_text(employer, "Empregador", MAX_EMPLOYER)
    if not name:
        raise InvalidTransactionError("Escreva o nome do empregador.")
    if looks_like_account(name):
        raise InvalidTransactionError("Escreva só o nome, sem número de conta, PIS, CPF ou CNPJ.")
    if on_date > today:
        raise InvalidTransactionError("A data do saldo não pode estar no futuro.")
    ctx.ledger.lock_user(ctx.user_id)
    rows = ctx.repo.list_for(ctx.user_id)
    # O nome já usado vale como está gravado: "acme" não vira outro empregador.
    known = next((r.employer for r in rows if r.employer.casefold() == name.casefold()), name)
    same = next((r for r in rows if r.employer == known and r.on_date == on_date), None)
    if same is not None:
        same.balance = balance
    else:
        require_room(len(rows), 1, MAX_BALANCES)
        ctx.repo.add(
            FgtsBalanceRow(user_id=ctx.user_id, employer=known, on_date=on_date, balance=balance)
        )
    ctx.audit.record(ctx.user_id, "fgts.saved", "saldo do FGTS")


def delete_balance(ctx: Fgts, row_id: uuid.UUID) -> None:
    if not ctx.repo.delete(ctx.user_id, row_id):
        raise FgtsNotFoundError("Saldo não encontrado.")
    ctx.audit.record(ctx.user_id, "fgts.deleted", "saldo do FGTS")
