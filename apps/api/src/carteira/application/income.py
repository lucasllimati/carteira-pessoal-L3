"""Proventos persistidos: extrato, visão geral (indicadores, meses, ativos) e cadastro.

- Proventos importados (Excel de Movimentação da B3) só saem desfazendo a importação;
  os manuais podem ser excluídos um a um.
- A visão geral usa o mês atual (`today`, injetado) para a janela de 12 meses e para
  completar a série mensal até hoje, sem buracos.
- Auditoria: ação + ativo e tipo (sem valores).
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    IncomeRepository,
    LedgerRepository,
    to_income_event,
)
from carteira.application.dedupe import first_free_key, income_fields
from carteira.application.limits import (
    MAX_INCOME_PER_USER,
    check_income_ranges,
    require_room,
)
from carteira.application.ticker_aliases import renamed
from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.errors import DomainError
from carteira.domain.income import (
    IncomeEvent,
    IncomeKind,
    IncomeSummary,
    income_by_month,
    income_by_ticker,
    income_summary,
    window_start,
    yield_on_cost,
)
from carteira.domain.money import Currency, Money

KIND_LABEL = {
    IncomeKind.DIVIDEND: "dividendo",
    IncomeKind.JCP: "JCP",
    IncomeKind.FII_INCOME: "rendimento",
    IncomeKind.OTHER: "provento",
}


class IncomeNotFoundError(DomainError):
    """Provento inexistente ou de outro usuário."""


class ImportedIncomeError(DomainError):
    """Provento importado: sai desfazendo a importação."""


@dataclass(frozen=True, slots=True)
class IncomeView:
    id: uuid.UUID
    event: IncomeEvent
    import_id: uuid.UUID | None
    import_file_name: str | None
    created_at: datetime
    origin: str = "manual"  # manual, import ou auto (estimado do anúncio da B3)
    gross_amount: Decimal | None = None


@dataclass(frozen=True, slots=True)
class MonthIncome:
    month: YearMonth
    currency: Currency
    amount: Money


@dataclass(frozen=True, slots=True)
class TickerIncome:
    ticker: str
    currency: Currency
    last_12_months: Money
    total: Money
    yield_on_cost: Decimal | None


@dataclass(frozen=True, slots=True)
class IncomeOverview:
    summaries: dict[Currency, IncomeSummary]
    months: list[MonthIncome]
    tickers: list[TickerIncome]


def list_income(
    income_repo: IncomeRepository, ledger_repo: LedgerRepository, user_id: uuid.UUID
) -> list[IncomeView]:
    names = {row.id: row.file_name for row in ledger_repo.list_imports(user_id)}
    return [
        IncomeView(
            id=row.id,
            event=to_income_event(row),
            import_id=row.import_id,
            import_file_name=names.get(row.import_id) if row.import_id else None,
            created_at=row.created_at,
            origin=row.origin,
            gross_amount=row.gross_amount,
        )
        for row in income_repo.list_rows(user_id)
    ]


def income_overview(
    events: Sequence[IncomeEvent], cost_by_ticker: Mapping[str, Money], today: date
) -> IncomeOverview:
    """Indicadores por moeda, série mensal do primeiro provento até hoje e ranking."""
    current = YearMonth.from_date(today)
    by_month = income_by_month(events)
    months: list[MonthIncome] = []
    for currency in sorted({event.amount.currency for event in events}):
        first = min(
            YearMonth.from_date(event.pay_date)
            for event in events
            if event.amount.currency == currency
        )
        zero = Money.zero(currency)
        months.extend(
            MonthIncome(month, currency, by_month.get((month, currency), zero))
            for month in month_range(first, max(current, _last_month(events, currency)))
        )
    trailing = income_by_ticker(events, since=window_start(today))
    totals = income_by_ticker(events)
    tickers = [
        TickerIncome(
            ticker=ticker,
            currency=currency,
            last_12_months=trailing.get((ticker, currency), Money.zero(currency)),
            total=total,
            yield_on_cost=_yield(trailing.get((ticker, currency)), cost_by_ticker.get(ticker)),
        )
        for (ticker, currency), total in totals.items()
    ]
    tickers.sort(key=lambda item: (item.last_12_months.amount, item.total.amount), reverse=True)
    return IncomeOverview(income_summary(events, today), months, tickers)


def _last_month(events: Sequence[IncomeEvent], currency: Currency) -> YearMonth:
    """Último mês com provento (pode ser futuro: pagamento já anunciado)."""
    return max(
        YearMonth.from_date(event.pay_date) for event in events if event.amount.currency == currency
    )


def _yield(income: Money | None, cost: Money | None) -> Decimal | None:
    if income is None or cost is None:
        return None
    return yield_on_cost(income, cost)


def create_income(
    income_repo: IncomeRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    event: IncomeEvent,
) -> uuid.UUID:
    check_income_ranges([event])
    ledger_repo.lock_user(user_id)  # chave livre calculada sem corrida com outro envio
    require_room(income_repo.count(user_id), 1, MAX_INCOME_PER_USER)
    key = first_free_key(
        income_fields(event), lambda keys: income_repo.existing_keys(user_id, keys)
    )
    [today] = renamed([event], ledger_repo.ticker_aliases(user_id))  # código de hoje
    # O real chegou à mão: o estimado do mesmo ativo, tipo e pagamento sai (ADR 0011).
    income_repo.remove_auto(user_id, [(today.ticker, today.kind, today.pay_date)])
    [event_id] = income_repo.add_events(user_id, None, [(event, key)])
    ledger_repo.reapply_aliases(user_id, {event.ticker})
    audit.record(
        user_id,
        "income.created",
        f"{event.ticker} {KIND_LABEL[event.kind]} em {event.pay_date:%d/%m/%Y}",
    )
    return event_id


def delete_income(
    income_repo: IncomeRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
) -> None:
    ledger_repo.lock_user(user_id)
    row = income_repo.get(user_id, event_id)
    if row is None:
        raise IncomeNotFoundError("Provento não encontrado.")
    if row.import_id is not None:
        raise ImportedIncomeError(
            "Proventos importados só saem desfazendo a importação, em Importar."
        )
    if row.origin == "auto":
        income_repo.dismiss(user_id, row.dedupe_key)  # a próxima busca não o traz de volta
    income_repo.delete(user_id, event_id)
    audit.record(
        user_id,
        "income.deleted",
        f"{row.ticker} {KIND_LABEL[IncomeKind(row.kind)]} em {row.pay_date:%d/%m/%Y}",
    )
