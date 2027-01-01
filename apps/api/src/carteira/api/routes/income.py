"""Proventos: extrato, visão geral (indicadores, meses, ranking) e cadastro manual.

Sempre do usuário da sessão. Provento de outra pessoa (ou id inválido) = 404.
Provento importado: editar corrige no lugar; excluir lembra a chave (reimportar não o
traz de volta). Editar estimado = 409.

`GET /income/yahoo-check` é o opt-in da conferência com o Yahoo: só é chamado quando a
pessoa pede, envia só os tickers e devolve as diferenças, sem alterar nada. O `POST` no
mesmo endereço refaz a conta e grava o que ela escolheu (ADR 0025).
"""

import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, SecretStr, StringConstraints, model_validator
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.market_data.b3_income import B3IncomeProvider
from carteira.adapters.market_data.massive import MassivePaymentDateProvider
from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AssetGroupRepository,
    AssetProfileRepository,
    AssetRepository,
    AuditRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    PortfolioHeader,
    Today,
    asset_groups,
    asset_profiles,
    assets,
    audit,
    get_inflation_provider,
    get_session_factory,
    income,
    ledger,
    logged_in_user_id,
    require_web_client,
    resolve_portfolio,
)
from carteira.api.formatting import cents, money_out, pct_out, plain
from carteira.api.report_gate import (
    ReportBusyError,
    ReportGate,
    get_income_check_gate,
    get_income_sync_gate,
)
from carteira.api.routes.holdings import ClassName
from carteira.api.routes.portfolio import yahoo_provider
from carteira.application import income as income_cases
from carteira.application import income_analysis as analysis_cases
from carteira.application import income_auto as auto_cases
from carteira.application import income_check as check_cases
from carteira.application import income_estimates as estimate_cases
from carteira.application.allocation import load_classes, resolve_keys
from carteira.application.asset_groups import CodePart, income_groups
from carteira.application.fixed_income import IPCA_START, InflationProvider
from carteira.application.imports import load_portfolio
from carteira.core import plural
from carteira.core.config import Settings
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_auto import AnnouncementProvider
from carteira.domain.income_check import CheckItem
from carteira.domain.income_cuts import income_cuts
from carteira.domain.income_projection import Basis, CheckedMonth, ProjectedMonth, Upcoming
from carteira.domain.income_shares import at_today_shares, per_unit
from carteira.domain.market import DividendHistoryProvider, PaymentDateProvider
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.profile import MAX_SECTOR

router = APIRouter(prefix="/income", tags=["proventos"])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Income = Annotated[IncomeRepository, Depends(income)]
Audit = Annotated[AuditRepository, Depends(audit)]
Assets = Annotated[AssetRepository, Depends(assets)]
Profiles = Annotated[AssetProfileRepository, Depends(asset_profiles)]
Groups = Annotated[AssetGroupRepository, Depends(asset_groups)]
# Até 50 valores por filtro repetido (?kind=...&kind=...), cada um no formato do campo:
# consulta de tamanho limitado e nada fora dos tipos, classes e tickers conhecidos.
KindName = Literal["dividendo", "jcp", "rendimento", "outro"]
TickerFilter = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12)]
# Texto do cadastro; vazio = os ativos sem setor.
SectorFilter = Annotated[str, StringConstraints(max_length=MAX_SECTOR)]
_UNREADABLE = "Não foi possível montar a análise com os dados salvos."
_NOT_FOUND = "Provento não encontrado."


class IncomeIn(BaseModel):
    """O total (`amount`) ou o valor por cota com a data com (`per_share`, ADR 0023)."""

    pay_date: date
    ticker: str = Field(min_length=1, max_length=12)
    kind: Literal["dividendo", "jcp", "rendimento", "outro"]
    amount: Decimal | None = Field(default=None, gt=0, max_digits=20, decimal_places=2)
    per_share: Decimal | None = Field(default=None, gt=0, max_digits=20, decimal_places=10)
    currency: Literal["BRL", "USD"] = "BRL"
    ex_date: date | None = None
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=28, decimal_places=10)
    # Imposto retido no exterior (só em dólar, com o total): o bruto = `amount` + este.
    withheld: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    # Reembolso de ação alugada: sempre o total recebido, em reais.
    reimbursement: bool = False

    @model_validator(mode="after")
    def _ex_date_before_payment(self) -> "IncomeIn":
        if self.withheld is not None and (self.currency != "USD" or self.amount is None):
            raise ValueError("O imposto retido lá fora vale só para o total em dólar.")
        if self.reimbursement and (self.currency != "BRL" or self.amount is None):
            raise ValueError("O reembolso de ação alugada vale só para o total em reais.")
        if self.ex_date is not None and self.ex_date > self.pay_date:
            raise ValueError("A data com não pode ser depois do pagamento.")
        if (self.amount is None) == (self.per_share is None):
            raise ValueError("Informe o valor total ou o valor por cota (um dos dois).")
        if self.per_share is not None and self.ex_date is None:
            raise ValueError("O valor por cota precisa da data com.")
        return self

    def to_event(self, ledger: LedgerRepository, user_id: uuid.UUID) -> IncomeEvent:
        if self.per_share is not None and self.ex_date is not None:
            return income_cases.per_share_event(
                ledger,
                user_id,
                self.pay_date,
                self.ticker,
                IncomeKind(self.kind),
                Currency(self.currency),
                self.ex_date,
                self.per_share,
            )
        assert self.amount is not None  # noqa: S101 - garantido pelo validador
        currency = Currency(self.currency)
        return IncomeEvent(
            pay_date=self.pay_date,
            ticker=self.ticker,
            kind=IncomeKind(self.kind),
            amount=Money(self.amount, currency),
            ex_date=self.ex_date,
            quantity=self.quantity,
            gross=None if self.withheld is None else Money(self.amount + self.withheld, currency),
            reimbursement=self.reimbursement,
        )


