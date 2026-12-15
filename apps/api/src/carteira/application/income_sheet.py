"""Aba "Proventos" da planilha da carteira: comparar e gravar (ADR 0024).

- Vão os proventos lançados à mão e os do extrato. O estimado (`auto`) fica de fora: ele se
  refaz sozinho e não se edita.
- O de por cota (ADR 0023) é comparado pelo valor por cota: o total acompanha a posição,
  então mudar só as cotas na primeira aba não aparece como mudança de provento. Os totais
  saem na gravação, depois das compras e vendas do mesmo arquivo.
"""

import uuid
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal

from carteira.adapters.connectors.portfolio_sheet.income import SheetIncome, typed_income
from carteira.adapters.connectors.portfolio_sheet.tab import SheetTab
from carteira.adapters.persistence.models import IncomeEventRow
from carteira.adapters.persistence.repositories import (
    IncomeRepository,
    LedgerRepository,
    to_income_event,
)
from carteira.application.dedupe import free_keys, income_fields
from carteira.application.income import change_rows
from carteira.application.limits import (
    MAX_IMPORT_EXCLUSIONS_PER_USER,
    MAX_INCOME_PER_USER,
    ValueOutOfRangeError,
    check_income_ranges,
    check_typed_income,
    require_room,
)
from carteira.application.revalidate import ledger_of_tickers
from carteira.application.sheet_matching import (
    Key,
    SheetChange,
    TabPlan,
    TabRules,
    excel_round,
    keep_if_same,
    plan_tab,
)
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent, per_share_amount
from carteira.domain.portfolio.position import quantities_at
from carteira.domain.ticker_alias import resolve

type IncomeChange = SheetChange[SheetIncome, IncomeEventRow]
type IncomePlan = TabPlan[SheetIncome, IncomeEventRow]


def _same(saved: Decimal | None, typed: Decimal | None) -> Decimal | None:
    return typed if saved is None or typed is None else keep_if_same(saved, typed)


def _align(saved: SheetIncome, typed: SheetIncome) -> SheetIncome:
    return replace(
        typed,
        per_share=_same(saved.per_share, typed.per_share),
        amount=_same(saved.amount, typed.amount),
        quantity=_same(saved.quantity, typed.quantity),
    )


def _natural(income: SheetIncome) -> Key:
    return (income.pay_date, income.ticker, income.kind, income.currency)


def _rounded(income: SheetIncome) -> Key:
    numbers = (income.per_share, income.amount, income.quantity)
    return (
        *_natural(income),
        income.ex_date,
        *(None if number is None else excel_round(number) for number in numbers),
    )


def _refuse(row: IncomeEventRow, income: SheetIncome) -> str | None:
    if row.import_id is not None and income.per_share is not None:
        return "Provento do extrato fica com o valor recebido: deixe valor_por_cota vazio."
    return None


_RULES = TabRules[SheetIncome, IncomeEventRow](
    natural=_natural, rounded=_rounded, align=_align, refuse=_refuse, prefix="i"
)


def saved_income(repo: IncomeRepository, user_id: uuid.UUID) -> list[IncomeEventRow]:
    """Os que vão na planilha, do pagamento mais antigo ao mais novo."""
    return [row for row in reversed(repo.list_rows(user_id)) if row.origin != "auto"]


def plan_income(
    ledger: LedgerRepository, user_id: uuid.UUID, tab: SheetTab[SheetIncome]
) -> IncomePlan:
    mapping = ledger.ticker_aliases(user_id)
    good = []
    for line in tab.rows:
        income = line.value
        try:
            check_typed_income(income.per_share, income.quantity, income.amount)
        except ValueOutOfRangeError as exc:
            tab.add_error(line.line, str(exc))
            continue
        code = resolve(mapping, income.ticker)
        good.append(replace(line, value=replace(income, ticker=code), written=income))
    tab.rows = good
    saved = [
        (row.id, row, typed_income(to_income_event(row)))
        for row in saved_income(ledger.income(), user_id)
    ]
    return plan_tab(tab, saved, _RULES)


def derived_ignored(plan: IncomePlan) -> int:
    """Linhas por cota com quantidade ou total diferentes do salvo: não são usados."""
    return sum(
        1
        for typed, saved in plan.pairs
        if typed.per_share is not None
        and any(
            new is not None and old is not None and excel_round(new) != excel_round(old)
            for new, old in zip(typed.shown, saved.shown, strict=True)
        )
    )


def _events(
    ledger: LedgerRepository, user_id: uuid.UUID, changes: Sequence[IncomeChange]
) -> list[IncomeEvent]:
    """O provento de cada mudança, com a posição de agora para quem é por cota."""
    wanted = {
        (change.after.ticker, change.after.ex_date)
        for change in changes
        if change.after and change.after.per_share is not None and change.after.ex_date
    }
    entries = ledger_of_tickers(ledger, user_id, {ticker for ticker, _ in wanted})
    held = quantities_at(entries, wanted) if wanted else {}
    events = []
    for change in changes:
        income = change.after
        assert income is not None  # noqa: S101 - só correções e novos chegam aqui
        quantity = total = None
        if income.per_share is not None and income.ex_date is not None:
            quantity = held.get((income.ticker, income.ex_date))
            if quantity is None:
                raise DomainError(
                    f"Proventos, linha {change.line}: na data com ({income.ex_date:%d/%m/%Y}) "
                    f"você não tinha cotas de {income.ticker} nesta carteira."
                )
            total = per_share_amount(income.per_share, quantity)
        try:
            event = income.to_event(quantity, total)
            check_income_ranges([event])
        except DomainError as exc:
            raise DomainError(f"Proventos, linha {change.line}: {exc}") from None
        events.append(event)
    return events


def apply_income(
    ledger: LedgerRepository,
    user_id: uuid.UUID,
    *,
    updates: Sequence[IncomeChange],
    creates: Sequence[IncomeChange],
    deletes: Sequence[IncomeChange],
) -> None:
    """Grava as mudanças escolhidas; quem chama já travou a pessoa e gravou o ledger."""
    if not (updates or creates or deletes):
        return
    repo = ledger.income()
    # As compras e vendas podem ter refeito proventos por cota: relê tudo numa consulta.
    repo.list_rows(user_id)
    removed = [change.row for change in deletes if change.row is not None]
    if removed:
        remembered = sum(1 for row in removed if row.import_id is not None)
        require_room(ledger.count_exclusions(user_id), remembered, MAX_IMPORT_EXCLUSIONS_PER_USER)
        repo.delete_rows(user_id, removed)
    require_room(repo.count(user_id), len(creates), MAX_INCOME_PER_USER)

    edits = zip(updates, _events(ledger, user_id, updates), strict=True)
    change_rows(
        repo, ledger, user_id, [(change.row, event) for change, event in edits if change.row]
    )
    today = _events(ledger, user_id, creates)
    # Guardado como foi digitado, igual à tela: a chave casa com a do arquivo da B3 e o
    # código de hoje entra logo depois (ADR 0013).
    new = [
        replace(event, ticker=change.written.ticker) if change.written else event
        for change, event in zip(creates, today, strict=True)
    ]
    keys = free_keys(
        [income_fields(event) for event in new], lambda k: repo.existing_keys(user_id, k)
    )
    # O real chegou: o estimado do mesmo ativo, tipo e pagamento sai (ADR 0011).
    repo.remove_auto(user_id, [(event.ticker, event.kind, event.pay_date) for event in today])
    repo.add_events(user_id, None, list(zip(new, keys, strict=True)))
    ledger.reapply_aliases(user_id, {event.ticker for event in new})
