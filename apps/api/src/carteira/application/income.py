"""Proventos persistidos: extrato, visão geral (indicadores, meses, ativos) e cadastro.

- Editar e excluir valem para manuais e importados. O do arquivo é corrigido no lugar
  (mesma chave, com `edited_at`) ou excluído com a chave lembrada: reimportar não traz de
  volta a versão errada nem o excluído. Estimado (`auto`) só se exclui.
- A visão geral usa o mês atual (`today`, injetado) para a janela de 12 meses e para
  completar a série mensal até hoje, sem buracos.
- Auditoria: ação + ativo e tipo (sem valores).
"""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal

from carteira.adapters.persistence.models import IncomeEventRow
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    IncomeRepository,
    LedgerRepository,
    to_income_event,
)
from carteira.application.asset_groups import CodePart, income_parts
from carteira.application.dedupe import b3_com_key, first_free_key, free_keys, income_fields
from carteira.application.limits import (
    MAX_IMPORT_EXCLUSIONS_PER_USER,
    MAX_INCOME_PER_USER,
    check_income_ranges,
    require_room,
)
from carteira.application.revalidate import ledger_of_tickers
from carteira.application.ticker_aliases import renamed
from carteira.domain.asset_group import grouped
from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.errors import DomainError
from carteira.domain.finance.inflation import WINDOW, at_prices_of, change_pct
from carteira.domain.income import (
    IncomeEvent,
    IncomeKind,
    IncomeSummary,
    income_by_month,
    income_by_ticker,
    income_summary,
    per_share_amount,
    window_end,
    window_start,
    yield_on_cost,
)
from carteira.domain.income_estimates import Estimate, covered
from carteira.domain.income_projection import (
    Projection,
    Upcoming,
    check_days,
    histories,
    project_income,
)
from carteira.domain.income_shares import held_units, per_unit
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import quantities_at
from carteira.domain.ticker_alias import resolve

KIND_LABEL = {
    IncomeKind.DIVIDEND: "dividendo",
    IncomeKind.JCP: "JCP",
    IncomeKind.FII_INCOME: "rendimento",
    IncomeKind.OTHER: "provento",
}


class IncomeNotFoundError(DomainError):
    """Provento inexistente ou de outro usuário."""


class EstimatedIncomeError(DomainError):
    """Provento estimado (anúncio da B3): não se edita, exclui-se ou lança-se o real."""


def per_share_event(  # noqa: PLR0917 - os campos do provento
    ledger_repo: LedgerRepository,
    user_id: uuid.UUID,
    pay_date: date,
    ticker: str,
    kind: IncomeKind,
    currency: Currency,
    ex_date: date,
    per_share: Decimal,
) -> IncomeEvent:
    """O provento por cota (ADR 0023) com a quantidade no fim da data com e o total.

    A posição vem do ledger da carteira em uso, pelo código de hoje (troca de código).
    Sem cotas na data com, `DomainError`: não há o que receber.
    """
    # Trava antes de ler a posição: uma escrita no ledger em andamento termina primeiro
    # (o `revalidate` dela não veria este provento, que ficaria com a quantidade velha).
    ledger_repo.lock_user(user_id)
    code = resolve(ledger_repo.ticker_aliases(user_id), ticker.strip().upper())
    entries = ledger_of_tickers(ledger_repo, user_id, {code})
    quantity = quantities_at(entries, [(code, ex_date)]).get((code, ex_date), Decimal(0))
    if quantity <= 0:
        raise DomainError(
            f"Na data com ({ex_date:%d/%m/%Y}) você não tinha cotas de {code} nesta carteira."
        )
    return IncomeEvent(
        pay_date=pay_date,
        ticker=ticker,
        kind=kind,
        amount=Money(per_share_amount(per_share, quantity), currency),
        ex_date=ex_date,
        quantity=quantity,
        per_share=per_share,
    )


@dataclass(frozen=True, slots=True)
class IncomeView:
    id: uuid.UUID
    event: IncomeEvent
    import_id: uuid.UUID | None
    import_file_name: str | None
    created_at: datetime
    origin: str = "manual"  # manual, import ou auto (estimado: B3 ou Yahoo)
    gross_amount: Decimal | None = None
    edited_at: datetime | None = None  # provento corrigido pela pessoa
    dedupe_key: str = ""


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
    # Os 12 meses fechados pelas cotas de hoje, só o que se repete: base do DY e do YoC.
    current_12_months: Money
    yield_on_cost: Decimal | None
    # Com códigos agrupados (ADR 0029): quanto cada um pagou, o principal primeiro.
    parts: tuple[CodePart, ...] = ()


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
            edited_at=row.edited_at,
            dedupe_key=row.dedupe_key,
        )
        for row in income_repo.list_rows(user_id)
    ]