class IncomeEventOut(BaseModel):
    id: uuid.UUID
    pay_date: date
    ex_date: date | None
    ticker: str
    kind: str
    amount: str
    quantity: str | None
    currency: str
    source: Literal["manual", "import", "auto"]
    # Bruto antes do imposto retido (estimados e dólar com o retido lá fora); `amount`
    # é o líquido.
    gross_amount: str | None
    # Lançado por cota (ADR 0023): o total acompanha a posição na data com.
    per_share: str | None
    # Quanto a linha pagou por cota, líquido e em cotas de hoje (nulo sem as cotas da época).
    per_unit: str | None
    reimbursement: bool  # provento de ação alugada, repassado por quem a tomou
    import_file_name: str | None
    created_at: datetime
    edited_at: datetime | None  # provento corrigido pela pessoa


class IncomeSummaryOut(BaseModel):
    currency: str
    total: str
    last_12_months: str
    monthly_average: str
    average_months: int  # quantos meses fechados entram na média (0 a 12)
    this_month: str
    previous_month: str
    upcoming: str  # pagamento depois de hoje: ainda não recebido
    # Quanto do recebido é estimativa do anúncio (a data já passou e nenhum extrato confirmou).
    estimated_total: str
    estimated_12_months: str
    estimated_this_month: str


class ProjectionBasisOut(BaseModel):
    """Como a projeção de um ativo foi feita, por cota (líquido, em cotas de hoje)."""

    basis: Basis
    normal: str
    low: str
    eventual: str
    low_month: str | None  # quando pagou o menor valor


class OutlookAssetOut(BaseModel):
    ticker: str
    currency: str
    quantity: str  # cotas de hoje
    recorded: str
    estimated: str
    announced: str
    expected: str
    low: str
    eventual: str
    projected: str  # a projeção normal pura, antes de o certo tomar o lugar dela
    projected_low: str
    per_share: ProjectionBasisOut | None  # nulo quando só há o que já é certo


class OutlookMonthOut(BaseModel):
    month: str
    currency: str
    recorded: str  # real (manual ou do arquivo) com pagamento no mês
    estimated: str  # estimado pela posição na data com (anúncio da B3 já passado)
    announced: str  # anúncio com a data com por vir, pela quantidade de hoje
    expected: str  # normal: por ativo, o certo ou, sem ele, o costume
    low: str  # pessimista
    eventual: str  # fora do padrão: não entra em `expected` nem em `low`
    assets: list[OutlookAssetOut]


class CheckedAssetOut(BaseModel):
    ticker: str
    projected: str
    low: str
    received: str


class CheckedMonthOut(BaseModel):
    """Um mês fechado: o que se teria projetado na véspera e o que caiu."""

    month: str
    currency: str
    projected: str
    low: str
    received: str
    assets: list[CheckedAssetOut]


class MonthIncomeOut(BaseModel):
    month: str
    currency: str
    amount: str


class CodePartOut(BaseModel):
    ticker: str
    total: str


def _parts_out(parts: tuple[CodePart, ...]) -> list[CodePartOut]:
    return [CodePartOut(ticker=part.ticker, total=money_out(part.total)) for part in parts]


class TickerIncomeOut(BaseModel):
    ticker: str
    currency: str
    last_12_months: str
    total: str
    # Os mesmos 12 meses pelas cotas de hoje, só o que se repete (base do DY e do YoC).
    current_12_months: str
    yield_on_cost: str | None
    # Direitos e recibos agrupados no principal (ADR 0029): quanto cada código pagou.
    parts: list[CodePartOut] = []
    # A classe do ativo (ou o id da criada pela pessoa), também do já vendido. Só em `GET /income`.
    class_key: str | None = None


class AnnouncedOut(BaseModel):
    ticker: str
    kind: str
    com_date: date
    pay_date: date
    rate: str  # bruto por ação ou cota, em reais
    # Estimativa pela quantidade de hoje; nulos quando a data com já passou.
    quantity: str | None
    amount: str | None  # líquido estimado, em reais


class IncomeOverviewOut(BaseModel):
    summary: list[IncomeSummaryOut]
    months: list[MonthIncomeOut]
    tickers: list[TickerIncomeOut]
    # Próximos 12 meses (ADR 0057), o que falta neste mês e os fechados, projetado e real.
    outlook: list[OutlookMonthOut]
    this_month: list[OutlookMonthOut]
    checked: list[CheckedMonthOut]
    events: list[IncomeEventOut]
    announced: list[AnnouncedOut]


class CreatedOut(BaseModel):
    id: uuid.UUID


_UNIT = Decimal("0.00000001")


def _unit(value: Decimal) -> str:
    return plain(value.quantize(_UNIT, rounding=ROUND_HALF_EVEN))


