"""Lançamentos recorrentes de Finanças (AUVP): modelos que se repetem e o que cada mês pede.

- **Modelo:** descrição (cifrada), conta, categoria (opcional), valor com sinal (saída
  negativa), dia do mês, a cada N meses a partir de um mês e fim opcional. Teto de
  `MAX_RECURRING` por pessoa. Nada é lançado sozinho: não há tarefa em segundo plano e o
  extrato do banco pode trazer o mesmo lançamento.
- **O mês:** cada ocorrência está em aberto, lançada por esta tela, pulada, ou "já veio"
  (um lançamento do mês, na mesma conta e sentido, com valor até 10% diferente, que
  `domain.finance.recurring.match_arrived` reconhece; não grava nada).
- **Lançar** cria o lançamento à mão no dia previsto (só a partir desse dia), com o valor
  do modelo ou outro informado (conta de luz), no mesmo sentido. A linha do mês guarda
  o vínculo: apagar o lançamento reabre a ocorrência. Lançar de novo o mesmo mês é erro
  (idempotente: nunca duplica). Para o "outro valor", a ocorrência em aberto (ou que já veio)
  traz a média dos últimos lançamentos que o próprio modelo criou, dos `SUGGEST_MONTHS` meses
  anteriores (`domain.finance.recurring.suggest_amount`): derivada na leitura, nada gravado.
- **Pular** e **reabrir** só mexem na marca; o lançamento já criado não se desfaz por aqui.
- **Na Previsão:** os gastos recorrentes entram na projeção de 12 meses (`expense_months`),
  e um recorrente cobre a previsão parecida do mesmo mês (`application.finance.forecasts`).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from carteira.adapters.persistence.models import FinanceRecurringMonthRow, FinanceRecurringRow
from carteira.application.finance.accounts import (
    InvalidFinanceInputError,
    category_or_raise,
    clean_name,
)
from carteira.application.finance.context import DESCRIPTION as TRANSACTION_DESCRIPTION
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import TransactionInput, create_transaction
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.recurring import (
    Arrived,
    Pending,
    RecurringRule,
    Suggestion,
    match_arrived,
    name_words,
    occurrence_date,
    suggest_amount,
)
from carteira.domain.money import Currency

DESCRIPTION = "finance_recurring.description"
MAX_RECURRING = 200
MAX_DESCRIPTION = 80
SUGGEST_MONTHS = 6  # meses para trás: quem repete a cada 7 meses ou mais (anual) nunca tem sugestão
MISSING_AFTER = timedelta(days=3)  # o banco lança com atraso; antes disso, não é falta
_LIMIT = Decimal("1e13")
_POSTED = "posted"
_SKIPPED = "skipped"


class OccurrenceState(StrEnum):
    OPEN = "open"
    POSTED = "posted"
    SKIPPED = "skipped"
    ARRIVED = "arrived"  # já está nos lançamentos (veio do extrato ou foi lançado à mão)


@dataclass(frozen=True, slots=True)
class RecurringInput:
    description: str
    account_id: uuid.UUID
    category_id: uuid.UUID | None
    amount: Decimal  # com sinal: saída negativa, entrada positiva
    day: int
    every: int
    start: YearMonth
    end: YearMonth | None


@dataclass(frozen=True, slots=True)
class RecurringView:
    id: uuid.UUID
    description: str
    account_id: uuid.UUID
    category_id: uuid.UUID | None
    amount: Decimal
    day: int
    every: int
    start: YearMonth
    end: YearMonth | None


@dataclass(frozen=True, slots=True)
class OccurrenceView:
    recurring_id: uuid.UUID
    description: str
    account_id: uuid.UUID
    category_id: uuid.UUID | None
    amount: Decimal
    on: date
    state: OccurrenceState
    # O lançamento criado (`posted`) ou o que já a realizou (`arrived`).
    transaction_id: uuid.UUID | None
    # Para "outro valor", só em aberto ou que já veio: a média dos últimos lançamentos do modelo.
    suggestion: Suggestion | None = None
    # O dia passou, o extrato da conta já foi além dele e nada parecido apareceu.
    missing: bool = False


def _rule(data: RecurringInput) -> RecurringRule:
    try:
        return RecurringRule(day=data.day, every=data.every, start=data.start, end=data.end)
    except ValueError:
        raise InvalidFinanceInputError(
            "Recorrente: dia de 1 a 31, a cada 1 a 60 meses e termina depois de começar."
        ) from None


def expense_models(fin: Finance) -> list[FinanceRecurringRow]:
    """Os modelos de saída (valor negativo) numa conta em reais e não arquivada: os que a
    Previsão e as sugestões do histórico levam em conta."""
    accounts = {row.id: row for row in fin.repo.accounts(fin.user_id)}
    return [
        row
        for row in fin.repo.recurring(fin.user_id)
        if row.amount < 0
        and not accounts[row.account_id].is_archived
        and accounts[row.account_id].currency == Currency.BRL.value
    ]


def expense_months(
    fin: Finance, first: YearMonth, last: YearMonth
) -> list[tuple[FinanceRecurringRow, YearMonth]]:
    """Os meses de [first, last] em que cada recorrente de saída ainda vale para a Previsão
    (`expense_models`), sem os que a pessoa pulou. Só conta o que o modelo diz: lançado,
    "já veio" e em aberto valem igual, como a previsão."""
    rows = expense_models(fin)
    if not rows:
        return []
    skipped = fin.repo.skipped_recurring_months(
        fin.user_id, start=first.first_day(), end=last.first_day()
    )
    return [
        (row, month)
        for row in rows
        for month in _rule_of(row).months(first, last)
        if (row.id, month.first_day()) not in skipped
    ]


def settled(fin: Finance, rows: Sequence[FinanceRecurringRow], month: YearMonth) -> set[uuid.UUID]:
    """Dos modelos `rows`, os que já estão nos lançamentos do mês: lançados por aqui ou que "já
    vieram" no extrato. Os outros ainda são esperados (o saldo projetado do mês em curso)."""
    marks, _, arrived = _month_state(fin, rows, month)
    return {key for key, mark in marks.items() if mark.status == _POSTED} | set(arrived)


