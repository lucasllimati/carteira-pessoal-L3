"""Renda fixa e outros: investimentos acompanhados pelo valor e seus movimentos.

Sempre do usuário da sessão. Investimento ou movimento de outra pessoa (ou id
inválido) = 404. O que veio do extrato, excluído, fica lembrado: importar de novo não o traz.

Lista e detalhe trazem a projeção na curva (estimativa bruta, antes do IR) de quem tem
indexador e, com `?quotes=true` (opt-in de cotações), o valor de hoje do título do
Tesouro ligado, pelo PU de resgate público (ADR 0020).
"""

import uuid
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    AuditRepository,
    HoldingRepository,
    IndexRateRepository,
    LedgerRepository,
)
from carteira.api.custom_class_out import CustomClassRef, custom_ref
from carteira.api.deps import (
    CurrentPortfolio,
    CurrentUserId,
    MainPortfolio,
    Today,
    assets,
    audit,
    get_fund_quota_provider,
    get_inflation_provider,
    get_rate_provider,
    get_selic_provider,
    get_treasury_provider,
    holdings,
    index_rates,
    ledger,
    require_web_client,
)
from carteira.api.formatting import money_out, pct_out
from carteira.application import benchmark, box_split
from carteira.application import fixed_income as curve
from carteira.application import holdings as cases
from carteira.application.allocation import load_classes
from carteira.application.redeem_order import Candidate, Missing, redeem_order
from carteira.domain.benchmark import Comparison, RateProvider, SelicProvider
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.fixed_income import (
    Indexer,
    IndexKind,
    TreasuryBond,
    TreasuryKey,
    TreasuryPrice,
    TreasuryPriceProvider,
)
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind, MonthYield
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.custom_classes import ClassNotFoundError, PersonClasses
from carteira.domain.portfolio.fund_quota import FundQuota, FundQuotaProvider, fund_value
from carteira.domain.tax.fixed_income import NetEstimate, TaxRegime
from carteira.domain.tax.pension import PensionPlan, PensionRegime

router = APIRouter(prefix="/holdings", tags=["renda fixa e outros"])
Holdings = Annotated[HoldingRepository, Depends(holdings)]
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
Assets = Annotated[AssetRepository, Depends(assets)]
IndexRates = Annotated[IndexRateRepository, Depends(index_rates)]
Rates = Annotated[RateProvider | None, Depends(get_rate_provider)]
Selic = Annotated[SelicProvider | None, Depends(get_selic_provider)]
Ipca = Annotated[curve.InflationProvider | None, Depends(get_inflation_provider)]
Treasury = Annotated[TreasuryPriceProvider, Depends(get_treasury_provider)]
Quotas = Annotated[FundQuotaProvider, Depends(get_fund_quota_provider)]
Quotes = Annotated[bool, Query(description="Preço do Tesouro (arquivo público inteiro)")]
_NOT_FOUND = "Investimento não encontrado."
_SERIES_MONTHS = 24
_HUNDREDTH = Decimal("0.01")

ClassName = Literal[
    "acoes",
    "fiis",
    "etfs",
    "bdrs",
    "stocks",
    "etfs_exterior",
    "reits",
    "renda_fixa",
    "tesouro",
    "fundos",
    "cripto",
    "caixa",
    "outros",
]


class FirstEntryIn(BaseModel):
    entry_date: date
    kind: Literal["deposit", "balance"] = "deposit"
    amount: Decimal = Field(ge=0, max_digits=20, decimal_places=2)


IndexName = Literal["prefixed", "cdi", "ipca", "selic"]
BondName = Literal[
    "selic",
    "prefixado",
    "prefixado_juros",
    "ipca",
    "ipca_juros",
    "igpm_juros",
    "renda_mais",
    "educa_mais",
]


class IndexerIn(BaseModel):
    """prefixed: % a.a.; cdi: % do CDI; ipca: IPCA + % a.a.; selic: Selic + % a.a."""

    kind: IndexName
    rate: Decimal = Field(ge=0, le=300, max_digits=9, decimal_places=4)