def _outlook_out(month: ProjectedMonth, currency: Currency) -> OutlookMonthOut:
    return OutlookMonthOut(
        month=str(month.month),
        currency=currency.value,
        recorded=cents(month.total("recorded")),
        estimated=cents(month.total("estimated")),
        announced=cents(month.total("announced")),
        expected=cents(month.total("normal")),
        low=cents(month.total("low")),
        eventual=cents(month.total("eventual")),
        assets=[
            OutlookAssetOut(
                ticker=asset.ticker,
                currency=currency.value,
                quantity=plain(asset.quantity),
                recorded=cents(asset.recorded),
                estimated=cents(asset.estimated),
                announced=cents(asset.announced),
                expected=cents(asset.normal),
                low=cents(asset.low),
                eventual=cents(asset.eventual),
                projected=cents(asset.guessed),
                projected_low=cents(asset.guessed_low),
                per_share=(
                    None
                    if asset.guess is None
                    else ProjectionBasisOut(
                        basis=asset.guess.basis,
                        normal=_unit(asset.guess.normal),
                        low=_unit(asset.guess.low),
                        eventual=_unit(asset.guess.eventual),
                        low_month=(
                            None if asset.guess.low_month is None else str(asset.guess.low_month)
                        ),
                    )
                ),
            )
            for asset in month.assets
        ],
    )


def _checked_out(month: CheckedMonth, currency: Currency) -> CheckedMonthOut:
    return CheckedMonthOut(
        month=str(month.month),
        currency=currency.value,
        projected=cents(sum((a.normal for a in month.assets), Decimal(0))),
        low=cents(sum((a.low for a in month.assets), Decimal(0))),
        received=cents(sum((a.received for a in month.assets), Decimal(0))),
        assets=[
            CheckedAssetOut(
                ticker=asset.ticker,
                projected=cents(asset.normal),
                low=cents(asset.low),
                received=cents(asset.received),
            )
            for asset in month.assets
        ],
    )


def _event_out(view: income_cases.IncomeView, unit: Decimal | None = None) -> IncomeEventOut:
    event = view.event
    return IncomeEventOut(
        id=view.id,
        pay_date=event.pay_date,
        ex_date=event.ex_date,
        ticker=event.ticker,
        kind=event.kind.value,
        amount=money_out(event.amount),
        quantity=plain(event.quantity) if event.quantity is not None else None,
        currency=event.amount.currency,
        source="auto" if view.origin == "auto" else "import" if view.import_id else "manual",
        gross_amount=cents(view.gross_amount) if view.gross_amount is not None else None,
        per_share=plain(event.per_share) if event.per_share is not None else None,
        per_unit=None if unit is None else _unit(unit),
        reimbursement=event.reimbursement,
        import_file_name=view.import_file_name,
        created_at=view.created_at,
        edited_at=view.edited_at,
    )


class CurrencyTotalOut(BaseModel):
    currency: str
    total: str
    monthly_average: str


class GroupOut(BaseModel):
    key: str
    currency: str
    total: str
    monthly_average: str
    share_pct: str
    months_paid: int
    parts: list[CodePartOut] = []  # só por ativo, num grupo de códigos (ADR 0029)


class CodeOptionOut(BaseModel):
    code: str
    main: str  # o principal em que o código conta (o mesmo, se não é agrupado)


class RollingOut(BaseModel):
    month: str
    currency: str
    amount: str
    months: int


class MonthGroupOut(BaseModel):
    month: str
    currency: str
    key: str
    amount: str


class AnalysisOut(BaseModel):
    start: str
    end: str
    months_count: int
    totals: list[CurrencyTotalOut]
    by_month: list[MonthIncomeOut]
    by_kind: list[GroupOut]
    by_class: list[GroupOut]
    # `key` vazia = ativos sem setor no cadastro.
    by_sector: list[GroupOut]
    by_ticker: list[GroupOut]
    available_kinds: list[str]
    available_classes: list[str]
    available_sectors: list[str]
    available_tickers: list[str]
    # Subscrição à parte (ADR 0029): o período em normal (`main`) e subscrição
    # (`subscription`), quanto cada código pagou e os códigos que têm provento.
    by_origin: list[GroupOut]
    by_code: list[GroupOut]
    available_codes: list[CodeOptionOut]
    # Média móvel de 12 meses de cada mês do período (meses antes do primeiro provento
    # ficam de fora); `months` < 12 no começo do histórico.
    rolling_average: list[RollingOut]
    # Com `split`: quanto cada grupo pagou em cada mês (só os meses com provento).
    month_split: list[MonthGroupOut]


def _group_out(group: analysis_cases.IncomeGroup) -> GroupOut:
    return GroupOut(
        key=group.key,
        currency=group.currency.value,
        total=money_out(group.total),
        monthly_average=money_out(group.monthly_average),
        share_pct=cents(group.share * 100),
        months_paid=group.months_paid,
        parts=_parts_out(group.parts),
    )


def _month_param(text: str | None, fallback: YearMonth) -> YearMonth:
    if text is None:
        return fallback
    try:
        return YearMonth.parse(text)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/analysis")