def _month_state(
    fin: Finance, rows: Sequence[FinanceRecurringRow], month: YearMonth
) -> tuple[dict[uuid.UUID, FinanceRecurringMonthRow], list[Pending], dict[uuid.UUID, uuid.UUID]]:
    """As marcas do mês (lançado ou pulado) de todos os modelos e, dos `rows` sem marca, os que
    esperam e os que "já vieram" (modelo → lançamento)."""
    marks = {m.recurring_id: m for m in fin.repo.recurring_months(fin.user_id, month.first_day())}
    posted = {m.transaction_id for m in marks.values() if m.transaction_id is not None}
    waiting = [
        Pending(
            row.id,
            row.account_id,
            row.amount,
            occurrence_date(month, row.day_of_month),
            name_words(fin.open(DESCRIPTION, row.description)),
        )
        for row in rows
        if row.id not in marks
    ]
    return marks, waiting, _arrivals(fin, month, waiting, posted)


def _check_amount(amount: Decimal) -> None:
    if amount == 0 or abs(amount) >= _LIMIT or amount != round(amount, 2):
        raise InvalidFinanceInputError("Valor diferente de zero, até 2 casas.")


def _validate(fin: Finance, data: RecurringInput) -> str:
    description = clean_name(data.description, MAX_DESCRIPTION)
    _check_amount(data.amount)
    _rule(data)
    account = fin.repo.account(fin.user_id, data.account_id)
    if account is None or account.is_archived:
        raise FinanceNotFoundError("Conta não encontrada.")
    if data.category_id is not None:
        category_or_raise(fin, data.category_id)
    return description


def _rule_of(row: FinanceRecurringRow) -> RecurringRule:
    return RecurringRule(
        day=row.day_of_month,
        every=row.every_months,
        start=YearMonth.from_date(row.start_month),
        end=None if row.end_month is None else YearMonth.from_date(row.end_month),
    )


def _view(fin: Finance, row: FinanceRecurringRow) -> RecurringView:
    rule = _rule_of(row)
    return RecurringView(
        id=row.id,
        description=fin.open(DESCRIPTION, row.description),
        account_id=row.account_id,
        category_id=row.category_id,
        amount=row.amount,
        day=rule.day,
        every=rule.every,
        start=rule.start,
        end=rule.end,
    )


def _fill(fin: Finance, row: FinanceRecurringRow, data: RecurringInput, description: str) -> None:
    row.description = fin.seal(DESCRIPTION, description)
    row.account_id = data.account_id
    row.category_id = data.category_id
    row.amount = data.amount
    row.day_of_month = data.day
    row.every_months = data.every
    row.start_month = data.start.first_day()
    row.end_month = None if data.end is None else data.end.first_day()


