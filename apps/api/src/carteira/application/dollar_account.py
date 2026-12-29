"""A conta em dólar da carteira em uso: conversões, saldo, resultado e a linha do tempo.

- As regras estão em `domain/portfolio/dollar_account`. Compras, vendas e proventos em dólar
  vêm do que já está lançado; aqui só se grava a conversão.
- Para o Banco Central vão o código da série e as datas; para as cotações (só com o opt-in),
  os tickers.
- O imposto estimado vem da apuração anual do exterior, só na carteira principal, que é a do
  imposto. Nenhum número daqui volta para ela.
- Investimento em dólar acompanhado pelo valor (renda fixa, caixa) fica de fora: o app não sabe
  se ele saiu deste saldo.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.adapters.persistence.models import DollarConversionRow
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    DollarConversionRepository,
    HoldingRepository,
    TaxRepository,
)
from carteira.application.finance.context import Finance
from carteira.application.finance.investment_matches import settle_row
from carteira.application.finance.savings import own_money_category
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.application.foreign_tax import foreign_tax_report, sell_rates
from carteira.application.income import IncomeView, list_income
from carteira.application.value_history import Sources, load_value_history
from carteira.domain.errors import DomainError
from carteira.domain.market import UsdBuyRateProvider, UsdRateProvider
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency
from carteira.domain.portfolio.dollar_account import (
    Balance,
    Conversion,
    ConversionSide,
    Move,
    Result,
    balance,
    result,
)
from carteira.domain.portfolio.history import money_in
from carteira.domain.portfolio.value_history import ValuePoint
from carteira.domain.tax.foreign import FIRST_YEAR, published_rate

MAX_CONVERSIONS = 2000
_NEAR = timedelta(days=15)
_ZERO = Decimal(0)


class ConversionNotFoundError(DomainError):
    """Não existe nesta carteira (ou é de outra pessoa: a resposta é a mesma)."""


class ConversionConflictError(DomainError):
    """O que a tela mostrou mudou."""


@dataclass(frozen=True, slots=True)
class ConversionView:
    id: uuid.UUID
    conversion: Conversion
    institution: str | None
    entry_id: uuid.UUID | None
    official: Decimal | None  # PTAX de venda do dia (ou a última antes)


@dataclass(frozen=True, slots=True)
class Point:
    """Acumulado até o dia; em reais, nulo sem a PTAX."""

    day: date
    official: Decimal | None
    put_usd: Decimal
    put_brl: Decimal
    worth_usd: Decimal
    worth_brl: Decimal | None
    iof: Decimal
    fee: Decimal
    spread: Decimal | None
    withheld: Decimal | None
    tax: Decimal | None


@dataclass(frozen=True, slots=True)
class DollarAccount:
    conversions: list[ConversionView]
    balance: Balance
    invested_usd: Decimal  # os ativos em dólar pela cotação (ou pelo custo, sem cotação)
    without_price: int
    income_usd: Decimal
    withheld: Decimal | None
    tax: Decimal | None  # imposto daqui, estimado, de todos os anos apurados
    rate: Decimal | None
    rate_day: date | None
    outcome: Result | None
    other_dollars: bool  # tem investimento em dólar que esta conta não lê
    points: list[Point] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Rates:
    sell: UsdRateProvider | None
    buy: UsdBuyRateProvider | None


def _conversion(row: DollarConversionRow) -> Conversion:
    return Conversion(
        row.converted_on, ConversionSide(row.side), row.brl, row.usd, row.iof, row.fee
    )


def _dollar_income(sources: Sources, user_id: uuid.UUID, today: date) -> list[IncomeView]:
    return [
        item
        for item in list_income(sources.income, sources.ledger, user_id)
        if item.event.amount.currency is Currency.USD and item.event.pay_date <= today
    ]


def _withheld(items: Sequence[IncomeView], table: Mapping[date, Decimal]) -> list[Move]:
    """O retido lá fora de cada provento, em reais pela PTAX do dia."""
    found = []
    for item in items:
        kept = (item.gross_amount or _ZERO) - item.event.amount.amount
        rate = published_rate(table, item.event.pay_date)
        if kept > 0 and rate is not None:
            found.append(Move(item.event.pay_date, kept * rate[0]))
    return found


def _taxes(
    sources: Sources, tax: TaxRepository, user_id: uuid.UUID, today: date, rates: Rates
) -> list[Move] | None:
    """O imposto daqui de cada ano, no último dia dele. Nulo: um dos anos não foi apurado."""
    found = []
    for year in range(FIRST_YEAR, today.year + 1):
        report = foreign_tax_report(
            sources.ledger,
            sources.assets,
            sources.income,
            tax,
            user_id,
            year,
            today,
            rates.sell,
            rates.buy,
        )
        if report.computed is None:
            return None
        found.append(Move(min(date(year, 12, 31), today), report.computed.tax_due.amount))
    return found


class _Running:
    """Soma acumulada até cada dia, com os dias em ordem."""

    def __init__(self, moves: Sequence[Move]) -> None:
        self._moves = sorted(moves, key=lambda move: move.day)
        self._next = 0
        self._total = _ZERO

    def until(self, day: date) -> Decimal:
        while self._next < len(self._moves) and self._moves[self._next].day <= day:
            self._total += self._moves[self._next].amount
            self._next += 1
        return self._total


def _points(  # noqa: PLR0917 - as séries que o gráfico junta
    views: Sequence[ConversionView],
    moves: Sequence[Move],
    values: Sequence[ValuePoint],
    withheld: Sequence[Move],
    taxes: Sequence[Move] | None,
    table: Mapping[date, Decimal],
    today: date,
) -> list[Point]:
    market = {point.point_date: point.market_value.amount for point in values}
    # Antes do primeiro ativo, só os dias de conversão.
    first = min(market, default=today)
    days = sorted({*market, *(v.conversion.day for v in views if v.conversion.day < first), today})
    if not views and not values:
        return []

    def running(amount: Mapping[uuid.UUID, Decimal]) -> _Running:
        return _Running([Move(v.conversion.day, amount[v.id]) for v in views])

    put_usd = running({v.id: v.conversion.signed_usd for v in views})
    put_brl = running({v.id: v.conversion.signed_brl for v in views})
    iof = running({v.id: v.conversion.iof for v in views})
    fee = running({v.id: v.conversion.fee for v in views})
    known = all(v.official is not None for v in views)
    spread = running(
        {v.id: v.conversion.spread(v.official) if v.official else _ZERO for v in views}
    )
    held = _Running([*moves, *(Move(v.conversion.day, v.conversion.signed_usd) for v in views)])
    kept, due = _Running(withheld), _Running(taxes or ())
    found = []
    last = _ZERO
    for day in days:
        last = market.get(day, last)
        rate = published_rate(table, day)
        worth = last + max(held.until(day), _ZERO)
        found.append(
            Point(
                day=day,
                official=rate[0] if rate else None,
                put_usd=put_usd.until(day),
                put_brl=put_brl.until(day),
                worth_usd=worth,
                worth_brl=worth * rate[0] if rate else None,
                iof=iof.until(day),
                fee=fee.until(day),
                spread=spread.until(day) if known else None,
                withheld=kept.until(day) if table else None,
                tax=due.until(day) if taxes is not None else None,
            )
        )
    return found


def load_account(  # noqa: PLR0917 - repositórios e as duas cotações
    repo: DollarConversionRepository,
    sources: Sources,
    holdings: HoldingRepository,
    tax: TaxRepository | None,
    user_id: uuid.UUID,
    today: date,
    rates: Rates,
) -> DollarAccount:
    """`tax` só na carteira principal, que é a do imposto."""
    rows = repo.list_rows(user_id)
    income = _dollar_income(sources, user_id, today)
    flows = [
        flow
        for flow in money_in(sources.ledger.list_ledger(user_id))
        if flow.amount.currency is Currency.USD and flow.day <= today
    ]
    moves = [Move(flow.day, -flow.amount.amount) for flow in flows]
    moves += [Move(item.event.pay_date, item.event.amount.amount) for item in income]
    days = [row.converted_on for row in rows] + [move.day for move in moves]
    # Sem nada em dólar, nada é buscado.
    table = sell_rates([*days, today], today, rates.sell) if days else {}
    views = [
        ConversionView(
            row.id,
            _conversion(row),
            row.institution,
            row.entry_id,
            found[0] if (found := published_rate(table, row.converted_on)) else None,
        )
        for row in rows
    ]
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        values = (
            load_value_history(
                sources, user_id, currency=Currency.USD, asset_class=None, today=today
            )
            if flows
            else []
        )
        withheld = _withheld(income, table)
        taxes = _taxes(sources, tax, user_id, today, rates) if tax and flows else None
        account = balance([v.conversion for v in views], moves)
        invested = values[-1].market_value.amount if values else _ZERO
        now = published_rate(table, today)
        priced = [(v.conversion, v.official) for v in views if v.official is not None]
        complete = bool(views) and len(priced) == len(views) and account.missing == 0
        return DollarAccount(
            conversions=views,
            balance=account,
            invested_usd=invested,
            without_price=values[-1].without_price if values else 0,
            income_usd=sum((item.event.amount.amount for item in income), _ZERO),
            withheld=sum((move.amount for move in withheld), _ZERO) if table else None,
            tax=sum((move.amount for move in taxes), _ZERO) if taxes is not None else None,
            rate=now[0] if now else None,
            rate_day=now[1] if now else None,
            outcome=result(priced, invested + account.usd, now[0]) if complete and now else None,
            other_dollars=any(
                row.currency == Currency.USD.value for row in holdings.list_rows(user_id)
            ),
            points=_points(views, moves, values, withheld, taxes, table, today),
        )


def _row(
    repo: DollarConversionRepository, user_id: uuid.UUID, conversion_id: uuid.UUID
) -> DollarConversionRow:
    row = repo.get(user_id, conversion_id)
    if row is None:
        raise ConversionNotFoundError("Conversão não encontrada.")
    return row


def _fill(row: DollarConversionRow, conversion: Conversion, institution: str | None) -> None:
    row.converted_on, row.side = conversion.day, conversion.side.value
    row.brl, row.usd = conversion.brl, conversion.usd
    row.iof, row.fee, row.institution = conversion.iof, conversion.fee, institution


def _not_future(conversion: Conversion, today: date) -> None:
    if conversion.day > today:
        raise DomainError("A data da conversão não pode ser no futuro.")


def add_conversion(  # noqa: PLR0917
    repo: DollarConversionRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    conversion: Conversion,
    institution: str | None,
    today: date,
) -> uuid.UUID:
    _not_future(conversion, today)
    if len(repo.list_rows(user_id)) >= MAX_CONVERSIONS:
        raise ConversionConflictError(f"Uma carteira guarda até {MAX_CONVERSIONS} conversões.")
    row = DollarConversionRow()
    _fill(row, conversion, institution)
    key = repo.add(user_id, row)
    audit.record(user_id, "dollar.conversion_created", "Conversão de dólar lançada")
    return key


def update_conversion(  # noqa: PLR0917
    repo: DollarConversionRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    conversion_id: uuid.UUID,
    conversion: Conversion,
    institution: str | None,
    today: date,
) -> None:
    """Mudar o valor em reais ou o lado solta o lançamento do banco: ele não é mais o par."""
    _not_future(conversion, today)
    row = _row(repo, user_id, conversion_id)
    if (row.side, row.brl) != (conversion.side.value, conversion.brl):
        row.entry_id = None
    _fill(row, conversion, institution)
    audit.record(user_id, "dollar.conversion_updated", "Conversão de dólar editada")


def delete_conversion(
    repo: DollarConversionRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    conversion_id: uuid.UUID,
) -> None:
    repo.delete(_row(repo, user_id, conversion_id))
    audit.record(user_id, "dollar.conversion_deleted", "Conversão de dólar excluída")


def entries_for(
    fin: Finance, repo: DollarConversionRepository, conversion_id: uuid.UUID
) -> list[TransactionView]:
    """Os lançamentos do banco com o valor exato da conversão, dos mais perto do dia."""
    row = _row(repo, fin.user_id, conversion_id)
    money, taken = currencies(fin), repo.linked_entries(fin.user_id)
    amount = -row.brl if row.side == ConversionSide.BUY.value else row.brl
    found = [
        entry
        for entry in fin.repo.transactions(
            fin.user_id, start=row.converted_on - _NEAR, end=row.converted_on + _NEAR
        )
        if entry.amount == amount
        and entry.transfer_id is None
        and entry.id not in taken
        and money[entry.account_id] is Currency.BRL
    ]
    found.sort(key=lambda entry: abs((entry.posted_on - row.converted_on).days))
    return [view(fin, entry, Currency.BRL) for entry in found]


def link_entry(
    fin: Finance, repo: DollarConversionRepository, conversion_id: uuid.UUID, entry_id: uuid.UUID
) -> None:
    """O lançamento é desta conversão: deixa de contar como gasto (ou renda) e fica conferido."""
    fin.repo.lock_user(fin.user_id)
    row = _row(repo, fin.user_id, conversion_id)
    entry = next((e for e in entries_for(fin, repo, conversion_id) if e.id == entry_id), None)
    if entry is None:
        raise ConversionConflictError("Este lançamento não combina mais. Atualize a tela.")
    buying = row.side == ConversionSide.BUY.value
    settle_row(
        fin,
        entry,
        own_money_category(fin, "out" if buying else "in"),
        "Compra de dólar" if buying else "Venda de dólar",
    )
    row.entry_id = entry_id
    fin.audit.record(fin.user_id, "dollar.entry_linked", "Conversão ligada ao banco")


def unlink_entry(
    repo: DollarConversionRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    conversion_id: uuid.UUID,
) -> None:
    _row(repo, user_id, conversion_id).entry_id = None
    audit.record(user_id, "dollar.entry_unlinked", "Conversão solta do banco")