def analysis(  # noqa: PLR0917 - repositórios e os filtros da consulta
    user_id: CurrentUserId,
    repo: Ledger,
    income_repo: Income,
    asset_repo: Assets,
    profile_repo: Profiles,
    group_repo: Groups,
    today: Today,
    start: Annotated[str | None, Query(max_length=7)] = None,
    end: Annotated[str | None, Query(max_length=7)] = None,
    kind: Annotated[list[KindName], Query(max_length=50)] = [],  # noqa: B006 - FastAPI copia
    asset_class: Annotated[list[ClassName], Query(max_length=50)] = [],  # noqa: B006
    custom_class: Annotated[list[uuid.UUID], Query(max_length=50)] = [],  # noqa: B006
    ticker: Annotated[list[TickerFilter], Query(max_length=50)] = [],  # noqa: B006
    sector: Annotated[list[SectorFilter], Query(max_length=50)] = [],  # noqa: B006
    code: Annotated[list[TickerFilter], Query(max_length=50)] = [],  # noqa: B006
    split: analysis_cases.Split | None = None,
) -> AnalysisOut:
    """Proventos da carteira em uso com filtros (período AAAA-MM, tipo, classe, setor,
    ativo): totais e média mensal do período, mês a mês e agrupamentos. `split` divide cada
    mês por classe, tipo, setor, origem (normal x subscrição) ou código. `code` filtra pelo
    código como veio (só KNRI13), antes de juntar o recibo com o principal. A classe criada
    pela pessoa conta à parte da base: a chave dela é o id (ADR 0035). Padrão: últimos
    12 meses."""
    first, last = analysis_cases.default_period(today)
    filters = analysis_cases.IncomeFilters(
        _month_param(start, first),
        _month_param(end, last),
        kinds=frozenset(kind),
        classes=frozenset(asset_class) | {str(c) for c in custom_class},
        tickers=frozenset(t.upper() for t in ticker),
        sectors=frozenset(sector),
        codes=frozenset(t.upper() for t in code),
    )
    try:
        events = [view.event for view in income_cases.list_income(income_repo, repo, user_id)]
        pairs = {(event.ticker, event.amount.currency) for event in events}
        classes = resolve_keys(
            sorted(pairs, key=lambda p: (p[0], p[1].value)), load_classes(asset_repo, user_id)
        )
        saved = {code: row.sector for code, row in profile_repo.list_rows(user_id).items()}
        sectors = analysis_cases.resolve_sectors(classes, saved)
        groups = income_groups(group_repo, user_id, {event.ticker for event in events})
        result = analysis_cases.analyze_income(
            events, classes, filters, today, sectors=sectors, split=split, groups=groups
        )
    except analysis_cases.InvalidPeriodError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (DomainError, ArithmeticError, ValueError):
        # Dado antigo fora das regras atuais não pode virar 500 nem expor texto interno.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, _UNREADABLE) from None
    return AnalysisOut(
        start=str(result.start),
        end=str(result.end),
        months_count=result.months_count,
        totals=[
            CurrencyTotalOut(
                currency=currency.value,
                total=money_out(item.total),
                monthly_average=money_out(item.monthly_average),
            )
            for currency, item in result.totals.items()
        ],
        by_month=[
            MonthIncomeOut(
                month=str(m.month), currency=m.currency.value, amount=money_out(m.amount)
            )
            for m in result.by_month
        ],
        by_kind=[_group_out(g) for g in result.by_kind],
        by_class=[_group_out(g) for g in result.by_class],
        by_sector=[_group_out(g) for g in result.by_sector],
        by_ticker=[_group_out(g) for g in result.by_ticker],
        available_kinds=result.available_kinds,
        available_classes=result.available_classes,
        available_sectors=result.available_sectors,
        available_tickers=result.available_tickers,
        by_origin=[_group_out(g) for g in result.by_origin],
        by_code=[_group_out(g) for g in result.by_code],
        available_codes=[CodeOptionOut(code=o.code, main=o.main) for o in result.available_codes],
        rolling_average=[
            RollingOut(
                month=str(r.month),
                currency=r.currency.value,
                amount=money_out(r.amount),
                months=r.months,
            )
            for r in result.rolling_average
        ],
        month_split=[
            MonthGroupOut(
                month=str(m.month),
                currency=m.amount.currency.value,
                key=m.key,
                amount=money_out(m.amount),
            )
            for m in result.month_split
        ],
    )


def _announced_out(item: auto_cases.Announced) -> AnnouncedOut:
    found = item.announcement
    amount = None if item.amount is None else money_out(Money(item.amount, Currency.BRL))
    return AnnouncedOut(
        ticker=found.ticker,
        kind=found.kind.value,
        com_date=found.com_date,
        pay_date=found.pay_date,
        rate=plain(found.rate),
        quantity=None if item.quantity is None else plain(item.quantity),
        amount=amount,
    )


@router.get("")
def overview(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    user_id: CurrentUserId,
    repo: Ledger,
    income_repo: Income,
    group_repo: Groups,
    asset_repo: Assets,
    today: Today,
) -> IncomeOverviewOut:
    result = build_overview(repo, income_repo, group_repo, user_id, today)
    keys = resolve_keys(
        [(t.ticker, Currency(t.currency)) for t in result.tickers],
        load_classes(asset_repo, user_id),
    )
    for item in result.tickers:
        item.class_key = str(keys[item.ticker])
    return result


class RealGrowthOut(BaseModel):
    # Os 12 meses de agora (AAAA-MM); os outros são os 12 anteriores.
    first: str
    last: str
    before: str
    now: str
    pct: str
    # Corrigidos pelo IPCA para os preços de `last`.
    before_real: str
    now_real: str
    real_pct: str


