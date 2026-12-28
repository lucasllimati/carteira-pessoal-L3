"""Divisão de sempre: gastos de uma loja ou de um cartão que chegam já divididos com alguém.

- Vale para o que é importado (arquivo ou banco) depois de criada; no que já está lá, só se a
  pessoa mandar (`apply`), a partir de um dia.
- Nunca mexe no que já foi dividido, ligado a uma devolução, está fora dos totais, é
  transferência, é de outra moeda ou é de mês fechado.
- Sem loja, só cartão de crédito: numa conta, dividiria até o pagamento de contas.
"""

import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import (
    FinanceReceivableRow,
    FinanceSplitRuleRow,
    FinanceTransactionRow,
)
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import DESCRIPTION, Finance, FinanceNotFoundError
from carteira.application.finance.receivables import MAX_RECEIVABLES, MAX_WHO, WHO
from carteira.application.finance.transactions import MIN_PATTERN, currencies
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.categories import OWED_CATEGORY
from carteira.domain.finance.rules import MAX_PATTERN
from carteira.domain.finance.splits import WHOLE, SplitRule, own_part, rule_for
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

SPLIT_WHO = "finance_split_rules.who"
SPLIT_PATTERN = "finance_split_rules.pattern"
MAX_SPLIT_RULES = 100
# Quando lembrar de cobrar: depois da fatura seguinte.
REMIND_AFTER = timedelta(days=30)


@dataclass(frozen=True, slots=True)
class SplitDraft:
    who: str
    pattern: str | None
    account_id: uuid.UUID | None
    own_pct: Decimal


def _rule(fin: Finance, row: FinanceSplitRuleRow) -> SplitRule:
    return SplitRule(
        row.id,
        fin.open(SPLIT_WHO, row.who),
        fin.open(SPLIT_PATTERN, row.pattern) if row.pattern else None,
        row.account_id,
        row.own_pct,
    )


def list_rules(fin: Finance) -> list[SplitRule]:
    return [_rule(fin, row) for row in fin.repo.split_rules(fin.user_id)]


def _pick(fin: Finance, rule_id: uuid.UUID) -> FinanceSplitRuleRow:
    for row in fin.repo.split_rules(fin.user_id):
        if row.id == rule_id:
            return row
    raise FinanceNotFoundError("Divisão não encontrada.")


def _fill(fin: Finance, row: FinanceSplitRuleRow, draft: SplitDraft) -> None:
    who = " ".join(draft.who.split())
    if not who or len(who) > MAX_WHO:
        raise InvalidFinanceInputError(f"Diga com quem divide, até {MAX_WHO} caracteres.")
    if not 0 <= draft.own_pct < WHOLE or draft.own_pct != round(draft.own_pct, 2):
        raise InvalidFinanceInputError("Sua parte: de 0% a menos de 100%, até 2 casas.")
    text = normalize(draft.pattern or "")[:MAX_PATTERN].strip()
    if text and len(text) < MIN_PATTERN:
        raise InvalidFinanceInputError(f"Loja: pelo menos {MIN_PATTERN} caracteres.")
    account = None
    if draft.account_id is not None:
        account = fin.repo.account(fin.user_id, draft.account_id)
        if account is None:
            raise FinanceNotFoundError("Conta não encontrada.")
    if not text and (account is None or account.kind != AccountKind.CREDIT_CARD.value):
        raise InvalidFinanceInputError("Diga a loja ou escolha um cartão de crédito.")
    for other in list_rules(fin):
        if other.id != row.id and (other.pattern, other.account_id) == (
            text or None,
            draft.account_id,
        ):
            raise InvalidFinanceInputError("Já existe uma divisão para esta loja e este cartão.")
    row.who = fin.seal(SPLIT_WHO, who)
    row.pattern = fin.seal(SPLIT_PATTERN, text) if text else None
    row.account_id, row.own_pct = draft.account_id, draft.own_pct


