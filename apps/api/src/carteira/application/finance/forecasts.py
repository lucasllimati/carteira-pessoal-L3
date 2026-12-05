"""Previsão de gastos (Finanças F3b, plano 2026-11-23), em reais.

- **Previsão:** nome (cifrado), categoria de gasto da pessoa, valor, a cada N meses a
  partir de um mês (ou só uma vez) e fim opcional. Teto de `MAX_FORECASTS` por pessoa.
- **Projeção de 12 meses** a partir do mês escolhido: por mês e categoria, o previsto,
  as parcelas que ainda vêm nos cartões em reais (pelo mês da compra, com a categoria da
  última parcela que chegou) e o orçamento do mês.
- **Realizado x previsto** no mês escolhido: um gasto da mesma categoria no mês, até 30%
  diferente, realiza a ocorrência (`domain.finance.forecast.match_realized`).
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceForecastRow
from carteira.application.finance.accounts import InvalidFinanceInputError, list_accounts
from carteira.application.finance.budgets import (
    MAX_AMOUNT,
    counted_budgets,
    expense_category_or_raise,
)
from carteira.application.finance.context import DESCRIPTION, Finance, FinanceNotFoundError
from carteira.application.finance.summary import average_flow
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.budget import budget_for
from carteira.domain.finance.cards import CardEntry, project_installments
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.forecast import (
    MAX_EVERY,
    Expected,
    Planned,
    ProjectedMonth,
    Recurrence,
    Spending,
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


@dataclass(frozen=True, slots=True)
class Occurrence:
    forecast_id: uuid.UUID
    name: str
    category_id: uuid.UUID
    amount: Decimal
    realized: Decimal | None  # o gasto que realizou; None = em aberto


@dataclass(frozen=True, slots=True)
class BalanceProjection:
    start: Decimal  # saldo de hoje nas contas em reais (cartões entram com a dívida)
    income: Decimal  # receita média
    expense: Decimal  # gasto médio
    months_used: int  # quantos meses fechados entraram na média (até 3)
    balances: list[Decimal]  # no fim de cada um dos 12 meses


@dataclass(frozen=True, slots=True)
class Projection:
    month: YearMonth
    months: list[ProjectedMonth]
    budgets: dict[YearMonth, Decimal]  # orçamento total de cada mês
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


AVERAGE_MONTHS = 3


def _balance(
    fin: Finance, month: YearMonth, months: list[ProjectedMonth]
) -> BalanceProjection | None:
    average = average_flow(fin, month, AVERAGE_MONTHS, Currency.BRL)
    if average is None:
        return None
    income, expense, used = average
    start = sum(
        (
            a.balance.amount
            for a in list_accounts(fin)
            if a.currency is Currency.BRL and not a.archived
        ),
        Decimal(0),
    )
    committed = [m.forecast + m.installments for m in months]
    balances = project_balance(start, income=income, expense=expense, committed=committed)
    return BalanceProjection(start, income, expense, used, balances)


def projection(fin: Finance, month: YearMonth, today: date | None = None) -> Projection:
    months = [month.shift(offset) for offset in range(HORIZON)]
    views = list_forecasts(fin)
    planned = [Planned(v.category_id, v.amount, Recurrence(v.start, v.every, v.end)) for v in views]
    projected = project(months, planned, _installments(fin, months[0], months[-1]))
    budget_rows = counted_budgets(fin)
    defaults = {r.category_id: r.amount for r in budget_rows if r.month is None}
    overrides = {
        (r.category_id, YearMonth.from_date(r.month)): r.amount
        for r in budget_rows
        if r.month is not None
    }
    categories = {r.category_id for r in budget_rows}
    budgets = {
        m: sum(
            (b for c in categories if (b := budget_for(c, m, defaults, overrides)) is not None),
            Decimal(0),
        )
        for m in months
    }
    due = [
        Occurrence(v.id, v.name, v.category_id, v.amount, None)
        for v in views
        if occurrences(Recurrence(v.start, v.every, v.end), month, month)
    ]
    balance = (
        _balance(fin, month, projected)
        if today is not None and YearMonth.from_date(today) == month
        else None
    )
    return Projection(month, projected, budgets, _realized(fin, month, due), balance)


def next_occurrence(view: ForecastView, today: date) -> YearMonth | None:
    """O próximo mês (a partir deste) em que a previsão acontece; None se já acabou. A
    janela vai até o início ou `MAX_EVERY` meses à frente: sempre cabe uma ocorrência, e
    cada previsão custa poucas contas (a lista de previsões não passa pela trava)."""
    current = YearMonth.from_date(today)
    rule = Recurrence(view.start, view.every, view.end)
    last = max(current.shift(MAX_EVERY), view.start, key=lambda m: (m.year, m.month))
    found = occurrences(rule, current, last)
    return found[0] if found else None