@router.get("/real-growth")
def real_growth(
    user_id: CurrentUserId,
    repo: Ledger,
    income_repo: Income,
    today: Today,
    ipca: Annotated[InflationProvider | None, Depends(get_inflation_provider)],
) -> RealGrowthOut | None:
    """Os proventos em reais de 12 meses contra os 12 anteriores, descontada a inflação. Nulo
    sem 24 meses de proventos ou sem o IPCA."""
    monthly = {} if ipca is None else ipca.monthly_ipca(IPCA_START, today)
    events = [view.event for view in income_cases.list_income(income_repo, repo, user_id)]
    found = income_cases.real_growth(events, monthly, today)
    if found is None:
        return None
    return RealGrowthOut(
        first=str(found.first),
        last=str(found.last),
        before=f"{found.before:.2f}",
        now=f"{found.now:.2f}",
        pct=f"{found.pct:.1f}",
        before_real=f"{found.before_real:.2f}",
        now_real=f"{found.now_real:.2f}",
        real_pct=f"{found.real_pct:.1f}",
    )


class IncomeCutOut(BaseModel):
    ticker: str
    month: str  # AAAA-MM
    paid: str  # por cota
    usual: str  # por cota: mediana de até 6 meses antes
    pct: str


class CutsOut(BaseModel):
    items: list[IncomeCutOut]


@router.get("/cuts")
def cuts(user_id: CurrentUserId, repo: Ledger, income_repo: Income, today: Today) -> CutsOut:
    """Fundos da carteira cujo último rendimento por cota ficou bem abaixo do de costume."""
    try:
        loaded = load_portfolio(repo, user_id)
        held = {ticker: position.quantity for ticker, position in loaded.state.positions.items()}
        events = [view.event for view in income_cases.list_income(income_repo, repo, user_id)]
        found = income_cuts(at_today_shares(events, loaded.entries, held), held, today)
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível comparar os rendimentos com os dados salvos.",
        ) from None
    return CutsOut(
        items=[
            IncomeCutOut(
                ticker=cut.ticker,
                month=str(cut.month),
                paid=str(cut.paid),
                usual=str(cut.usual),
                pct=str(cut.pct),
            )
            for cut in found
        ]
    )


