"""O extrato da conta da corretora (ADR 0058): organiza cada linha e liga ao provento.

- **Categoria sozinha:** o que o texto diz sem dúvida (provento, reembolso, aluguel de ação) vai
  para Rendimentos com a subcategoria. Compra, venda e dinheiro da própria pessoa vão para
  "Movimento da corretora", fora dos totais, só em conta de corretora. Fica marcado como
  automático: uma regra ou a escolha da pessoa vale mais.
- **Provento:** cada crédito é comparado com os proventos lançados. Lançar o que falta e trocar o
  estimado pelo que caiu depende do OK da pessoa. Um valor real diferente só é mostrado.
"""

import uuid
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.adapters.persistence.repositories import IncomeRepository, LedgerRepository
from carteira.application.finance.accounts import create_category, ensure_categories
from carteira.application.finance.context import DESCRIPTION, Finance, FinanceConflictError
from carteira.application.finance.subcategories import SubcategoryInput, create_subcategory
from carteira.application.finance.transactions import currencies
from carteira.application.income import create_income, identify_reimbursements, list_income
from carteira.application.ticker_aliases import renamed
from carteira.domain.finance.accounts import AccountKind, Institution
from carteira.domain.finance.broker_credits import (
    BrokerCredit,
    CreditKind,
    labels,
    pair,
    read_credit,
)
from carteira.domain.finance.categories import BROKER_CATEGORY, CategoryKind
from carteira.domain.finance.investment_matches import to_broker
from carteira.domain.finance.text import normalize
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money

BACK = timedelta(days=365)
MAX_REGISTER = 300
LATE = timedelta(days=5)  # o crédito pode cair uns dias depois
_BROKERS = {Institution.RICO.value, Institution.XP.value}


class CreditStatus(StrEnum):
    REGISTERED = "registered"
    DIFFERENT = "different"  # lançado com outro valor: a pessoa decide
    ESTIMATED = "estimated"  # o app estimou; o OK põe o valor que caiu
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class CreditView:
    transaction_id: uuid.UUID
    account_id: uuid.UUID
    event: IncomeEvent
    status: CreditStatus
    recorded: Decimal | None  # o valor em Proventos


@dataclass(frozen=True, slots=True)
class Absent:
    """Está em Proventos e não apareceu no extrato."""

    event: IncomeEvent
    estimated: bool


@dataclass(frozen=True, slots=True)
class BrokerCredits:
    credits: list[CreditView]
    absent: list[Absent]
    since: date | None  # desde quando o extrato traz proventos: antes disso nada é cobrado
    loose: int  # linhas reconhecidas e ainda sem categoria


def _read(fin: Finance, row: FinanceTransactionRow) -> BrokerCredit | None:
    return read_credit(normalize(fin.open(DESCRIPTION, row.description)), row.amount)


def _arrangeable(
    fin: Finance, rows: Iterable[FinanceTransactionRow]
) -> list[tuple[FinanceTransactionRow, BrokerCredit]]:
    """Sem categoria, fora de transferência, e só o que o texto diz sem dúvida."""
    brokers = {
        a.id
        for a in fin.repo.accounts(fin.user_id)
        if a.kind != AccountKind.CREDIT_CARD.value
        and (a.institution in _BROKERS or to_broker(normalize(a.name)))
    }
    found = []
    for row in rows:
        if row.category_id is not None or row.transfer_id is not None:
            continue
        credit = _read(fin, row)
        if credit is not None and (
            labels(credit)[0] != BROKER_CATEGORY or row.account_id in brokers
        ):
            found.append((row, credit))
    return found


def _category(fin: Finance, kind: CategoryKind, name: str) -> uuid.UUID:
    for row in fin.repo.categories(fin.user_id):
        if (row.kind, row.name) == (kind.value, name):
            return row.id
    category = create_category(fin, kind, name)
    if name == BROKER_CATEGORY:
        for row in fin.repo.categories(fin.user_id):
            if row.id == category:
                row.is_neutral = True
    return category


def _subcategory(fin: Finance, category: uuid.UUID, name: str) -> uuid.UUID:
    for row in fin.repo.subcategories(fin.user_id):
        if row.category_id == category and normalize(row.name) == normalize(name):
            return row.id
    return create_subcategory(fin, category, SubcategoryInput(name))


def _arrange(fin: Finance, rows: Iterable[FinanceTransactionRow]) -> int:
    found = _arrangeable(fin, rows)
    if not found:
        return 0
    ensure_categories(fin)
    known: dict[tuple[CategoryKind, str, str], tuple[uuid.UUID, uuid.UUID]] = {}
    for row, credit in found:
        kind = CategoryKind.EXPENSE if row.amount < 0 else CategoryKind.INCOME
        name, detail = labels(credit)
        key = (kind, name, detail)
        if key not in known:
            category = _category(fin, kind, name)
            known[key] = category, _subcategory(fin, category, detail)
        row.category_id, row.subcategory_id = known[key]
        row.category_source = "auto"
    return len(found)


def arrange_new(fin: Finance, ids: Collection[uuid.UUID]) -> int:
    """O que acabou de ser importado."""
    return _arrange(fin, fin.repo.transactions_by_ids(fin.user_id, ids)) if ids else 0