def load_projection(
    known: Upcoming,
    entries: Sequence[LedgerEntry],
    quantities: Mapping[str, Decimal],
    today: date,
) -> dict[Currency, Projection]:
    """A projeção dos proventos (ADR 0057) com a conferência dos 12 meses fechados.
    `known`: tudo o que está lançado e estimado, também o que já caiu, e o anunciado."""
    events = [*known.recorded, *known.estimated]
    history = histories(events, per_unit(events, entries), quantities, today)
    return project_income(
        history,
        known,
        quantities,
        today,
        received=events,
        held_at=held_units(entries, check_days(history, today)),
    )


def income_overview(
    recorded: Sequence[IncomeEvent],
    cost_by_ticker: Mapping[str, Money],
    today: date,
    *,
    estimated: Sequence[IncomeEvent] = (),
    groups: Mapping[str, str] | None = None,
    rescaled: Sequence[IncomeEvent] | None = None,
) -> IncomeOverview:
    """Indicadores por moeda, série mensal do primeiro provento até hoje e ranking, com os
    proventos registrados (real e estimado). `groups` (código → principal, ADR
    0029): no ranking, o direito ou recibo conta com o principal, com o detalhe em
    `parts`; o yield on cost é o do grupo sobre o custo do principal. `rescaled`: os
    proventos pelas cotas de hoje (`at_today_shares`), base do yield on cost;
    sem ele, vale o recebido."""
    events = [*recorded, *estimated]
    current_events = events if rescaled is None else rescaled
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
    received = [event for event in events if event.pay_date <= today]
    mapping = groups or {}
    parts = income_parts(received, mapping)
    joined = grouped(received, mapping)
    trailing = income_by_ticker(joined, since=window_start(today), before=window_end(today))
    today_shares = income_by_ticker(
        grouped(current_events, mapping), since=window_start(today), before=window_end(today)
    )
    totals = income_by_ticker(joined)
    tickers = [
        TickerIncome(
            ticker=ticker,
            currency=currency,
            last_12_months=trailing.get((ticker, currency), Money.zero(currency)),
            total=total,
            current_12_months=today_shares.get((ticker, currency), Money.zero(currency)),
            yield_on_cost=_yield(today_shares.get((ticker, currency)), cost_by_ticker.get(ticker)),
            parts=tuple(parts.get((ticker, currency), ())),
        )
        for (ticker, currency), total in totals.items()
    ]
    tickers.sort(key=lambda item: (item.last_12_months.amount, item.total.amount), reverse=True)
    summaries = income_summary(recorded, today, estimated=estimated)
    return IncomeOverview(summaries, months, tickers)


def _last_month(events: Sequence[IncomeEvent], currency: Currency) -> YearMonth:
    """Último mês com provento (pode ser futuro: pagamento já anunciado)."""
    return max(
        YearMonth.from_date(event.pay_date) for event in events if event.amount.currency == currency
    )


def _yield(income: Money | None, cost: Money | None) -> Decimal | None:
    if income is None or cost is None:
        return None
    return yield_on_cost(income, cost)


def drop_covered(
    income_repo: IncomeRepository, user_id: uuid.UUID, real: Sequence[IncomeEvent]
) -> int:
    """Apaga os estimados do Yahoo que estes proventos reais substituem (ADR 0025). Quantos."""
    rows = income_repo.yahoo_rows(user_id, {event.ticker for event in real})
    estimates = [Estimate(row.id, row.ticker, row.ex_date) for row in rows if row.ex_date]
    return income_repo.delete_ids(user_id, sorted(covered(estimates, real)))


def drop_estimates(
    income_repo: IncomeRepository, user_id: uuid.UUID, real: Sequence[IncomeEvent]
) -> int:
    """O valor real chegou: saem o estimado da B3 do mesmo ativo, tipo e pagamento (ADR
    0011) e o do Yahoo do mesmo provento. `real` com o código de hoje. Quantos."""
    removed = income_repo.remove_auto(user_id, [(e.ticker, e.kind, e.pay_date) for e in real])
    return removed + drop_covered(income_repo, user_id, real)