def build_overview(
    repo: LedgerRepository,
    income_repo: IncomeRepository,
    group_repo: AssetGroupRepository,
    user_id: uuid.UUID,
    today: date,
) -> IncomeOverviewOut:
    """A resposta de `GET /income`; a visão compartilhada usa a mesma, com os repositórios
    do dono (`routes/shares.py`)."""
    try:
        views = income_cases.list_income(income_repo, repo, user_id)
        loaded = load_portfolio(repo, user_id)
        state = loaded.state
        costs = {ticker: position.total_cost for ticker, position in state.positions.items()}
        quantities = {ticker: position.quantity for ticker, position in state.positions.items()}
        announced = auto_cases.list_announced(income_repo, user_id, quantities, today=today)
        codes = {view.event.ticker for view in views} | set(costs)
        recorded = [view.event for view in views if view.origin != "auto"]
        estimated = [view.event for view in views if view.origin == "auto"]
        units = per_unit([view.event for view in views], loaded.entries)
        projection = income_cases.load_projection(
            Upcoming(
                recorded,
                estimated,
                [item.event for item in announced if item.event is not None],
            ),
            loaded.entries,
            quantities,
            today,
        )
        data = income_cases.income_overview(
            recorded,
            costs,
            today,
            estimated=estimated,
            groups=income_groups(group_repo, user_id, codes),
            rescaled=at_today_shares([view.event for view in views], loaded.entries, quantities),
        )
    except (DomainError, ArithmeticError):
        # Dado antigo fora das regras atuais não pode travar a tela inteira com um 500.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar os proventos com os dados salvos.",
        ) from None
    return IncomeOverviewOut(
        summary=[
            IncomeSummaryOut(
                currency=item.currency,
                total=money_out(item.total),
                last_12_months=money_out(item.last_12_months),
                monthly_average=money_out(item.monthly_average),
                average_months=item.average_months,
                this_month=money_out(item.this_month),
                previous_month=money_out(item.previous_month),
                upcoming=money_out(item.upcoming),
                estimated_total=money_out(item.estimated_total),
                estimated_12_months=money_out(item.estimated_12_months),
                estimated_this_month=money_out(item.estimated_this_month),
            )
            for item in data.summaries.values()
        ],
        months=[
            MonthIncomeOut(month=str(m.month), currency=m.currency, amount=money_out(m.amount))
            for m in data.months
        ],
        tickers=[
            TickerIncomeOut(
                ticker=t.ticker,
                currency=t.currency,
                last_12_months=money_out(t.last_12_months),
                total=money_out(t.total),
                current_12_months=money_out(t.current_12_months),
                yield_on_cost=pct_out(t.yield_on_cost),
                parts=_parts_out(t.parts),
            )
            for t in data.tickers
        ],
        events=[_event_out(view, unit) for view, unit in zip(views, units, strict=True)],
        announced=[_announced_out(item) for item in announced],
        outlook=[_outlook_out(m, c) for c, found in projection.items() for m in found.months],
        this_month=[_outlook_out(found.this_month, c) for c, found in projection.items()],
        checked=[_checked_out(m, c) for c, found in projection.items() for m in found.checked],
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)])
def create_income(
    body: IncomeIn, user_id: CurrentUserId, repo: Ledger, income_repo: Income, audit_repo: Audit
) -> CreatedOut:
    try:
        event = body.to_event(repo, user_id)
        return CreatedOut(
            id=income_cases.create_income(income_repo, repo, audit_repo, user_id, event)
        )
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_income(
    event_id: str, user_id: CurrentUserId, repo: Ledger, income_repo: Income, audit_repo: Audit
) -> Response:
    try:
        parsed = uuid.UUID(event_id)
        income_cases.delete_income(income_repo, repo, audit_repo, user_id, parsed)
    except (ValueError, income_cases.IncomeNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{event_id}", dependencies=[Depends(require_web_client)])
def update_income(  # noqa: PLR0917 - corpo, sessão e repositórios
    event_id: str,
    body: IncomeIn,
    user_id: CurrentUserId,
    repo: Ledger,
    income_repo: Income,
    audit_repo: Audit,
) -> CreatedOut:
    """Corrige um provento (manual ou do arquivo); o id não muda."""
    try:
        parsed = uuid.UUID(event_id)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    try:
        event = body.to_event(repo, user_id)
        income_cases.update_income(income_repo, repo, audit_repo, user_id, parsed, event)
    except income_cases.IncomeNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except income_cases.EstimatedIncomeError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return CreatedOut(id=parsed)


class ExDateIn(BaseModel):
    ex_date: date


@router.put(
    "/{event_id}/ex-date",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def set_ex_date(  # noqa: PLR0917 - corpo, sessão e repositórios
    event_id: str,
    body: ExDateIn,
    user_id: CurrentUserId,
    repo: Ledger,
    income_repo: Income,
    audit_repo: Audit,
) -> Response:
    """Só a data com de um provento recebido (o extrato da B3 não a traz)."""
    try:
        parsed = uuid.UUID(event_id)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    try:
        income_cases.set_ex_date(income_repo, repo, audit_repo, user_id, parsed, body.ex_date)
    except income_cases.IncomeNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except income_cases.EstimatedIncomeError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


_PROVIDER: B3IncomeProvider | None = None
_PROVIDER_LOCK = threading.Lock()
_ARITHMETIC = "Não foi possível calcular os proventos estimados."


def get_income_provider() -> AnnouncementProvider:
    """Um por processo, criado na primeira busca (substituível nos testes): o cache de
    respostas da B3 vale para todos."""
    global _PROVIDER  # noqa: PLW0603 - cliente HTTP, executor e cache reaproveitados
    with _PROVIDER_LOCK:
        if _PROVIDER is None:
            _PROVIDER = B3IncomeProvider()
        return _PROVIDER


class AutoSyncOut(BaseModel):
    created: int
    updated: int
    removed: int
    already: int
    without_position: int
    dated: int = 0  # proventos do extrato que ganharam a data com
    upcoming: int
    ignored: int
    failed: list[str]


def _sources(session: Session, portfolio_id: uuid.UUID) -> auto_cases.Sources:
    return auto_cases.Sources(
        LedgerRepository(session, portfolio_id),
        IncomeRepository(session, portfolio_id),
        AssetRepository(session),
    )


def _run_sync(
    factory: sessionmaker[Session],
    provider: AnnouncementProvider,
    user_id: uuid.UUID,
    header: str | None,
    current: date,
) -> auto_cases.SyncResult:
    """Três fases: ler os códigos (transação curta), buscar na B3 sem conexão aberta e
    gravar numa transação nova sob a trava da pessoa. A carteira é conferida de novo na
    gravação (apagada no meio: 404)."""
    with transaction(factory) as session:
        portfolio_id = resolve_portfolio(PortfolioRepository(session), user_id, header)
        wanted = auto_cases.wanted_codes(_sources(session, portfolio_id), user_id)
    fetched = provider.announcements(companies=wanted.companies, funds=wanted.funds)
    with transaction(factory) as session:
        # A trava antes da conferência: carteira apagada no meio dá 404, não 200 vazio.
        LedgerRepository(session, None).lock_user(user_id)
        portfolio_id = resolve_portfolio(PortfolioRepository(session), user_id, header)
        result = auto_cases.sync_income(
            _sources(session, portfolio_id), user_id, fetched, today=current
        )
        if result.changed:
            AuditRepository(session).record(
                user_id,
                "income.auto_synced",
                f"B3: {plural.count(result.created, 'novo')}, "
                f"{plural.count(result.updated, 'atualizado')}, "
                f"{plural.count(result.removed, 'removido')}, {result.dated} com data com",
            )
    return result


@router.post("/auto-sync", dependencies=[Depends(require_web_client)])
def auto_sync(  # noqa: PLR0917 - sessão, provedor, trava e data injetados
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    provider: Annotated[AnnouncementProvider, Depends(get_income_provider)],
    gate: Annotated[ReportGate, Depends(get_income_sync_gate)],
    current: Today,
    x_carteira_portfolio: PortfolioHeader = None,
) -> AutoSyncOut:
    """Proventos estimados a partir dos anúncios públicos da B3 (ADR 0011), para a
    carteira em uso. Só os códigos de 4 letras das empresas e fundos saem; o valor é a
    quantidade na data com vezes o valor anunciado (JCP com o IRRF pela maior alíquota
    entre a da aprovação e a do pagamento; dúvida 20).
    Sem conexão com o banco presa durante a chamada à B3."""
    try:
        with gate.slot(user_id):
            result = _run_sync(factory, provider, user_id, x_carteira_portfolio, current)
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A busca de proventos já está rodando."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except ArithmeticError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, _ARITHMETIC) from None
    return AutoSyncOut(
        created=result.created,
        updated=result.updated,
        removed=result.removed,
        already=result.already,
        without_position=result.without_position,
        dated=result.dated,
        upcoming=result.upcoming,
        ignored=result.ignored,
        failed=result.failed,
    )


CHECK_DISCLAIMER = (
    "Conferência com o histórico do Yahoo Finance: nada muda até você pedir. O "
    "lançado é o valor recebido (JCP líquido do imposto retido) e o Yahoo pode trazer o "
    "bruto. Em dólar, o valor pelo Yahoo já desconta os 30% que os EUA retêm de quem mora "
    "no Brasil; a corretora pode ter retido outro valor. O pareamento é pela data. Confira "
    "no informe da corretora."
)


class CheckItemOut(BaseModel):
    ticker: str
    currency: str
    status: Literal["missing", "extra", "different"]
    ex_date: date | None
    pay_date: date | None
    quantity: str | None
    per_share: str | None
    expected: str | None
    recorded: str | None
    gross: str | None  # em dólar: antes dos 30% retidos nos EUA (`expected` é o líquido)
    fix_id: str | None  # lançado à mão com total fixo que pode virar por cota (ADR 0025)


class DateChangeOut(BaseModel):
    """A data com que o Yahoo explica para lançamentos reais sem ela (o valor escolhe a data)."""

    ids: list[str]  # os lançamentos do pagamento: a pessoa aceita todos ou nenhum
    ticker: str
    currency: str
    pay_date: date
    com_date: date  # proposta
    ex_date: date  # do provedor; a data com é o último pregão antes dela
    quantity: str  # em carteira na data com
    per_share: str
    expected: str
    gross: str | None  # em dólar, quando o lançado bate com o líquido dos 30%
    recorded: str


class IncomeCheckOut(BaseModel):
    start: date
    items: list[CheckItemOut]
    dates: list[DateChangeOut]
    checked: list[str]
    failed: list[str]
    skipped: list[str]
    disclaimer: str


def get_dividend_provider() -> DividendHistoryProvider:
    """Proventos por ação do Yahoo (o mesmo provedor das cotações; substituível nos testes)."""
    return yahoo_provider()


@lru_cache(maxsize=1)
def _massive(key: SecretStr) -> MassivePaymentDateProvider:
    """Um por processo (guarda o cache)."""
    return MassivePaymentDateProvider(key)


def get_payment_date_provider(request: Request) -> PaymentDateProvider | None:
    """Dia do pagamento nos EUA; `None` sem `MASSIVE_API_KEY` (nada sai)."""
    settings: Settings = request.app.state.settings
    key = settings.massive_api_key
    return _massive(key) if key.get_secret_value() else None


def _check_item_out(item: CheckItem) -> CheckItemOut:
    return CheckItemOut(
        ticker=item.ticker,
        currency=item.currency.value,
        status=item.status.value,
        ex_date=item.ex_date,
        pay_date=item.pay_date,
        quantity=None if item.quantity is None else plain(item.quantity),
        per_share=None if item.per_share is None else plain(item.per_share),
        expected=None if item.expected is None else money_out(item.expected),
        recorded=None if item.recorded is None else money_out(item.recorded),
        gross=None if item.gross is None else money_out(item.gross),
        fix_id=None if item.fix_id is None else str(item.fix_id),
    )


def _date_change_out(change: check_cases.DateChange) -> DateChangeOut:
    proposal = change.proposal
    return DateChangeOut(
        ids=[str(id_) for id_ in change.ids],
        ticker=proposal.ticker,
        currency=proposal.currency.value,
        pay_date=proposal.pay_date,
        com_date=change.com_date,
        ex_date=proposal.ex_date,
        quantity=plain(proposal.quantity),
        per_share=plain(proposal.per_share),
        expected=money_out(proposal.expected),
        gross=None if proposal.gross is None else money_out(proposal.gross),
        recorded=money_out(proposal.recorded),
    )


@contextmanager
def _check_slot(gate: ReportGate, user_id: uuid.UUID) -> Iterator[None]:
    """Uma conferência por pessoa de cada vez, com os erros já em respostas da API."""
    try:
        with gate.slot(user_id):
            yield
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A conferência já está rodando."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível conferir os proventos com os dados salvos.",
        ) from None


def _period(months: int, start: date | None, end: date | None, today: date) -> check_cases.Period:
    """As datas vêm as duas ou nenhuma, em ordem, sem passar de hoje nem do teto de meses."""
    if start is None and end is None:
        return check_cases.Period(months)
    oldest = YearMonth.from_date(today).shift(1 - check_cases.MAX_MONTHS).first_day()
    if start is None or end is None or not oldest <= start <= min(end, today):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Escolha o começo e o fim, em ordem, a partir de até 20 anos atrás.",
        )
    return check_cases.Period(months, start, min(end, today))