class TreasuryIn(BaseModel):
    """Título do Tesouro Direto (o vencimento é `maturity_date`) e quantidade."""

    bond: BondName
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class FundIn(BaseModel):
    """O fundo no informe diário da CVM e quantas cotas a pessoa tem."""

    cnpj: str = Field(min_length=14, max_length=20)
    quotas: Decimal = Field(gt=0, max_digits=28, decimal_places=10)


class HoldingIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    asset_class: ClassName
    currency: Literal["BRL", "USD"] = "BRL"
    institution: str | None = Field(default=None, max_length=200)
    is_emergency_reserve: bool = False
    maturity_date: date | None = None
    rate_label: str | None = Field(default=None, max_length=40)
    indexer: IndexerIn | None = None
    treasury: TreasuryIn | None = None
    tax_regime: Literal["regressive", "exempt", "flat"] | None = None
    pension_plan: Literal["pgbl", "vgbl"] | None = None
    pension_regime: Literal["progressive", "regressive"] | None = None
    fund: FundIn | None = None
    first_entry: FirstEntryIn | None = None
    # Classe criada pela pessoa (ADR 0035); `asset_class` é a base dela. Fora do pedido, a
    # edição mantém a que estava; nula, tira.
    custom_class_id: uuid.UUID | None = None
    # Caixinha (ADR 0053). Fora do pedido, a edição mantém; descrição vazia apaga.
    is_box: bool | None = None
    description: str | None = Field(default=None, max_length=400)

    def to_draft(self) -> cases.HoldingDraft:
        return cases.HoldingDraft(
            name=self.name,
            asset_class=AssetClass(self.asset_class),
            currency=Currency(self.currency),
            institution=self.institution,
            is_emergency_reserve=self.is_emergency_reserve,
            maturity_date=self.maturity_date,
            rate_label=self.rate_label,
            indexer=(
                None
                if self.indexer is None
                else Indexer(IndexKind(self.indexer.kind), self.indexer.rate)
            ),
            treasury=(
                None
                if self.treasury is None
                else (TreasuryBond(self.treasury.bond), self.treasury.quantity)
            ),
            tax_regime=None if self.tax_regime is None else TaxRegime(self.tax_regime),
            pension_plan=None if self.pension_plan is None else PensionPlan(self.pension_plan),
            pension_regime=(
                None if self.pension_regime is None else PensionRegime(self.pension_regime)
            ),
            fund=None if self.fund is None else (self.fund.cnpj, self.fund.quotas),
            custom_class_id=self.custom_class_id,
            keep_custom_class="custom_class_id" not in self.model_fields_set,
            is_box=self.is_box,
            description=self.description,
        )


class EntryIn(BaseModel):
    entry_date: date
    kind: Literal["deposit", "withdrawal", "balance", "close"]
    amount: Decimal = Field(ge=0, max_digits=20, decimal_places=2)


class RedeemIn(BaseModel):
    on: date
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)


class BoxPartIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    amount: Decimal


class SplitIn(BaseModel):
    total: Decimal  # quanto há na caixinha hoje
    parts: list[BoxPartIn] = Field(min_length=1, max_length=box_split.MAX_PARTS)


class IndexerOut(BaseModel):
    kind: str
    rate: str


class TreasuryOut(BaseModel):
    bond: str
    quantity: str


class NetOut(BaseModel):
    """Resgate total estimado: IOF e IR retidos e o líquido (caso rf-001)."""

    iof: str
    income_tax: str
    net: str


class ProjectionOut(BaseModel):
    """Estimativa bruta pela premissa (ver `PremisesOut`) e, com a tributação, o líquido."""

    value_today: str | None
    at_maturity: str | None
    annual_pct: str | None
    net_today: NetOut | None = None
    net_at_maturity: NetOut | None = None


class TreasuryQuoteOut(BaseModel):
    """Valor de hoje = PU de resgate do Tesouro Transparente x quantidade."""

    value: str
    unit_price: str
    rate: str | None
    base_date: date


class FundOut(BaseModel):
    cnpj: str
    quotas: str


class FundQuoteOut(BaseModel):
    """Valor = cota publicada pela CVM x quantidade de cotas, antes do IR."""

    value: str
    quota: str
    base_date: date