def _row_or_raise(fin: Finance, recurring_id: uuid.UUID) -> FinanceRecurringRow:
    row = fin.repo.recurring_row(fin.user_id, recurring_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento recorrente não encontrado.")
    return row


def list_recurring(fin: Finance) -> list[RecurringView]:
    return [_view(fin, row) for row in fin.repo.recurring(fin.user_id)]


def create_recurring(fin: Finance, data: RecurringInput) -> RecurringView:
    fin.repo.lock_user(fin.user_id)  # pedidos em paralelo não passam do teto
    description = _validate(fin, data)
    require_room(fin.repo.count_recurring(fin.user_id), 1, MAX_RECURRING)
    row = FinanceRecurringRow(user_id=fin.user_id)
    _fill(fin, row, data, description)
    fin.repo.add_recurring(row)
    fin.audit.record(fin.user_id, "finance.recurring_created", "lançamento recorrente")
    return _view(fin, row)


def update_recurring(fin: Finance, recurring_id: uuid.UUID, data: RecurringInput) -> RecurringView:
    """Muda o modelo daqui para a frente: o que já foi lançado ou pulado fica como está."""
    fin.repo.lock_user(fin.user_id)
    row = _row_or_raise(fin, recurring_id)
    description = _validate(fin, data)
    _fill(fin, row, data, description)
    fin.repo.add_recurring(row)
    fin.audit.record(fin.user_id, "finance.recurring_changed", "lançamento recorrente")
    return _view(fin, row)


def delete_recurring(fin: Finance, recurring_id: uuid.UUID) -> None:
    """Apaga o modelo e as marcas dos meses; os lançamentos já criados ficam."""
    fin.repo.lock_user(fin.user_id)
    row = _row_or_raise(fin, recurring_id)
    fin.repo.delete_recurring(row)
    fin.audit.record(fin.user_id, "finance.recurring_deleted", "lançamento recorrente")


def _arrivals(
    fin: Finance, month: YearMonth, waiting: list[Pending], posted: set[uuid.UUID]
) -> dict[uuid.UUID, uuid.UUID]:
    """Modelo → lançamento do mês que já o realizou ("já veio"); os criados por outro modelo
    deste mês (`posted`) não contam."""
    if not waiting:
        return {}
    candidates = [
        Arrived(tx_id, account_id, amount, on, name_words(fin.open(TRANSACTION_DESCRIPTION, text)))
        for tx_id, account_id, amount, on, text in fin.repo.month_amounts(
            fin.user_id,
            start=month.first_day(),
            end=month.last_day(),
            account_ids={item.account_id for item in waiting},
        )
        if tx_id not in posted
    ]
    return match_arrived(waiting, candidates)


def _history(
    fin: Finance, month: YearMonth, waiting: list[Pending]
) -> dict[uuid.UUID, list[Decimal]]:
    """Os valores que cada modelo em espera lançou nos `SUGGEST_MONTHS` meses anteriores."""
    if not waiting:
        return {}
    return fin.repo.posted_amounts(
        fin.user_id,
        [item.key for item in waiting],
        since=month.shift(-SUGGEST_MONTHS).first_day(),
        before=month.first_day(),
    )


def _occurrence(
    fin: Finance,
    row: FinanceRecurringRow,
    day: date,
    mark: FinanceRecurringMonthRow | None,
    *,
    arrived: dict[uuid.UUID, uuid.UUID],
    history: dict[uuid.UUID, list[Decimal]],
) -> OccurrenceView:
    suggestion = None
    if mark is None:
        linked = arrived.get(row.id)
        state = OccurrenceState.OPEN if linked is None else OccurrenceState.ARRIVED
        suggestion = suggest_amount(row.amount, history.get(row.id, []))
    else:
        state = OccurrenceState.POSTED if mark.status == _POSTED else OccurrenceState.SKIPPED
        linked = mark.transaction_id
    return OccurrenceView(
        recurring_id=row.id,
        description=fin.open(DESCRIPTION, row.description),
        account_id=row.account_id,
        category_id=row.category_id,
        amount=row.amount,
        on=day,
        state=state,
        transaction_id=linked,
        suggestion=suggestion,
    )


def month_occurrences(fin: Finance, month: YearMonth) -> list[OccurrenceView]:
    """As ocorrências do mês de todos os modelos (de contas não arquivadas), por data."""
    accounts = {row.id: row for row in fin.repo.accounts(fin.user_id)}
    due = [
        (row, day)
        for row in fin.repo.recurring(fin.user_id)
        if not accounts[row.account_id].is_archived and (day := _rule_of(row).on(month)) is not None
    ]
    if not due:
        return []
    marks, waiting, arrived = _month_state(fin, [row for row, _ in due], month)
    history = _history(fin, month, waiting)
    items = [
        _occurrence(fin, row, day, marks.get(row.id), arrived=arrived, history=history)
        for row, day in due
    ]
    return sorted(items, key=lambda item: (item.on, item.description.casefold()))


def with_missing(
    fin: Finance, items: Sequence[OccurrenceView], today: date
) -> list[OccurrenceView]:
    """Marca as que não vieram: três dias depois do previsto e com lançamento posterior na conta.
    Sem lançamento depois do dia, o extrato pode só não ter sido importado: nada é dito."""
    late = [i for i in items if i.state is OccurrenceState.OPEN and i.on + MISSING_AFTER <= today]
    if not late:
        return list(items)
    last = fin.repo.last_movement(fin.user_id, {item.account_id for item in late})
    gone = {
        item.recurring_id
        for item in late
        if (day := last.get(item.account_id)) is not None and day > item.on
    }
    return [replace(item, missing=item.recurring_id in gone) for item in items]


def _scheduled(row: FinanceRecurringRow, month: YearMonth) -> date:
    day = _rule_of(row).on(month)
    if day is None:
        raise InvalidFinanceInputError("Esse mês não faz parte da agenda deste lançamento.")
    return day


def post_occurrence(
    fin: Finance,
    recurring_id: uuid.UUID,
    month: YearMonth,
    today: date,
    amount: Decimal | None = None,
) -> uuid.UUID:
    """Cria o lançamento do mês no dia previsto e liga a ocorrência a ele."""
    fin.repo.lock_user(fin.user_id)
    row = _row_or_raise(fin, recurring_id)
    day = _scheduled(row, month)
    account = fin.repo.account(fin.user_id, row.account_id)
    if account is None or account.is_archived:
        raise FinanceConflictError("A conta deste lançamento está arquivada.")
    if day > today:
        raise InvalidFinanceInputError("Só dá para lançar a partir do dia previsto.")
    mark = fin.repo.recurring_month(fin.user_id, recurring_id, month.first_day())
    if mark is not None and mark.status == _POSTED:
        raise FinanceConflictError("Esse mês já foi lançado.")
    value = row.amount if amount is None else amount
    _check_amount(value)
    if (value > 0) != (row.amount > 0):
        raise InvalidFinanceInputError("O valor mantém o sentido do modelo (saída ou entrada).")
    created = create_transaction(
        fin,
        TransactionInput(
            account_id=row.account_id,
            posted_on=day,
            amount=value,
            description=fin.open(DESCRIPTION, row.description),
            category_id=row.category_id,
        ),
    )
    if mark is None:
        fin.repo.add_recurring_month(
            FinanceRecurringMonthRow(
                user_id=fin.user_id,
                recurring_id=recurring_id,
                month=month.first_day(),
                status=_POSTED,
                transaction_id=created,
            )
        )
    else:
        mark.status = _POSTED
        mark.transaction_id = created
        fin.repo.add_recurring_month(mark)
    fin.audit.record(fin.user_id, "finance.recurring_posted", "lançamento recorrente")
    return created


def skip_occurrence(fin: Finance, recurring_id: uuid.UUID, month: YearMonth) -> None:
    fin.repo.lock_user(fin.user_id)
    row = _row_or_raise(fin, recurring_id)
    _scheduled(row, month)
    mark = fin.repo.recurring_month(fin.user_id, recurring_id, month.first_day())
    if mark is not None:
        if mark.status == _POSTED:
            raise FinanceConflictError(
                "Esse mês já foi lançado; apague o lançamento para reabrir a ocorrência."
            )
        return  # já estava pulado
    fin.repo.add_recurring_month(
        FinanceRecurringMonthRow(
            user_id=fin.user_id,
            recurring_id=recurring_id,
            month=month.first_day(),
            status=_SKIPPED,
        )
    )
    fin.audit.record(fin.user_id, "finance.recurring_skipped", "lançamento recorrente")


def reopen_occurrence(fin: Finance, recurring_id: uuid.UUID, month: YearMonth) -> None:
    """Desfaz o "pular". Mês lançado só reabre apagando o lançamento."""
    fin.repo.lock_user(fin.user_id)
    row = _row_or_raise(fin, recurring_id)
    _scheduled(row, month)
    mark = fin.repo.recurring_month(fin.user_id, recurring_id, month.first_day())
    if mark is None:
        return
    if mark.status == _POSTED:
        raise FinanceConflictError(
            "Esse mês já foi lançado; apague o lançamento para reabrir a ocorrência."
        )
    fin.repo.delete_recurring_month(mark)
    fin.audit.record(fin.user_id, "finance.recurring_reopened", "lançamento recorrente")
