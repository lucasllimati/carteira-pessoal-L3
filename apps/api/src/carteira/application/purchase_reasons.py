"""Diário de decisões (nasceu como "Por que comprei", H10): o motivo de comprar, vender ou
manter, o que faria sair e o dia de reler, seis meses depois. Uma decisão pode esperar alguns
dias antes de valer; no fim, a pessoa diz se fez ou desistiu (ADR 0059).

Reler é conferir se o motivo ainda vale; "Já reli" marca de novo para dali a seis meses. O
texto segue as regras da anotação do ativo: sem número de conta, cartão ou CPF, e a auditoria
não o leva.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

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
MAX_EXIT_RULE = 300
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


@dataclass(frozen=True, slots=True)
class NewDecision:
    ticker: str
    bought_on: date
    reason: str
    action: str = "buy"
    exit_rule: str | None = None
    # Dias de espera antes de agir; `None` = já foi feito.
    wait_days: int | None = None


def _text(raw: str | None, limit: int, field: str) -> str | None:
    text = clean_notes(raw)
    if text is None:
        return None
    if len(text) > limit:
        raise InvalidProfileError(f"Escreva {field} em até {limit} caracteres.")
    if looks_like_account(text.replace("_", " ")):
        raise InvalidProfileError(f"Não use número de conta, cartão ou CPF: confira {field}.")
    return text


def add_reason(ctx: Reasons, new: NewDecision, today: date) -> PurchaseReasonRow:
    code = normalize_ticker(new.ticker)
    text = _text(new.reason, MAX_REASON, "o motivo")
    if text is None:
        raise InvalidProfileError(f"Escreva o motivo em até {MAX_REASON} caracteres.")
    if new.bought_on > today:
        raise InvalidProfileError("A data não pode estar no futuro.")
    exit_rule = _text(new.exit_rule, MAX_EXIT_RULE, "o que faria você vender")
    ctx.ledger.lock_user(ctx.user_id)  # pedidos em paralelo não passam do teto
    waiting = new.wait_days is not None
    # Uma compra que ainda está em espera pode ser de um ativo que a pessoa não tem.
    if not (waiting and new.action == "buy") and ctx.ledger.currency_of(ctx.user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    require_room(ctx.repo.count(ctx.user_id), 1, MAX_REASONS)
    until = None if new.wait_days is None else today + timedelta(days=new.wait_days)
    row = PurchaseReasonRow(
        user_id=ctx.user_id,
        ticker=code,
        action=new.action,
        state="waiting" if waiting else "done",
        wait_until=until,
        bought_on=today if waiting else new.bought_on,
        reason=text,
        exit_rule=exit_rule,
        # Em espera, o lembrete é o fim dela. Senão conta da compra; numa compra antiga, de
        # hoje: o lembrete não nasce vencido.
        reread_on=until or max(add_months(new.bought_on, REREAD_MONTHS), add_months(today, 1)),
    )
    ctx.repo.add(row)
    ctx.audit.record(ctx.user_id, "asset.reason_added", f"{code}: diário de decisões")
    return row


def _row(ctx: Reasons, reason_id: uuid.UUID) -> PurchaseReasonRow:
    row = ctx.repo.get(ctx.user_id, reason_id)
    if row is None:
        raise ReasonNotFoundError("Motivo não encontrado.")
    return row


def decide(ctx: Reasons, reason_id: uuid.UUID, *, done: bool, today: date) -> PurchaseReasonRow:
    """Fim da espera: fez ou desistiu. O dia fica guardado; dali a seis meses, rever."""
    ctx.ledger.lock_user(ctx.user_id)
    row = _row(ctx, reason_id)
    if row.state != "waiting":
        raise InvalidProfileError("Esta decisão já foi tomada.")
    row.state = "done" if done else "dropped"
    row.bought_on = today
    row.reread_on = add_months(today, REREAD_MONTHS)
    ctx.audit.record(ctx.user_id, "asset.reason_decided", f"{row.ticker}: {row.state}")
    return row


def review(
    ctx: Reasons, reason_id: uuid.UUID, verdict: str, lesson: str | None, today: date
) -> PurchaseReasonRow:
    """Como a decisão se saiu, e o que ela ensinou. Conta como releitura."""
    row = _row(ctx, reason_id)
    if row.state == "waiting":
        raise InvalidProfileError("Decida primeiro se vai fazer ou desistir.")
    row.lesson = _text(lesson, MAX_REASON, "o que você aprendeu")
    row.verdict, row.reviewed_on = verdict, today
    row.reread_on = add_months(today, REREAD_MONTHS)
    ctx.audit.record(ctx.user_id, "asset.reason_reviewed", f"{row.ticker}: diário de decisões")
    return row


def mark_reread(ctx: Reasons, reason_id: uuid.UUID, today: date) -> PurchaseReasonRow:
    row = _row(ctx, reason_id)
    if row.state == "waiting":
        raise InvalidProfileError("Decida primeiro se vai fazer ou desistir.")
    row.reread_on = add_months(today, REREAD_MONTHS)
    ctx.audit.record(ctx.user_id, "asset.reason_reread", f"{row.ticker}: motivo da compra")
    return row


def delete_reason(ctx: Reasons, reason_id: uuid.UUID) -> None:
    row = _row(ctx, reason_id)
    code = row.ticker
    ctx.repo.delete(row)
    ctx.audit.record(ctx.user_id, "asset.reason_deleted", f"{code}: motivo da compra")