def arrange_existing(fin: Finance, today: date) -> int:
    """O que já estava no app e seguia sem categoria, do último ano."""
    fin.repo.lock_user(fin.user_id)
    done = _arrange(fin, fin.repo.transactions(fin.user_id, start=today - BACK))
    if done:
        fin.audit.record(fin.user_id, "finance.broker_arranged", f"{done} lançamentos")
    return done


def _credits(
    fin: Finance, rows: Sequence[FinanceTransactionRow]
) -> list[tuple[uuid.UUID, uuid.UUID, IncomeEvent]]:
    money = currencies(fin)
    found = []
    for row in rows:
        if row.amount <= 0 or money[row.account_id] is not Currency.BRL:
            continue
        credit = _read(fin, row)
        if credit is None or credit.ticker is None:
            continue
        if credit.kind not in {CreditKind.INCOME, CreditKind.REIMBURSEMENT}:
            continue
        event = IncomeEvent(
            row.posted_on,
            credit.ticker,
            credit.income or IncomeKind.OTHER,
            Money(row.amount, Currency.BRL),
            quantity=credit.quantity,
            reimbursement=credit.kind is CreditKind.REIMBURSEMENT,
        )
        found.append((row.id, row.account_id, event))
    return found


def _compare(
    fin: Finance,
    income: IncomeRepository,
    ledger: LedgerRepository,
    rows: Sequence[FinanceTransactionRow],
) -> tuple[list[tuple[CreditView, IncomeEvent | None]], list[Absent]]:
    """Cada crédito com o provento que já está no app, nos códigos de hoje, e os proventos sem
    crédito."""
    read = _credits(fin, rows)
    if not read:
        return [], []
    events = renamed([event for _, _, event in read], ledger.ticker_aliases(fin.user_id))
    named = identify_reimbursements(income, fin.user_id, events)
    received = [(key, event) for (key, _, _), event in zip(read, named, strict=True)]
    saved = [v for v in list_income(income, ledger, fin.user_id) if _brl(v.event)]
    pairs = pair(received, [view.event for view in saved])
    result = []
    for (key, account_id, _), (_, event) in zip(read, received, strict=True):
        match = saved[pairs[key]] if key in pairs else None
        if match is None:
            status = CreditStatus.MISSING
        elif match.origin == "auto":
            status = CreditStatus.ESTIMATED
        elif match.event.amount == event.amount:
            status = CreditStatus.REGISTERED
        else:
            status = CreditStatus.DIFFERENT
        recorded = match.event.amount.amount if match else None
        view = CreditView(key, account_id, event, status, recorded)
        result.append((view, match.event if match else None))
    used = set(pairs.values())
    absent = [
        Absent(view.event, estimated=view.origin == "auto")
        for index, view in enumerate(saved)
        if index not in used
    ]
    return result, absent


def _brl(event: IncomeEvent) -> bool:
    return event.amount.currency is Currency.BRL


def broker_credits(
    fin: Finance, income: IncomeRepository, ledger: LedgerRepository, today: date
) -> BrokerCredits:
    """Os créditos da corretora no último ano, do mais novo para o mais antigo. Só lê."""
    rows = fin.repo.transactions(fin.user_id, start=today - BACK, end=today)
    found, absent = _compare(fin, income, ledger, rows)
    credits_ = [view for view, _ in found]
    since = min((view.event.pay_date for view in credits_), default=None)
    late = [
        item
        for item in absent
        if since is not None and since <= item.event.pay_date <= today - LATE
    ]
    late.sort(key=lambda item: (item.event.pay_date, item.event.ticker), reverse=True)
    return BrokerCredits(credits_, late, since, len(_arrangeable(fin, rows)))


def register(
    fin: Finance,
    income: IncomeRepository,
    ledger: LedgerRepository,
    today: date,
    ids: Sequence[uuid.UUID],
) -> int:
    """Põe em Proventos o que caiu: lança o que falta e troca o estimado pelo real, com a data com
    que ele tinha. A comparação é refeita aqui: o que mudou é recusado."""
    fin.repo.lock_user(fin.user_id)
    rows = fin.repo.transactions(fin.user_id, start=today - BACK, end=today)
    found = {
        view.transaction_id: (view, old) for view, old in _compare(fin, income, ledger, rows)[0]
    }
    wanted = set(ids)
    ready = {CreditStatus.MISSING, CreditStatus.ESTIMATED}
    if any(key not in found or found[key][0].status not in ready for key in wanted):
        raise FinanceConflictError("Um dos créditos mudou. Atualize a tela e confira.")
    # Primeiro os proventos, depois os reembolsos: é por eles que se sabe o tipo do reembolso.
    order = sorted(wanted, key=lambda key: (found[key][0].event.reimbursement, str(key)))
    for key in order:
        view, estimate = found[key]
        event = view.event
        if estimate is not None:
            event = replace(event, pay_date=estimate.pay_date, ex_date=estimate.ex_date)
        create_income(income, ledger, fin.audit, fin.user_id, event)
    for row in rows:
        if row.id in wanted:
            row.reconciled = True
    return len(wanted)