def identify_reimbursements(
    income_repo: IncomeRepository, user_id: uuid.UUID, events: Sequence[IncomeEvent]
) -> list[IncomeEvent]:
    """O tipo dos reembolsos que o extrato não diz: o do provento do mesmo ativo pago no mesmo
    dia, no arquivo ou já na carteira (o estimado de valor mais próximo primeiro). Sem nenhum,
    continua "outro". `events` com o código de hoje."""
    unknown = [e for e in events if e.reimbursement and e.kind is IncomeKind.OTHER]
    if not unknown:
        return list(events)
    known: dict[tuple[str, date], list[tuple[bool, Decimal, IncomeKind]]] = {}
    saved = income_repo.list_rows(user_id, tickers=sorted({e.ticker for e in unknown}))
    candidates = [
        *((to_income_event(row), row.origin != "auto") for row in saved),
        *((event, True) for event in events),
    ]
    for event, real in candidates:
        if event.kind is not IncomeKind.OTHER:
            known.setdefault((event.ticker, event.pay_date), []).append(
                (real, event.amount.amount, event.kind)
            )

    def named(event: IncomeEvent) -> IncomeEvent:
        found = known.get((event.ticker, event.pay_date))
        if not (event.reimbursement and event.kind is IncomeKind.OTHER and found):
            return event
        best = min(found, key=lambda item: (item[0], abs(item[1] - event.amount.amount), item[2]))
        return replace(event, kind=best[2])

    return [named(event) for event in events]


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
    drop_estimates(income_repo, user_id, [today])
    [event_id] = income_repo.add_events(user_id, None, [(event, key)])
    ledger_repo.reapply_aliases(user_id, {event.ticker})
    audit.record(
        user_id,
        "income.created",
        f"{event.ticker} {KIND_LABEL[event.kind]} em {event.pay_date:%d/%m/%Y}",
    )
    return event_id


def _original(row: IncomeEventRow, event: IncomeEvent, mapping: Mapping[str, str]) -> IncomeEvent:
    """O provento com o código original da linha quando o digitado é do mesmo papel
    (troca de código, ADR 0013); outro código vale como digitado."""
    if resolve(mapping, event.ticker) != row.ticker:
        return event
    return replace(event, ticker=row.ticker_before or row.ticker)


def _income_summary(row: IncomeEventRow, event: IncomeEvent) -> str:
    origin = " (arquivo)" if row.import_id is not None else ""
    return f"{event.ticker} {KIND_LABEL[event.kind]} em {event.pay_date:%d/%m/%Y}{origin}"


def change_rows(
    income_repo: IncomeRepository,
    ledger_repo: LedgerRepository,
    user_id: uuid.UUID,
    edits: Sequence[tuple[IncomeEventRow, IncomeEvent]],
    *,
    keep_history: bool = False,
    typed: bool = False,
) -> list[IncomeEvent]:
    """Corrige proventos no lugar, sob a trava da pessoa. O do arquivo mantém a chave; o
    manual ganha a chave dos campos novos (as antigas do lote são soltas antes, como em
    `trades.change_rows`). Devolve cada um com o código de hoje. `keep_history`: não mexe
    nos estimados do Yahoo (quem corrige é a própria conferência)."""
    if not edits:
        return []
    mapping = ledger_repo.ticker_aliases(user_id)
    old = [(row.ticker, row.pay_date, row.ex_date) for row, _ in edits]
    rows = [(row, _original(row, event, mapping)) for row, event in edits]
    manual = [(row, event) for row, event in rows if row.import_id is None]
    income_repo.release_keys(user_id, [row for row, _ in manual])
    keys = free_keys(
        [income_fields(event) for _, event in manual],
        lambda wanted: income_repo.existing_keys(user_id, wanted),
    )
    new_key = {row.id: key for (row, _), key in zip(manual, keys, strict=True)}
    income_repo.edit_rows(
        user_id, [(row, event, new_key.get(row.id)) for row, event in rows], typed=typed
    )
    ledger_repo.reapply_aliases(user_id, {event.ticker for _, event in rows})
    today = renamed([event for _, event in rows], mapping)
    # O real mudou de ativo, tipo ou data: o estimado que ele cobre agora sai (ADR 0011).
    income_repo.remove_auto(
        user_id, [(event.ticker, event.kind, event.pay_date) for event in today]
    )
    if keep_history:
        return today
    # Do Yahoo, só por quem mudou de ativo ou de data: corrigir o valor não tira o
    # estimado do provento vizinho.
    moved = [
        event
        for event, before in zip(today, old, strict=True)
        if (event.ticker, event.pay_date, event.ex_date) != before
    ]
    drop_covered(income_repo, user_id, moved)
    return today


