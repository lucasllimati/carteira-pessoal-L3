"""Previsão de gastos (Finanças F3b, plano 2026-11-23), em reais.

- **Previsão:** nome (cifrado), categoria de gasto da pessoa, valor, a cada N meses a
  partir de um mês (ou só uma vez) e fim opcional. Teto de `MAX_FORECASTS` por pessoa.
- **Projeção de 12 meses** a partir do mês escolhido: por mês e categoria, o previsto,
  as parcelas que ainda vêm nos cartões em reais (pelo mês da compra, com a categoria da
  última parcela que chegou) e o orçamento do mês.
- **Realizado x previsto** no mês escolhido: um gasto da mesma categoria no mês, até 30%
  diferente, realiza a ocorrência (`domain.finance.forecast.match_realized`).
- **Recorrentes:** os gastos recorrentes (`recurring.expense_months`) entram em coluna
  própria. Quando um recorrente do mês cobre uma previsão (mesma categoria, até 30% de
  diferença, `domain.finance.forecast.cover`), a previsão não conta naquele mês e a
  ocorrência diz quem a cobre: o recorrente manda no que tem dia e valor, a previsão fica
  para o resto. Recorrente em categoria neutra (aporte, fatura) ou de receita fica fora da
  coluna e do gasto previsto, mas pesa no saldo projetado, que é em caixa.
- **Saldo projetado:** parte do saldo de hoje, que já tem o que entrou e saiu neste mês. Por
  isso, no mês em curso entra só o que falta (`domain.finance.forecast.left_this_month`): da
  receita média, o que ainda não entrou; do gasto, o maior entre o que falta para a média e o
  que se sabe que ainda vem (previsões sem gasto que as realize, parcelas que não chegaram e
  recorrentes em aberto). Nos meses seguintes, as médias e o previsto cheios.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceForecastRow, FinanceRecurringRow
from carteira.application.finance.accounts import InvalidFinanceInputError, list_accounts
from carteira.application.finance.budgets import (
    MAX_AMOUNT,
    counted_budgets,
    expense_category_or_raise,
)
from carteira.application.finance.context import DESCRIPTION, Finance, FinanceNotFoundError
from carteira.application.finance.recurring import DESCRIPTION as RECURRING_DESCRIPTION
from carteira.application.finance.recurring import expense_months, settled
from carteira.application.finance.summary import (
    AVERAGE_MONTHS,
    IncompleteMonth,
    average_flow,
    missing_statements,
    moved_in,
)
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.budget import budget_for
from carteira.domain.finance.cards import CardEntry, project_installments
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.forecast import (
    MAX_EVERY,
    Expected,
    MonthLeft,
    Planned,
    ProjectedMonth,
    Recurrence,
    Spending,
    cover,
    left_this_month,
    match_realized,
    occurrences,
    project,
    project_balance,
)
from carteira.domain.money import Currency

NAME = "finance_forecasts.name"
MAX_FORECASTS = 500
MAX_NAME = 80
HORIZON = 12
_HISTORY_MONTHS = 48  # parcelas: olha para trás no máximo o maior parcelamento


@dataclass(frozen=True, slots=True)
class ForecastInput:
    name: str
    category_id: uuid.UUID
    amount: Decimal
    start: YearMonth
    every: int | None  # None = só uma vez
    end: YearMonth | None


@dataclass(frozen=True, slots=True)
class ForecastView:
    id: uuid.UUID
    name: str
    category_id: uuid.UUID
    amount: Decimal
    start: YearMonth
    every: int | None
    end: YearMonth | None
    # Cofrinho: o que já está guardado para a ocorrência de `saved_for`.
    saved: Decimal = Decimal(0)
    saved_for: YearMonth | None = None


@dataclass(frozen=True, slots=True)
class Occurrence:
    forecast_id: uuid.UUID
    name: str
    category_id: uuid.UUID
    amount: Decimal
    realized: Decimal | None  # o gasto que realizou; None = em aberto
    covered_by: str | None = None  # o recorrente do mês que cobre esta previsão


@dataclass(frozen=True, slots=True)
class BalanceProjection:
    start: Decimal  # saldo de hoje nas contas em reais (cartões entram com a dívida)
    income: Decimal  # receita média
    expense: Decimal  # gasto médio
    months_used: int  # quantos meses fechados entraram na média (até 12)
    left: MonthLeft  # o que ainda falta entrar e sair no mês em curso
    balances: list[Decimal]  # no fim de cada um dos 12 meses
    incomplete: list[IncompleteMonth]  # meses da média em que pode faltar extrato


@dataclass(frozen=True, slots=True)
class Projection:
    month: YearMonth
    months: list[ProjectedMonth]
    budgets: dict[YearMonth, Decimal]  # orçamento total de cada mês
    # O previsto (previsto, recorrentes e parcelas) só das categorias que têm orçamento no
    # mês: é o que se compara com `budgets` (o orçamento não cobre as outras categorias).
    budgeted: dict[YearMonth, Decimal]
    occurrences: list[Occurrence]  # as do mês escolhido, com o realizado
    # Só quando a projeção começa no mês de hoje (o saldo é o de hoje).
    balance: BalanceProjection | None = None


def _rule(data: ForecastInput) -> Recurrence:
    try:
        return Recurrence(start=data.start, every=data.every, end=data.end)
    except ValueError:
        raise InvalidFinanceInputError(
            "Previsão: repete a cada 1 a 60 meses e termina depois de começar."
        ) from None


def _validate(fin: Finance, data: ForecastInput) -> str:
    expense_category_or_raise(fin, data.category_id)
    name = data.name.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise InvalidFinanceInputError(f"Previsão: dê um nome de até {MAX_NAME} caracteres.")
    amount = data.amount
    if not Decimal(0) < amount <= MAX_AMOUNT or amount != amount.quantize(Decimal("0.01")):
        raise InvalidFinanceInputError("Previsão: valor positivo, até 2 casas.")
    _rule(data)
    return name


def _view(fin: Finance, row: FinanceForecastRow) -> ForecastView:
    return ForecastView(
        id=row.id,
        name=fin.open(NAME, row.name),
        category_id=row.category_id,
        amount=row.amount,
        start=YearMonth.from_date(row.start_month),
        every=row.every_months,
        end=None if row.end_month is None else YearMonth.from_date(row.end_month),
        saved=row.saved_amount,
        saved_for=None if row.saved_for is None else YearMonth.from_date(row.saved_for),
    )


def list_forecasts(fin: Finance) -> list[ForecastView]:
    return [_view(fin, row) for row in fin.repo.forecasts(fin.user_id)]


def create_forecast(fin: Finance, data: ForecastInput) -> ForecastView:
    fin.repo.lock_user(fin.user_id)  # pedidos em paralelo não passam do teto
    name = _validate(fin, data)
    require_room(fin.repo.count_forecasts(fin.user_id), 1, MAX_FORECASTS)
    row = fin.repo.add_forecast(
        FinanceForecastRow(
            user_id=fin.user_id,
            category_id=data.category_id,
            name=fin.seal(NAME, name),
            amount=data.amount,
            start_month=data.start.first_day(),
            every_months=data.every,
            end_month=None if data.end is None else data.end.first_day(),
        )
    )
    fin.audit.record(fin.user_id, "finance.forecast_created", "previsão")
    return _view(fin, row)


def update_forecast(fin: Finance, forecast_id: uuid.UUID, data: ForecastInput) -> ForecastView:
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.forecast(fin.user_id, forecast_id)
    if row is None:
        raise FinanceNotFoundError("Previsão não encontrada.")
    name = _validate(fin, data)
    row.name = fin.seal(NAME, name)
    row.category_id = data.category_id
    row.amount = data.amount
    row.start_month = data.start.first_day()
    row.every_months = data.every
    row.end_month = None if data.end is None else data.end.first_day()
    fin.audit.record(fin.user_id, "finance.forecast_updated", "previsão")
    return _view(fin, row)


def delete_forecast(fin: Finance, forecast_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.forecast(fin.user_id, forecast_id)
    if row is None:
        raise FinanceNotFoundError("Previsão não encontrada.")
    fin.repo.delete_forecast(row)
    fin.audit.record(fin.user_id, "finance.forecast_deleted", "previsão")


def _installments(
    fin: Finance, first: YearMonth, last: YearMonth
) -> list[tuple[YearMonth, uuid.UUID | None, Decimal]]:
    """As parcelas que ainda vêm nos cartões em reais, de `first` a `last`."""
    start, end = first.first_day(), last.next().first_day()
    oldest = first.shift(-_HISTORY_MONTHS).first_day()
    # `transactions` inclui o último dia; `project_installments` vai até `end` exclusive.
    found: list[tuple[YearMonth, uuid.UUID | None, Decimal]] = []
    cards = [
        card.id
        for card in fin.repo.accounts(fin.user_id)
        if card.kind == AccountKind.CREDIT_CARD.value and card.currency == Currency.BRL.value
    ]
    bought: dict[uuid.UUID, list[CardEntry]] = {card_id: [] for card_id in cards}
    # Uma consulta para todos os cartões; as parcelas são projetadas cartão a cartão.
    for row in fin.repo.transactions(
        fin.user_id, account_ids=cards, start=oldest, end=last.last_day()
    ):
        if row.transfer_id is None and row.amount < 0:
            description = fin.open(DESCRIPTION, row.description)
            bought[row.account_id].append(
                CardEntry(row.posted_on, row.amount, description, row.category_id)
            )
    for history in bought.values():
        found.extend(
            (YearMonth.from_date(p.posted_on), p.category_id, -p.amount)
            # Sem a janela de `project_installments`: ela é feita para uma fatura (um mês)
            # e, numa de 12 meses, não acharia as parcelas. Todas as que faltam (no máximo
            # 48 por compra) e o filtro aqui.
            for p in project_installments(history)
            if start <= p.posted_on < end
        )
    return found


def _realized(fin: Finance, month: YearMonth, due: list[Occurrence]) -> list[Occurrence]:
    kinds = {row.id: CategoryKind(row.kind) for row in fin.repo.categories(fin.user_id)}
    brl = {row.id for row in fin.repo.accounts(fin.user_id) if row.currency == Currency.BRL.value}
    rows = fin.repo.transactions(fin.user_id, start=month.first_day(), end=month.last_day())
    spent = [
        Spending(row.id, row.category_id, -row.amount)
        for row in rows
        if row.transfer_id is None
        and row.amount < 0
        and row.account_id in brl
        and row.category_id is not None
        and kinds.get(row.category_id) is CategoryKind.EXPENSE
    ]
    amounts = {item.key: item.amount for item in spent}
    expected = [Expected(o.forecast_id, o.category_id, o.amount) for o in due]
    matched = match_realized(expected, spent)
    return [
        Occurrence(
            o.forecast_id,
            o.name,
            o.category_id,
            o.amount,
            amounts[matched[o.forecast_id]] if o.forecast_id in matched else None,
        )
        for o in due
    ]


def realized_in(fin: Finance, month: YearMonth, views: list[ForecastView]) -> set[uuid.UUID]:
    """As previsões do mês que um gasto já realizou. `views` são todas as da pessoa: duas da
    mesma categoria disputam o mesmo gasto."""
    due = [
        Occurrence(v.id, v.name, v.category_id, v.amount, None)
        for v in views
        if occurrences(Recurrence(v.start, v.every, v.end), month, month)
    ]
    if not due:
        return set()
    return {o.forecast_id for o in _realized(fin, month, due) if o.realized is not None}


def _still_due(
    fin: Finance,
    month: ProjectedMonth,
    occurrences_: list[Occurrence],
    recurring: list[FinanceRecurringRow],
) -> Decimal:
    """O que se sabe que ainda sai no mês em curso: previsões em aberto (sem gasto que as
    realize nem recorrente que as cubra), parcelas que não chegaram e recorrentes que ainda não
    estão nos lançamentos."""
    done = settled(fin, recurring, month.month)
    return (
        sum(
            (o.amount for o in occurrences_ if o.realized is None and o.covered_by is None),
            Decimal(0),
        )
        + month.installments
        + sum((-row.amount for row in recurring if row.id not in done), Decimal(0))
    )


def _balance(
    fin: Finance,
    month: YearMonth,
    months: list[ProjectedMonth],
    cash_only: dict[YearMonth, Decimal],
    pending: Decimal,
) -> BalanceProjection | None:
    """`pending`: o que ainda vem no mês em curso (`_still_due`), o primeiro de `months`."""
    average = average_flow(fin, month, AVERAGE_MONTHS, Currency.BRL)
    if average is None:
        return None
    income, expense, used = average
    accounts = list_accounts(fin)
    start = sum(
        (a.balance.amount for a in accounts if a.currency is Currency.BRL and not a.archived),
        Decimal(0),
    )
    received, spent = moved_in(fin, month, Currency.BRL)
    left = left_this_month(
        income=income, expense=expense, received=received, spent=spent, pending=pending
    )
    # O saldo é em caixa: o recorrente fora dos totais de gasto também sai da conta.
    committed = [
        m.forecast + m.installments + m.recurring + cash_only.get(m.month, Decimal(0))
        for m in months[1:]
    ]
    balances = project_balance(
        start, left=left, income=income, expense=expense, committed=committed
    )
    # `month` é o mês em curso: os da média são os 12 antes dele, todos fechados.
    window = [month.shift(-offset) for offset in range(1, AVERAGE_MONTHS + 1)]
    reais = [a for a in accounts if a.currency is Currency.BRL]
    incomplete = missing_statements(fin, reais, window, month.first_day())
    return BalanceProjection(start, income, expense, used, left, balances, incomplete)


def _outside_totals(fin: Finance) -> set[uuid.UUID]:
    """As categorias fora do gasto previsto: as neutras (aporte, fatura) e as de receita."""
    return {
        c.id
        for c in fin.repo.categories(fin.user_id)
        if c.is_neutral or CategoryKind(c.kind) is not CategoryKind.EXPENSE
    }


def _covered(
    views: list[ForecastView],
    expenses: list[tuple[FinanceRecurringRow, YearMonth]],
    months: list[YearMonth],
) -> dict[tuple[uuid.UUID, YearMonth], uuid.UUID]:
    """(previsão, mês) → recorrente que a cobre. Recorrente sem categoria não cobre nada:
    não há como saber que gasto é."""
    entries: dict[YearMonth, list[Spending]] = {}
    for row, due in expenses:
        if row.category_id is not None:
            entries.setdefault(due, []).append(Spending(row.id, row.category_id, -row.amount))
    found: dict[tuple[uuid.UUID, YearMonth], uuid.UUID] = {}
    for month in months:
        if month not in entries:
            continue
        expected = [
            Expected(v.id, v.category_id, v.amount)
            for v in views
            if occurrences(Recurrence(v.start, v.every, v.end), month, month)
        ]
        for forecast_id, recurring_id in cover(expected, entries[month]).items():
            found[(forecast_id, month)] = recurring_id
    return found


def _budget_totals(
    fin: Finance, months: list[YearMonth], projected: list[ProjectedMonth]
) -> tuple[dict[YearMonth, Decimal], dict[YearMonth, Decimal]]:
    """Por mês: o orçamento (só das categorias que têm um) e o previsto dessas mesmas categorias
    (previsto + parcelas + recorrentes), para comparar maçã com maçã."""
    rows = counted_budgets(fin)
    defaults = {r.category_id: r.amount for r in rows if r.month is None}
    overrides = {
        (r.category_id, YearMonth.from_date(r.month)): r.amount for r in rows if r.month is not None
    }
    categories = {r.category_id for r in rows}
    budgets: dict[YearMonth, Decimal] = {}
    budgeted: dict[YearMonth, Decimal] = {}
    for m, planned_month in zip(months, projected, strict=True):
        with_budget = {
            c: b for c in categories if (b := budget_for(c, m, defaults, overrides)) is not None
        }
        budgets[m] = sum(with_budget.values(), Decimal(0))
        budgeted[m] = sum(
            (sum(planned_month.by_category.get(c, ()), Decimal(0)) for c in with_budget),
            Decimal(0),
        )
    return budgets, budgeted


def projection(fin: Finance, month: YearMonth, today: date | None = None) -> Projection:
    months = [month.shift(offset) for offset in range(HORIZON)]
    views = list_forecasts(fin)
    outside = _outside_totals(fin)
    expenses: list[tuple[FinanceRecurringRow, YearMonth]] = []
    cash_only: dict[YearMonth, Decimal] = {}
    repeated = expense_months(fin, months[0], months[-1])
    for row, when in repeated:
        if row.category_id in outside:
            cash_only[when] = cash_only.get(when, Decimal(0)) - row.amount
        else:
            expenses.append((row, when))
    covered = _covered(views, expenses, months)
    planned = [
        Planned(v.category_id, v.amount, Recurrence(v.start, v.every, v.end), key=v.id)
        for v in views
    ]
    projected = project(
        months,
        planned,
        _installments(fin, months[0], months[-1]),
        [(due, row.category_id, -row.amount) for row, due in expenses],
        set(covered),
    )
    budgets, budgeted = _budget_totals(fin, months, projected)
    due = [
        Occurrence(v.id, v.name, v.category_id, v.amount, None)
        for v in views
        if occurrences(Recurrence(v.start, v.every, v.end), month, month)
    ]
    rows = {row.id: row for row, _ in expenses}
    realized = [
        replace(o, covered_by=_covering(fin, rows, covered.get((o.forecast_id, month))))
        for o in _realized(fin, month, due)
    ]
    balance = None
    if today is not None and YearMonth.from_date(today) == month:
        this_month = [row for row, when in repeated if when == month]
        pending = _still_due(fin, projected[0], realized, this_month)
        balance = _balance(fin, month, projected, cash_only, pending)
    return Projection(month, projected, budgets, budgeted, realized, balance)


def _covering(
    fin: Finance, rows: dict[uuid.UUID, FinanceRecurringRow], recurring_id: uuid.UUID | None
) -> str | None:
    """A descrição do recorrente que cobre a previsão (decifrada só para quem cobre)."""
    if recurring_id is None:
        return None
    return fin.open(RECURRING_DESCRIPTION, rows[recurring_id].description)


def next_occurrence(view: ForecastView, today: date) -> YearMonth | None:
    """O próximo mês (a partir deste) em que a previsão acontece; None se já acabou. A
    janela vai até o início ou `MAX_EVERY` meses à frente: sempre cabe uma ocorrência, e
    cada previsão custa poucas contas (a lista de previsões não passa pela trava)."""
    current = YearMonth.from_date(today)
    rule = Recurrence(view.start, view.every, view.end)
    last = max(current.shift(MAX_EVERY), view.start, key=lambda m: (m.year, m.month))
    found = occurrences(rule, current, last)
    return found[0] if found else None