class RedeemPartOut(NetOut):
    gross: str


class NextDropOut(BaseModel):
    day: date
    saving: str


class CandidateOut(BaseModel):
    id: uuid.UUID
    name: str
    is_emergency_reserve: bool
    maturity_date: date | None
    source: Literal["treasury", "curve", "balance"]
    total: RedeemPartOut
    tax_pct: str
    next_drop: NextDropOut | None
    take: RedeemPartOut | None


class UnknownTaxOut(BaseModel):
    id: uuid.UUID
    name: str
    reason: Missing


class RedeemOrderOut(BaseModel):
    items: list[CandidateOut]
    unknown: list[UnknownTaxOut]
    missing: str


class PremisesOut(BaseModel):
    cdi_annual_pct: str | None
    cdi_days: int
    ipca_12m_pct: str | None
    ipca_until: str | None
    selic_annual_pct: str | None = None
    selic_days: int = 0


class HoldingOut(BaseModel):
    id: uuid.UUID
    name: str
    asset_class: str
    custom_class: CustomClassRef | None = None
    currency: str
    institution: str | None
    is_emergency_reserve: bool
    imported: bool
    current_value: str
    deposits: str
    withdrawals: str
    yield_amount: str
    yield_pct: str | None
    as_of: date | None
    closed: bool
    entries: int
    incomplete: bool  # resgate sem aplicação conhecida: rendimento desconhecido
    maturity_date: date | None
    rate_label: str | None
    indexer: IndexerOut | None = None
    treasury: TreasuryOut | None = None
    tax_regime: str | None = None
    pension_plan: str | None = None
    pension_regime: str | None = None
    projection: ProjectionOut | None = None  # só na lista e no detalhe
    treasury_quote: TreasuryQuoteOut | None = None  # só com ?quotes=true
    fund: FundOut | None = None
    fund_quote: FundQuoteOut | None = None  # só com ?quotes=true
    is_box: bool = False
    description: str | None = None


class EntryOut(BaseModel):
    id: uuid.UUID
    entry_date: date
    kind: str
    amount: str
    imported: bool
    created_at: datetime


class MonthYieldOut(BaseModel):
    month: str
    amount: str
    pct: str | None
    known: bool


class ComparisonOut(BaseModel):
    """Rendimento contra o CDI nos mesmos dias (de um saldo informado a outro)."""

    start: date
    end: date
    yield_pct: str
    cdi_pct: str
    pct_of_cdi: str | None


class HoldingVsCdiOut(BaseModel):
    last: ComparisonOut | None  # o período mais recente entre saldos
    twelve_months: ComparisonOut | None  # períodos que terminam nos últimos 365 dias


class GrowthPointOut(BaseModel):
    day: date
    value: str


class RealPointOut(GrowthPointOut):
    source: Literal["balance", "treasury"]
    projected: str | None  # a curva no mesmo dia (nula depois do vencimento)
    gap: str | None  # real menos projetado
    gap_pct: str | None


class GrowthOut(BaseModel):
    """Curva da taxa combinada desde a aplicação e os valores reais, para comparar."""

    today: date  # depois deste dia, os pontos são projeção
    points: list[GrowthPointOut]
    reals: list[RealPointOut]
    # Preço de resgate do Tesouro no fim de cada mês (só com o opt-in e título ligado).
    market: list[RealPointOut]


class HoldingDetailOut(BaseModel):
    holding: HoldingOut
    entries: list[EntryOut]
    monthly: list[MonthYieldOut]
    # Só em reais e com saldos informados; nulo se o CDI não estiver disponível.
    vs_cdi: HoldingVsCdiOut | None = None
    # Premissas da projeção (só quando algum indexador as usa).
    premises: PremisesOut | None = None
    growth: GrowthOut | None = None  # só com indexador


class CreatedOut(BaseModel):
    id: uuid.UUID