def update_income(  # noqa: PLR0917 - repositórios + dados da mudança
    income_repo: IncomeRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
    event: IncomeEvent,
) -> None:
    """Corrige um provento no lugar (mesmo id). O do arquivo mantém a chave: reimportar não
    traz a versão do arquivo de volta. O manual ganha a chave dos campos novos: importar
    depois o mesmo provento não duplica. Estimado (`auto`) não se edita."""
    check_income_ranges([event])
    ledger_repo.lock_user(user_id)
    row = income_repo.get(user_id, event_id)
    if row is None:
        raise IncomeNotFoundError("Provento não encontrado.")
    if row.origin == "auto":
        raise EstimatedIncomeError(
            "Provento estimado não se edita: exclua ou lance o valor recebido."
        )
    if row.import_id is not None and event.per_share is not None:
        raise DomainError("Provento do extrato fica com o valor recebido: informe o total.")
    [today] = change_rows(income_repo, ledger_repo, user_id, [(row, event)], typed=True)
    audit.record(user_id, "income.updated", _income_summary(row, today))


def set_ex_date(  # noqa: PLR0917 - repositórios + o provento e a data
    income_repo: IncomeRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
    ex_date: date,
) -> None:
    """Só a data com de um provento recebido (o aviso de quantidade da tela do ativo: o
    extrato da B3 não traz a data com). O resto do provento fica como está."""
    ledger_repo.lock_user(user_id)  # antes de ler: outra aba pode estar editando o mesmo
    row = income_repo.get(user_id, event_id)
    if row is None:
        raise IncomeNotFoundError("Provento não encontrado.")
    if row.per_share is not None:
        raise DomainError("Provento por cota: mude a data com em Editar, junto com o valor.")
    if ex_date > row.pay_date:
        raise DomainError("A data com não pode ser depois do pagamento.")
    event = to_income_event(row)
    # A edição "digitada" descarta o bruto que o evento não traz: leva o do lançamento,
    # senão o JCP perderia o IR retido ao ganhar só a data com.
    gross = None if row.gross_amount is None else Money(row.gross_amount, event.amount.currency)
    update_income(
        income_repo,
        ledger_repo,
        audit,
        user_id,
        event_id,
        replace(event, ex_date=ex_date, gross=gross),
    )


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
    if row.origin != "auto":  # o estimado volta sozinho se a pessoa quiser buscar de novo
        ledger_repo.keep_deleted(user_id, "income", [row])
    if row.import_id is not None:
        require_room(ledger_repo.count_exclusions(user_id), 1, MAX_IMPORT_EXCLUSIONS_PER_USER)
        income_repo.exclude(user_id, row)  # reimportar não o traz de volta
    elif row.origin == "auto":
        income_repo.dismiss(user_id, row.dedupe_key)  # a próxima busca não o traz de volta
        if row.per_share is None and row.ex_date is not None:
            income_repo.dismiss(user_id, b3_com_key(row.ticker, row.ex_date))  # nem o Yahoo
        income_repo.delete(user_id, event_id)
    else:
        income_repo.delete(user_id, event_id)
    audit.record(user_id, "income.deleted", _income_summary(row, to_income_event(row)))


@dataclass(frozen=True, slots=True)
class RealGrowth:
    """12 meses de proventos em reais contra os 12 anteriores, também a preços do fim."""

    first: YearMonth  # os 12 meses de agora: de `first` a `last`
    last: YearMonth
    before: Decimal
    now: Decimal
    pct: Decimal
    before_real: Decimal
    now_real: Decimal
    real_pct: Decimal


def real_growth(
    events: Iterable[IncomeEvent], monthly: Mapping[YearMonth, Decimal], today: date
) -> RealGrowth | None:
    """`None` sem IPCA ou sem proventos nos dois períodos inteiros."""
    last = YearMonth.from_date(today).previous()
    # O IPCA do mês sai por volta do dia 10 do seguinte: até lá, vale o mês anterior.
    if last not in monthly:
        last = last.previous()
    if last not in monthly:
        return None
    first = last.shift(1 - WINDOW)
    begin = first.shift(-WINDOW)
    paid = [
        (YearMonth.from_date(e.pay_date), e.amount.amount)
        for e in events
        if e.amount.currency is Currency.BRL
    ]
    # Quem começou no meio do período anterior pareceria ter crescido muito.
    if not paid or min(month for month, _ in paid) > begin:
        return None
    old: dict[YearMonth, Decimal] = {}
    new: dict[YearMonth, Decimal] = {}
    for month, amount in paid:
        if begin <= month <= last:
            period = new if month >= first else old
            period[month] = period.get(month, Decimal(0)) + amount
    before, now = sum(old.values(), Decimal(0)), sum(new.values(), Decimal(0))
    before_real = at_prices_of(old, monthly, last)
    now_real = at_prices_of(new, monthly, last)
    if before_real is None or now_real is None:
        return None
    pct, real_pct = change_pct(before, now), change_pct(before_real, now_real)
    if pct is None or real_pct is None:
        return None
    return RealGrowth(first, last, before, now, pct, before_real, now_real, real_pct)
