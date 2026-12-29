"""Dividir uma caixinha em várias (ADR 0053): o banco só manda o total por taxa, sem os nomes.

Cada parte nasce como caixinha, com o banco, a taxa e a tributação da original. O que não foi
dividido fica na original, com o histórico; se nada sobrar, ela encerra. Mudar de lugar não é
rendimento: o da original só recebe o que rendeu até hoje. Tudo entra junto ou nada entra.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    HoldingRepository,
    LedgerRepository,
)
from carteira.application.holdings import (
    HoldingDraft,
    HoldingView,
    add_entry,
    create_holding,
    list_holdings,
)
from carteira.application.holdings import HoldingNotFoundError as NotFoundError
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.finance.text import normalize
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind, summarize_holding
from carteira.domain.money import Money
from carteira.domain.portfolio.custom_classes import PersonClasses

MAX_PARTS = 20
_Kind = HoldingEntryKind


@dataclass(frozen=True, slots=True)
class Split:
    total: Decimal  # quanto há na original hoje
    parts: Sequence[tuple[str, Decimal]]  # nome e quanto vai para ela
    on: date


def _checked(split: Split, box: HoldingView, views: Sequence[HoldingView]) -> Decimal:
    """O que sobra na original."""
    if not box.is_box or box.summary.closed:
        raise InvalidTransactionError("Só dá para dividir uma caixinha em aberto.")
    if any(item.entry.entry_date > split.on for item in box.entries):
        raise InvalidTransactionError("Há movimento depois de hoje: confira antes de dividir.")
    if any(amount <= 0 for _, amount in split.parts):
        raise InvalidTransactionError("Cada caixinha precisa de um valor maior que zero.")
    # Também segura o segundo clique: na segunda vez os nomes já existem.
    taken = {normalize(v.name) for v in views if v.is_box and not v.summary.closed}
    for name, _ in split.parts:
        if normalize(name) in taken:
            raise InvalidTransactionError(f"Você já tem uma caixinha “{name.strip()}”.")
        taken.add(normalize(name))
    rest = split.total - sum((amount for _, amount in split.parts), Decimal(0))
    if rest < 0:
        raise InvalidTransactionError("As partes somam mais do que há na caixinha.")
    return rest


def _leaving(split: Split, box: HoldingView, rest: Decimal) -> list[HoldingEntry]:
    """Os movimentos da original. No mesmo dia o resgate vem antes do saldo: se saiu mais do que
    o último saldo gravado, o saldo de hoje entra na véspera, para o rendimento não se perder."""

    def entry(kind: HoldingEntryKind, amount: Decimal, on: date = split.on) -> HoldingEntry:
        return HoldingEntry(on, kind, Money(amount, box.currency))

    if rest == 0:
        return [entry(_Kind.BALANCE, split.total), entry(_Kind.CLOSE, Decimal(0))]
    out = [entry(_Kind.WITHDRAWAL, split.total - rest), entry(_Kind.BALANCE, rest)]
    before = entry(_Kind.BALANCE, split.total, split.on - timedelta(days=1))
    was = box.summary
    earned = was.yield_amount.amount + split.total - was.current_value.amount
    for moves in (out, [before, *out]):
        after = summarize_holding([*(e.entry for e in box.entries), *moves], box.currency)
        if (after.yield_amount.amount, after.current_value.amount) == (earned, rest):
            return moves
    raise InvalidTransactionError("Atualize o saldo desta caixinha antes de dividir.")


def split_box(  # noqa: PLR0917 - repositórios + dados da divisão
    repo: HoldingRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
    split: Split,
    classes: PersonClasses | None = None,
) -> None:
    ledger_repo.lock_user(user_id)
    views = list_holdings(repo, user_id, classes)
    box = next((view for view in views if view.id == holding_id), None)
    if box is None:
        raise NotFoundError("Investimento não encontrado.")
    moves = _leaving(split, box, _checked(split, box, views))
    for move in moves:
        add_entry(repo, ledger_repo, audit, user_id, holding_id, move)
    for name, amount in split.parts:
        draft = HoldingDraft(
            name=name,
            asset_class=box.asset_class,
            currency=box.currency,
            institution=box.institution,
            is_emergency_reserve=box.is_emergency_reserve,
            maturity_date=box.maturity_date,
            rate_label=box.rate_label,
            indexer=box.indexer,
            tax_regime=box.tax_regime,
            custom_class_id=None if box.custom_class is None else box.custom_class.id,
            is_box=True,
        )
        first = HoldingEntry(split.on, _Kind.DEPOSIT, Money(amount, box.currency))
        created = create_holding(repo, ledger_repo, audit, user_id, draft, first, classes)
        # Com o saldo do dia, ela não nasce como "saldo parado".
        balance = HoldingEntry(split.on, _Kind.BALANCE, first.amount)
        add_entry(repo, ledger_repo, audit, user_id, created, balance)