def holding_out(view: cases.HoldingView) -> HoldingOut:
    summary = view.summary
    return HoldingOut(
        id=view.id,
        name=view.name,
        asset_class=view.asset_class.value,
        custom_class=custom_ref(view.custom_class),
        currency=view.currency.value,
        institution=view.institution,
        is_emergency_reserve=view.is_emergency_reserve,
        imported=view.imported,
        current_value=money_out(summary.current_value),
        deposits=money_out(summary.deposits),
        withdrawals=money_out(summary.withdrawals),
        yield_amount=money_out(summary.yield_amount),
        yield_pct=pct_out(summary.yield_pct),
        as_of=summary.as_of,
        closed=summary.closed,
        entries=len(view.entries),
        incomplete=summary.incomplete,
        maturity_date=view.maturity_date,
        rate_label=view.rate_label,
        indexer=(
            None
            if view.indexer is None
            else IndexerOut(
                kind=view.indexer.kind.value,
                rate=format(view.indexer.rate.normalize(), "f"),
            )
        ),
        treasury=(
            None
            if view.treasury is None
            else TreasuryOut(
                bond=view.treasury[0].value, quantity=str(view.treasury[1].quantize(_HUNDREDTH))
            )
        ),
        tax_regime=None if view.tax_regime is None else view.tax_regime.value,
        pension_plan=None if view.pension_plan is None else view.pension_plan.value,
        pension_regime=None if view.pension_regime is None else view.pension_regime.value,
        fund=(
            None
            if view.fund is None
            else FundOut(cnpj=view.fund[0], quotas=format(view.fund[1].normalize(), "f"))
        ),
        is_box=view.is_box,
        description=view.description,
    )


def _with_curve(
    view: cases.HoldingView,
    found: curve.Premises,
    prices: Mapping[TreasuryKey, TreasuryPrice],
    today: date,
    quotas: Mapping[str, FundQuota],
) -> HoldingOut:
    out = holding_out(view)
    projected = curve.projection(view, found, today)
    if projected is not None:
        out.projection = ProjectionOut(
            value_today=None if projected.value_today is None else money_out(projected.value_today),
            at_maturity=None if projected.at_maturity is None else money_out(projected.at_maturity),
            annual_pct=pct_out(projected.annual_pct),
            net_today=_net_out(projected.net_today),
            net_at_maturity=_net_out(projected.net_at_maturity),
        )
    quote = curve.treasury_quote(view, prices)
    if quote is not None:
        out.treasury_quote = TreasuryQuoteOut(
            value=money_out(quote.value),
            unit_price=money_out(Money(quote.price.redemption_price, Currency.BRL)),
            rate=pct_out(quote.price.redemption_rate),
            base_date=quote.price.base_date,
        )
    if view.fund is not None and (quota := quotas.get(view.fund[0])) is not None:
        out.fund_quote = FundQuoteOut(
            value=money_out(fund_value(quota.value, view.fund[1])),
            quota=format(quota.value.normalize(), "f"),
            base_date=quota.base_date,
        )
    return out


def _real_out(real: curve.Real) -> RealPointOut:
    return RealPointOut(
        day=real.day,
        value=money_out(real.value),
        source="treasury" if real.from_treasury else "balance",
        projected=None if real.projected is None else money_out(real.projected),
        gap=None if real.gap is None else money_out(real.gap),
        gap_pct=pct_out(real.gap_pct),
    )


def _growth_out(found: curve.Growth | None, today: date) -> GrowthOut | None:
    if found is None:
        return None
    return GrowthOut(
        today=today,
        points=[GrowthPointOut(day=day, value=money_out(value)) for day, value in found.points],
        reals=[_real_out(real) for real in found.reals],
        market=[_real_out(real) for real in found.market],
    )


def _part_out(found: NetEstimate) -> RedeemPartOut:
    return RedeemPartOut(
        gross=f"{found.gross:.2f}",
        iof=f"{found.iof:.2f}",
        income_tax=f"{found.income_tax:.2f}",
        net=f"{found.net:.2f}",
    )


def _candidate_out(item: Candidate) -> CandidateOut:
    drop = item.next_drop
    return CandidateOut(
        id=item.id,
        name=item.name,
        is_emergency_reserve=item.is_emergency_reserve,
        maturity_date=item.maturity_date,
        source=item.source.value,
        total=_part_out(item.estimate),
        tax_pct=f"{item.tax_pct:.2f}",
        next_drop=None if drop is None else NextDropOut(day=drop.day, saving=f"{drop.saving:.2f}"),
        take=None if item.take is None else _part_out(item.take),
    )


