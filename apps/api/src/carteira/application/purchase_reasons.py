"""Por que comprei (ideia H10): o motivo de cada compra e o dia de reler, seis meses depois.

Reler é conferir se o motivo ainda vale; "Já reli" marca de novo para dali a seis meses. O
texto segue as regras da anotação do ativo: sem número de conta, cartão ou CPF, e a auditoria
não o leva.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from carteira.adapters.persistence.models import PurchaseReasonRow
from carteira.adapters.persistence.reasons import PurchaseReasonRepository
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.application.allocation import AssetNotFoundError
from carteira.application.asset_profiles import clean_notes
from carteira.application.holdings import looks_like_account
from carteira.application.limits import require_room
from carteira.domain.errors import DomainError
from carteira.domain.finance.cards import add_months
from carteira.domain.ledger import normalize_ticker
from carteira.domain.portfolio.profile import InvalidProfileError

MAX_REASON = 500
MAX_REASONS = 1000
REREAD_MONTHS = 6


class ReasonNotFoundError(DomainError):
    """Motivo que a pessoa não tem."""


@dataclass(slots=True)
class Reasons:
    repo: PurchaseReasonRepository
    ledger: LedgerRepository
    audit: AuditRepository
    user_id: uuid.UUID


def list_reasons(ctx: Reasons) -> Sequence[PurchaseReasonRow]:
    return ctx.repo.list_for(ctx.user_id)


def add_reason(
    ctx: Reasons, ticker: str, bought_on: date, reason: str, today: date
) -> PurchaseReasonRow:
    code = normalize_ticker(ticker)
    text = clean_notes(reason)
    if text is None or len(text) > MAX_REASON:
        raise InvalidProfileError(f"Escreva o motivo em até {MAX_REASON} caracteres.")
    if looks_like_account(text.replace("_", " ")):
        raise InvalidProfileError("Não use número de conta, cartão ou CPF no motivo.")
    if bought_on > today:
        raise InvalidProfileError("A data da compra não pode estar no futuro.")
    ctx.ledger.lock_user(ctx.user_id)  # pedidos em paralelo não passam do teto
    if ctx.ledger.currency_of(ctx.user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    require_room(ctx.repo.count(ctx.user_id), 1, MAX_REASONS)
    row = PurchaseReasonRow(
        user_id=ctx.user_id,
        ticker=code,
        bought_on=bought_on,
        reason=text,
        # Conta da compra; numa compra antiga, de hoje: o lembrete não nasce vencido.
        reread_on=max(add_months(bought_on, REREAD_MONTHS), add_months(today, 1)),
    )
    ctx.repo.add(row)
    ctx.audit.record(ctx.user_id, "asset.reason_added", f"{code}: motivo da compra")
    return row


def _row(ctx: Reasons, reason_id: uuid.UUID) -> PurchaseReasonRow:
    row = ctx.repo.get(ctx.user_id, reason_id)
    if row is None:
        raise ReasonNotFoundError("Motivo não encontrado.")
    return row


def mark_reread(ctx: Reasons, reason_id: uuid.UUID, today: date) -> PurchaseReasonRow:
    row = _row(ctx, reason_id)
    row.reread_on = add_months(today, REREAD_MONTHS)
    ctx.audit.record(ctx.user_id, "asset.reason_reread", f"{row.ticker}: motivo da compra")
    return row


def delete_reason(ctx: Reasons, reason_id: uuid.UUID) -> None:
    row = _row(ctx, reason_id)
    code = row.ticker
    ctx.repo.delete(row)
    ctx.audit.record(ctx.user_id, "asset.reason_deleted", f"{code}: motivo da compra")