def create_rule(fin: Finance, draft: SplitDraft) -> uuid.UUID:
    fin.repo.lock_user(fin.user_id)
    require_room(len(fin.repo.split_rules(fin.user_id)), 1, MAX_SPLIT_RULES)
    row = FinanceSplitRuleRow(id=uuid.uuid4(), user_id=fin.user_id)
    _fill(fin, row, draft)
    fin.repo.add_split_rule(row)
    fin.audit.record(fin.user_id, "finance.split_rule_created", "divisão de sempre")
    return row.id


def update_rule(fin: Finance, rule_id: uuid.UUID, draft: SplitDraft) -> None:
    fin.repo.lock_user(fin.user_id)
    _fill(fin, _pick(fin, rule_id), draft)
    fin.audit.record(fin.user_id, "finance.split_rule_updated", "divisão de sempre")


def delete_rule(fin: Finance, rule_id: uuid.UUID) -> None:
    """O que ela já dividiu continua dividido."""
    fin.repo.lock_user(fin.user_id)
    fin.repo.delete_split_rule(_pick(fin, rule_id))
    fin.audit.record(fin.user_id, "finance.split_rule_deleted", "divisão de sempre")


def _found(
    fin: Finance, rows: Iterable[FinanceTransactionRow], only: uuid.UUID | None = None
) -> list[tuple[FinanceTransactionRow, SplitRule, Decimal]]:
    """(gasto, regra que vale para ele, a parte da pessoa). `only`: só os desta regra."""
    rules = list_rules(fin)
    if not rules:
        return []
    money = currencies(fin)
    linked = fin.repo.linked_amounts(fin.user_id)
    closed = {YearMonth.from_date(row.month) for row in fin.repo.closed_months(fin.user_id)}
    out = {
        c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral or c.name == OWED_CATEGORY
    }
    found = []
    for row in rows:
        if (
            row.amount >= 0
            or row.own_share is not None
            or row.transfer_id is not None
            or row.id in linked
            or row.category_id in out
            or money[row.account_id] is not Currency.BRL
            or YearMonth.from_date(row.posted_on) in closed
        ):
            continue
        rule = rule_for(rules, normalize(fin.open(DESCRIPTION, row.description)), row.account_id)
        if rule is None or (only is not None and rule.id != only):
            continue
        own = own_part(-row.amount, rule.own_pct)
        if own is not None:
            found.append((row, rule, own))
    return found


def _split(fin: Finance, found: list[tuple[FinanceTransactionRow, SplitRule, Decimal]]) -> None:
    for row, rule, own in found:
        row.own_share = own
        fin.repo.add_receivable(
            FinanceReceivableRow(
                user_id=fin.user_id,
                expense_id=row.id,
                who=fin.seal(WHO, rule.who),
                remind_on=row.posted_on + REMIND_AFTER,
                monthly=False,
            )
        )
    if found:
        fin.audit.record(fin.user_id, "finance.expense_shared", f"{len(found)} gastos divididos")


def split_new(fin: Finance, ids: Collection[uuid.UUID]) -> int:
    """Divide o que acabou de ser importado. Sem lugar em A receber, para: a importação não
    pode falhar por isso."""
    if not ids or not fin.repo.split_rules(fin.user_id):
        return 0
    found = _found(fin, fin.repo.transactions_by_ids(fin.user_id, ids))
    room = max(MAX_RECEIVABLES - len(fin.repo.receivables(fin.user_id)), 0)
    _split(fin, found[:room])
    return min(len(found), room)


def count_existing(fin: Finance, rule_id: uuid.UUID, since: date) -> int:
    _pick(fin, rule_id)
    return len(_found(fin, fin.repo.transactions(fin.user_id, start=since), rule_id))


def apply(fin: Finance, rule_id: uuid.UUID, since: date) -> int:
    """Divide também o que já estava lá desde `since`: tudo ou nada."""
    fin.repo.lock_user(fin.user_id)
    _pick(fin, rule_id)
    found = _found(fin, fin.repo.transactions(fin.user_id, start=since), rule_id)
    require_room(len(fin.repo.receivables(fin.user_id)), len(found), MAX_RECEIVABLES)
    _split(fin, found)
    return len(found)