def _net_out(found: NetEstimate | None) -> NetOut | None:
    if found is None:
        return None
    brl = Currency.BRL
    return NetOut(
        iof=money_out(Money(found.iof, brl)),
        income_tax=money_out(Money(found.income_tax, brl)),
        net=money_out(Money(found.net, brl)),
    )


def premises_out(found: curve.Premises) -> PremisesOut | None:
    annual = (found.cdi_annual_pct, found.ipca_12m_pct, found.selic_annual_pct)
    if all(pct is None for pct in annual):
        return None
    return PremisesOut(
        cdi_annual_pct=pct_out(found.cdi_annual_pct),
        cdi_days=found.cdi_days,
        ipca_12m_pct=pct_out(found.ipca_12m_pct),
        ipca_until=None if found.ipca_until is None else str(found.ipca_until),
        selic_annual_pct=pct_out(found.selic_annual_pct),
        selic_days=found.selic_days,
    )


def _prices(
    views: list[cases.HoldingView], provider: TreasuryPriceProvider, *, quotes: bool
) -> Mapping[TreasuryKey, TreasuryPrice]:
    """Só com o opt-in e só se algum investimento tem título ligado."""
    if not quotes or not any(view.treasury is not None for view in views):
        return {}
    return provider.prices()


def _quotas(
    views: list[cases.HoldingView], provider: FundQuotaProvider, *, quotes: bool
) -> Mapping[str, FundQuota]:
    """Só com o opt-in e só se algum investimento tem o fundo ligado."""
    if not quotes or not any(view.fund is not None for view in views):
        return {}
    return provider.quotas()


def comparison_out(item: Comparison | None) -> ComparisonOut | None:
    if item is None:
        return None
    return ComparisonOut(
        start=item.start,
        end=item.end,
        yield_pct=pct_out(item.yield_pct) or "0.00",
        cdi_pct=pct_out(item.benchmark_pct) or "0.00",
        pct_of_cdi=pct_out(item.pct_of_benchmark),
    )


def vs_cdi_out(item: benchmark.HoldingVsCdi | None) -> HoldingVsCdiOut | None:
    if item is None or (item.last is None and item.twelve_months is None):
        return None
    return HoldingVsCdiOut(
        last=comparison_out(item.last), twelve_months=comparison_out(item.twelve_months)
    )


def rates_for(
    repo: IndexRateRepository, provider: RateProvider | None, today: date
) -> benchmark.RatesFor:
    return lambda start, end: benchmark.cdi_rates(repo, provider, start, end, today)


def selic_for(
    repo: IndexRateRepository, provider: SelicProvider | None, today: date
) -> benchmark.RatesFor:
    return lambda start, end: benchmark.selic_rates(repo, provider, start, end, today)


def month_yield_out(item: MonthYield) -> MonthYieldOut:
    return MonthYieldOut(
        month=str(item.month),
        amount=money_out(item.amount),
        pct=pct_out(item.pct),
        known=item.known,
    )


def _parse_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None


def _unprocessable(exc: DomainError) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


_RESERVE_ONLY_IN_MAIN = (
    "A reserva de emergência fica só na carteira principal. Use a principal para marcar "
    "este investimento como reserva."
)


def _reserve_only_in_main(body: "HoldingIn", portfolio_id: object, main_id: object) -> None:
    """A tela da reserva e `/reserve` usam só a principal (ADR 0009): marcado noutra
    carteira, o investimento sairia do patrimônio dela e não entraria na reserva."""
    if body.is_emergency_reserve and portfolio_id != main_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, _RESERVE_ONLY_IN_MAIN)


def _classes(
    body: "HoldingIn",
    user_id: uuid.UUID,
    ledger_repo: LedgerRepository,
    asset_repo: AssetRepository,
) -> PersonClasses | None:
    """As classes da pessoa, lidas com a trava: apagar a classe não corre com a gravação."""
    if body.custom_class_id is None:
        return None
    ledger_repo.lock_user(user_id)
    return load_classes(asset_repo, user_id)