@router.get("/yahoo-check", dependencies=[Depends(require_web_client)])
def yahoo_check(  # noqa: PLR0917 - sessão, provedor, trava, data e período
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    provider: Annotated[DividendHistoryProvider, Depends(get_dividend_provider)],
    gate: Annotated[ReportGate, Depends(get_income_check_gate)],
    today: Today,
    months: Annotated[int, Query(ge=1, le=check_cases.MAX_MONTHS)] = 24,
    start: date | None = None,
    end: date | None = None,
    x_carteira_portfolio: PortfolioHeader = None,
) -> IncomeCheckOut:
    """Diferenças entre os proventos lançados e os do Yahoo (só leitura, opt-in pelo
    clique). Lê numa transação curta e chama o Yahoo sem conexão do banco aberta. Com
    `start` e `end`, só essas datas (`months` não conta)."""
    period = _period(months, start, end, today)
    with _check_slot(gate, user_id):
        with transaction(factory) as session:
            portfolio_id = resolve_portfolio(
                PortfolioRepository(session), user_id, x_carteira_portfolio
            )
            data = check_cases.load_check_input(
                LedgerRepository(session, portfolio_id),
                IncomeRepository(session, portfolio_id),
                user_id,
                today=today,
                period=period,
            )
        result = check_cases.check_income(data, provider, today=today)
    return IncomeCheckOut(
        start=result.start,
        items=[_check_item_out(item) for item in result.items],
        dates=[_date_change_out(change) for change in result.dates],
        checked=result.checked,
        failed=result.failed,
        skipped=result.skipped,
        disclaimer=CHECK_DISCLAIMER,
    )