@router.get("")
def list_holdings(
    *,
    user_id: CurrentUserId,
    repo: Holdings,
    asset_repo: Assets,
    today: Today,
    rate_repo: IndexRates,
    provider: Rates,
    selic: Selic,
    ipca: Ipca,
    treasury: Treasury,
    quota_provider: Quotas,
    quotes: Quotes = False,
    x_carteira_client: Annotated[str | None, Header()] = None,
    sec_fetch_site: Annotated[str | None, Header()] = None,
) -> list[HoldingOut]:
    if quotes:
        require_web_client(x_carteira_client, sec_fetch_site)
    views = cases.list_holdings(repo, user_id, load_classes(asset_repo, user_id))
    found = curve.premises(
        views,
        rates_for(rate_repo, provider, today),
        ipca,
        today,
        selic_for(rate_repo, selic, today),
    )
    prices = _prices(views, treasury, quotes=quotes)
    published = _quotas(views, quota_provider, quotes=quotes)
    return [_with_curve(view, found, prices, today, published) for view in views]


@router.get("/redeem-order")
def get_redeem_order(
    *,
    user_id: CurrentUserId,
    repo: Holdings,
    today: Today,
    rate_repo: IndexRates,
    provider: Rates,
    selic: Selic,
    ipca: Ipca,
    treasury: Treasury,
    quotes: Quotes = False,
    amount: Annotated[
        Decimal | None, Query(gt=0, le=Decimal(1_000_000_000), decimal_places=2)
    ] = None,
    x_carteira_client: Annotated[str | None, Header()] = None,
    sec_fetch_site: Annotated[str | None, Header()] = None,
) -> RedeemOrderOut:
    """De onde resgatar primeiro, da menor para a maior mordida de imposto (caso rf-003)."""
    if quotes:
        require_web_client(x_carteira_client, sec_fetch_site)
    views = cases.list_holdings(repo, user_id)
    found = curve.premises(
        views,
        rates_for(rate_repo, provider, today),
        ipca,
        today,
        selic_for(rate_repo, selic, today),
    )
    prices = _prices(views, treasury, quotes=quotes)
    order = redeem_order(views, found, prices, today, amount)
    return RedeemOrderOut(
        items=[_candidate_out(item) for item in order.items],
        unknown=[UnknownTaxOut(id=u.id, name=u.name, reason=u.reason) for u in order.unknown],
        missing=f"{order.missing:.2f}",
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)])
def create_holding(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: HoldingIn,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    asset_repo: Assets,
    audit_repo: Audit,
    portfolio_id: CurrentPortfolio,
    main_id: MainPortfolio,
) -> CreatedOut:
    _reserve_only_in_main(body, portfolio_id, main_id)
    try:
        draft = body.to_draft()
        first = (
            None
            if body.first_entry is None
            else HoldingEntry(
                body.first_entry.entry_date,
                HoldingEntryKind(body.first_entry.kind),
                Money(body.first_entry.amount, draft.currency),
            )
        )
        classes = _classes(body, user_id, ledger_repo, asset_repo)
        holding_id = cases.create_holding(
            repo, ledger_repo, audit_repo, user_id, draft, first, classes
        )
    except ClassNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return CreatedOut(id=holding_id)