class DatedIn(BaseModel):
    id: uuid.UUID
    com_date: date


class HistoryIn(BaseModel):
    """O que gravar da conferência: pelo menos uma das três coisas."""

    months: Annotated[int, Field(ge=1, le=check_cases.MAX_MONTHS)]
    start: date | None = None  # com `end`: só essas datas
    end: date | None = None
    add_missing: bool = False
    # Só os que a pessoa viu e escolheu (`fix_id` da conferência).
    fix: Annotated[list[uuid.UUID], Field(max_length=1000)] = Field(default_factory=list)
    # Lançamentos reais que ganham a data com proposta: o id e a data que a pessoa viu em
    # `dates`. O servidor recalcula e só grava se a proposta de agora for a mesma.
    dated: Annotated[list[DatedIn], Field(max_length=1000)] = Field(default_factory=list)

    @model_validator(mode="after")
    def something_to_do(self) -> "HistoryIn":
        if not (self.add_missing or self.fix or self.dated):
            raise ValueError("Escolha o que acertar.")
        if self.dated and (self.add_missing or self.fix):
            raise ValueError("Complete as datas com separado do resto.")
        return self


class HistoryOut(BaseModel):
    created: int
    removed: int
    corrected: int
    dated: int  # lançamentos reais que ganharam a data com
    failed: list[str]  # ativos sem resposta agora: nada mudou neles
    skipped: list[str]  # além do teto de ativos por pedido


@router.post("/yahoo-check", dependencies=[Depends(require_web_client)])
def apply_yahoo_history(  # noqa: PLR0917 - corpo, sessão, provedores, trava e data
    body: HistoryIn,
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    provider: Annotated[DividendHistoryProvider, Depends(get_dividend_provider)],
    payments: Annotated[PaymentDateProvider | None, Depends(get_payment_date_provider)],
    gate: Annotated[ReportGate, Depends(get_income_check_gate)],
    today: Today,
    x_carteira_portfolio: PortfolioHeader = None,
) -> HistoryOut:
    """Grava o que a conferência achou (ADR 0025): o que falta entra estimado por cota e os
    lançados à mão escolhidos, de total fixo, viram por cota. Três fases, como a busca na B3: lê,
    pergunta ao Yahoo sem conexão aberta e, sob a trava da pessoa, lê de novo e grava."""
    period = _period(body.months, body.start, body.end, today)

    def load(stores: estimate_cases.Stores) -> check_cases.CheckInput:
        return check_cases.load_check_input(
            stores.ledger, stores.income, user_id, today=today, period=period
        )

    def stores_of(session: Session) -> estimate_cases.Stores:
        portfolio_id = resolve_portfolio(
            PortfolioRepository(session), user_id, x_carteira_portfolio
        )
        return estimate_cases.Stores(
            LedgerRepository(session, portfolio_id),
            IncomeRepository(session, portfolio_id),
            AssetRepository(session),
        )

    with _check_slot(gate, user_id):
        with transaction(factory) as session:
            data = load(stores_of(session))
        dividends = check_cases.fetch(data, provider, today=today)
        paid = (
            check_cases.fetch_payment_dates(data, dividends, payments, today=today)
            if body.add_missing
            else {}
        )
        with transaction(factory) as session:
            # A trava antes da conferência: carteira apagada no meio dá 404, não 200 vazio.
            LedgerRepository(session, None).lock_user(user_id)
            stores = stores_of(session)
            result = estimate_cases.apply_history(
                stores,
                user_id,
                load(stores),
                dividends,
                add_missing=body.add_missing,
                fix=set(body.fix),
                dated={item.id: item.com_date for item in body.dated},
                paid=paid,
            )
            if result.changed:
                AuditRepository(session).record(
                    user_id,
                    "income.history_applied",
                    f"Yahoo: {plural.count(result.created, 'estimado')}, "
                    f"{plural.count(result.removed, 'removido')}, "
                    f"{plural.count(result.corrected, 'corrigido')}, {result.dated} com data com",
                )
    return HistoryOut(
        created=result.created,
        removed=result.removed,
        corrected=result.corrected,
        dated=result.dated,
        failed=result.failed,
        skipped=result.skipped,
    )