@router.get("/{holding_id}")
def get_holding(
    *,
    holding_id: str,
    user_id: CurrentUserId,
    repo: Holdings,
    asset_repo: Assets,
    today: Today,
    rate_repo: IndexRates,
    provider: Rates,
    selic: Selic,
    ipca: Ipca,
    treasury: Treasury,
    quota_provider: Quotas,
    quotes: Quotes = False,
    x_carteira_client: Annotated[str | None, Header()] = None,
    sec_fetch_site: Annotated[str | None, Header()] = None,
) -> HoldingDetailOut:
    if quotes:
        require_web_client(x_carteira_client, sec_fetch_site)
    try:
        view = cases.get_holding(
            repo, user_id, _parse_id(holding_id), load_classes(asset_repo, user_id)
        )
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    found = curve.premises(
        [view],
        rates_for(rate_repo, provider, today),
        ipca,
        today,
        selic_for(rate_repo, selic, today),
        since_start=True,
    )
    prices = _prices([view], treasury, quotes=quotes)
    month = YearMonth.from_date(today)
    monthly = [m for m in view.monthly(month) if m.month > month.shift(-_SERIES_MONTHS)]
    return HoldingDetailOut(
        holding=_with_curve(
            view, found, prices, today, _quotas([view], quota_provider, quotes=quotes)
        ),
        premises=premises_out(found),
        growth=_growth_out(
            curve.growth(view, found, today, curve.treasury_quote(view, prices, treasury.history)),
            today,
        ),
        entries=[
            EntryOut(
                id=e.id,
                entry_date=e.entry.entry_date,
                kind=e.entry.kind.value,
                amount=money_out(e.entry.amount),
                imported=e.imported,
                created_at=e.created_at,
            )
            for e in sorted(
                view.entries, key=lambda e: (e.entry.entry_date, e.created_at), reverse=True
            )
        ],
        monthly=[month_yield_out(item) for item in monthly],
        vs_cdi=vs_cdi_out(
            benchmark.holding_vs_cdi(view, rates_for(rate_repo, provider, today), today)
        ),
    )


@router.put(
    "/{holding_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def update_holding(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    holding_id: str,
    body: HoldingIn,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    asset_repo: Assets,
    audit_repo: Audit,
    portfolio_id: CurrentPortfolio,
    main_id: MainPortfolio,
) -> Response:
    _reserve_only_in_main(body, portfolio_id, main_id)
    try:
        cases.update_holding(
            repo,
            ledger_repo,
            audit_repo,
            user_id,
            _parse_id(holding_id),
            body.to_draft(),
            _classes(body, user_id, ledger_repo, asset_repo),
        )
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except ClassNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{holding_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_holding(
    holding_id: str, user_id: CurrentUserId, repo: Holdings, ledger_repo: Ledger, audit_repo: Audit
) -> Response:
    try:
        cases.delete_holding(repo, ledger_repo, audit_repo, user_id, _parse_id(holding_id))
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{holding_id}/entries",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_web_client)],
)
def add_entry(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    holding_id: str,
    body: EntryIn,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    audit_repo: Audit,
) -> CreatedOut:
    parsed = _parse_id(holding_id)
    row = repo.get(user_id, parsed)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND)
    try:
        entry = HoldingEntry(
            body.entry_date, HoldingEntryKind(body.kind), Money(body.amount, Currency(row.currency))
        )
        entry_id = cases.add_entry(repo, ledger_repo, audit_repo, user_id, parsed, entry)
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return CreatedOut(id=entry_id)


@router.post(
    "/{holding_id}/redeem",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def redeem(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    holding_id: str,
    body: RedeemIn,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    audit_repo: Audit,
) -> Response:
    """Resgate total pelo valor que caiu na conta: acerta o saldo do dia e encerra."""
    try:
        cases.redeem_all(
            repo, ledger_repo, audit_repo, user_id, _parse_id(holding_id), body.on, body.amount
        )
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{holding_id}/split",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def split(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    holding_id: str,
    body: SplitIn,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    audit_repo: Audit,
    asset_repo: Assets,
    today: Today,
) -> Response:
    """Divide uma caixinha em várias: o que não foi dividido fica nela."""
    parsed = _parse_id(holding_id)
    wanted = box_split.Split(body.total, [(part.name, part.amount) for part in body.parts], today)
    ledger_repo.lock_user(user_id)
    classes = load_classes(asset_repo, user_id)
    try:
        box_split.split_box(repo, ledger_repo, audit_repo, user_id, parsed, wanted, classes)
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{holding_id}/entries/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_entry(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    holding_id: str,
    entry_id: str,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    audit_repo: Audit,
) -> Response:
    try:
        cases.delete_entry(
            repo, ledger_repo, audit_repo, user_id, _parse_id(holding_id), _parse_id(entry_id)
        )
    except (cases.HoldingNotFoundError, cases.HoldingEntryNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movimento não encontrado.") from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
