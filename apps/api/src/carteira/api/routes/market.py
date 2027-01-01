"""Indicadores do mercado para a visão geral (câmbio, índices, commodities, cripto).

- `GET /market/indicators`: lista fixa do servidor (`application/market.py`); nada da
  pessoa nem da requisição vai ao provedor. Exige login e **sempre** o header
  anti-CSRF, porque dispara chamada a terceiro; a web só chama com as cotações ligadas.
- `GET /market/close`: fechamento público de um ativo numa data (sugestão do preço no
  lançamento manual). Sempre busca no provedor (só o código do ativo sai) e por isso
  exige o header anti-CSRF; a web só chama com as cotações ligadas ou num clique. Sem
  a busca o cache global nunca é lido (ninguém descobre o que outra pessoa consultou).
  Limite por pessoa: uma de cada vez e 20 por minuto (429).
- `GET /market/asset-history`: proventos por ação e desdobramentos públicos de um ativo desde
  2000 (`application/public_history.py`), da B3 ou do exterior. Só o código sai; nada da
  pessoa é lido nem gravado e nenhuma conexão do banco fica presa. Mesmo limite e header.
- `GET /market/fund-reports`: valor patrimonial, cotistas e vacância dos FIIs pelos informes
  públicos da CVM (`adapters/market_data/cvm_reports.py`), até 100 códigos. Os arquivos são
  baixados inteiros uma vez por dia: nenhum código sai do computador.
- `GET /market/fund-history`: valor patrimonial da cota e P/VP mês a mês de um FII (até cinco anos
  fechados e o atual), pelos mesmos arquivos; com as cotações, o fechamento de cada mês.
- `GET /market/fund-averages`: a média histórica do P/VP e a mudança do valor patrimonial em 12
  meses de vários FIIs (até 60 códigos), as mesmas contas de `fund-history`, para o painel.
- `GET /market/company-history`: lucro e patrimônio da empresa inteira em cinco exercícios (CVM).
- `GET /market/company-reports`: patrimônio e lucro de 12 meses por ação (ou por unit) das empresas,
  pelos balanços da CVM (`adapters/market_data/cvm_balances.py`), até 100 códigos. Arquivos
  inteiros, uma vez por dia: nenhum código sai do computador.
- `GET /market/premises`: CDI recente anualizado e IPCA de 12 meses (Banco Central, as
  mesmas contas da marcação na curva), ponto de partida do simulador. Exige login e o
  header anti-CSRF (pode disparar chamada ao Banco Central); não lê nem devolve nada da
  pessoa. Com BENCHMARKS_ENABLED=false, tudo `null`.
- `POST /market/fixed-income/compare`: quanto sobra, depois do IOF e do IR, de até seis
  opções de renda fixa no mesmo prazo (`application/fixed_income_compare.py`). O valor e as
  taxas vêm no corpo (nunca na URL), não são gravados nem saem; mesmas exigências acima.
"""

import datetime as dt
import re
import threading
import uuid
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from carteira.adapters.market_data.cvm_balances import CvmBalanceProvider
from carteira.adapters.market_data.cvm_reports import CvmReportProvider
from carteira.adapters.persistence.repositories import IndexRateRepository, PriceHistoryRepository
from carteira.api.close_limit import (
    CloseLookupBusyError,
    CloseLookupLimiter,
    get_close_limiter,
    get_fund_history_limiter,
    get_history_limiter,
)
from carteira.api.deps import (
    CurrentUserId,
    Today,
    get_inflation_provider,
    get_ptax_provider,
    get_rate_provider,
    get_selic_provider,
    index_rates,
    logged_in_user_id,
    price_history,
    require_web_client,
)
from carteira.api.formatting import pct_out, plain
from carteira.api.routes.holdings import (
    IndexerIn,
    PremisesOut,
    premises_out,
    rates_for,
    selic_for,
)
from carteira.api.routes.portfolio import get_history_provider, yahoo_provider
from carteira.application import fixed_income as curve
from carteira.application.fixed_income_compare import (
    Option,
    Outcome,
    compare,
    nets_on,
    shifted,
)
from carteira.application.market import IndicatorValue, latest_usd_rate, market_indicators
from carteira.application.price_history import HISTORY_START, close_on, closes_for
from carteira.application.public_history import PublicHistoryProvider, load_history
from carteira.domain.benchmark import RateProvider, SelicProvider
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.fixed_income import Indexer, IndexKind
from carteira.domain.market import (
    MarketIndicatorProvider,
    PriceHistoryProvider,
    UsdRateProvider,
)
from carteira.domain.money import Currency
from carteira.domain.portfolio.company_report import (
    CompanyHistoryProvider,
    CompanyReportProvider,
    shares_in,
)
from carteira.domain.portfolio.fund_report import (
    FundPlace,
    FundReport,
    FundReportProvider,
    MonthlyBook,
    Vacancy,
    average_price_to_book,
    book_change,
    fund_places,
    price_to_book_history,
    usual_month,
)
from carteira.domain.tax.fixed_income import TaxRegime

router = APIRouter(prefix="/market", tags=["mercado"])
_TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")


class IndicatorOut(BaseModel):
    key: str
    label: str
    kind: str
    unit: str
    # String decimal: 4 casas para câmbio, 2 para o resto; `None` sem cotação.
    value: str | None
    day_change_pct: str | None
    as_of: dt.datetime | None


class MarketOut(BaseModel):
    items: list[IndicatorOut]


def get_market_provider() -> MarketIndicatorProvider:
    """O mesmo Yahoo das cotações (cache compartilhado, executor próprio dos indicadores;
    substituível nos testes)."""
    return yahoo_provider()


def _out(item: IndicatorValue) -> IndicatorOut:
    indicator = item.indicator
    return IndicatorOut(
        key=indicator.key,
        label=indicator.label,
        kind=indicator.kind.value,
        unit=indicator.unit,
        value=None if item.value is None else str(item.value),
        day_change_pct=None if item.day_change_pct is None else str(item.day_change_pct),
        as_of=item.as_of,
    )


@router.get(
    "/indicators",
    dependencies=[Depends(require_web_client), Depends(logged_in_user_id)],
)
def indicators(
    provider: Annotated[MarketIndicatorProvider, Depends(get_market_provider)],
) -> MarketOut:
    return MarketOut(items=[_out(item) for item in market_indicators(provider)])


class PtaxOut(BaseModel):
    # Reais por dólar (venda), como o Banco Central publica; nulos sem dado.
    rate: str | None
    date: dt.date | None


@router.get("/ptax", dependencies=[Depends(require_web_client), Depends(logged_in_user_id)])
def ptax(
    provider: Annotated[UsdRateProvider | None, Depends(get_ptax_provider)], current: Today
) -> PtaxOut:
    """PTAX de venda mais recente (ADR 0016). Sai só o código da série e o intervalo de
    datas; nada da pessoa."""
    found = latest_usd_rate(provider, current)
    if found is None:
        return PtaxOut(rate=None, date=None)
    return PtaxOut(rate=format(found[1], "f"), date=found[0])


_CENT = Decimal("0.01")
_SUB_CENT = Decimal("0.0001")


def _price(value: Decimal) -> str:
    """Preço como no pregão (o provedor manda 10,47999954): 2 casas a partir de R$ 1 e 4
    abaixo disso, arredondado com HALF_EVEN. É o valor que vai para o campo do lançamento."""
    step = _CENT if abs(value) >= 1 else _SUB_CENT
    return format(value.quantize(step, rounding=ROUND_HALF_EVEN), "f")


class CloseOut(BaseModel):
    ticker: str
    currency: str
    date: dt.date
    # String decimal; `None` quando não há fechamento até 10 dias antes da data (ou o
    # provedor não respondeu).
    close: str | None
    # O pregão de onde veio o preço (o próprio dia ou o último antes dele).
    close_date: dt.date | None


@router.get("/close", dependencies=[Depends(require_web_client)])
def close(
    *,
    user_id: CurrentUserId,
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    history: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    limiter: Annotated[CloseLookupLimiter, Depends(get_close_limiter)],
    current: Today,
    ticker: Annotated[str, Query(max_length=12)],
    day: Annotated[dt.date, Query(alias="date")],
    currency: Literal["BRL", "USD"] = "BRL",
) -> CloseOut:
    """Fechamento do ativo na data, ou do último pregão antes dela, para sugerir o preço
    no lançamento manual (a pessoa pode trocar). Sempre busca no provedor."""
    code = ticker.strip().upper()
    if not _TICKER.fullmatch(code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Código de ativo inválido.")
    if day > current:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A data não pode ser futura.")
    if day < HISTORY_START:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Fechamentos só a partir de {HISTORY_START:%d/%m/%Y}.",
        )
    money = Currency(currency)
    try:
        with limiter.slot(user_id):
            found = close_on(prices, history, ticker=code, currency=money, day=day, today=current)
    except CloseLookupBusyError:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas buscas de fechamento seguidas. Aguarde um minuto.",
        ) from None
    return CloseOut(
        ticker=code,
        currency=money.value,
        date=day,
        close=None if found is None else _price(found[1]),
        close_date=None if found is None else found[0],
    )


class DividendOut(BaseModel):
    ex_date: dt.date
    per_share: str  # bruto, por ação da época


class SplitOut(BaseModel):
    ex_date: dt.date
    # Ações novas por ação antiga, como fração inteira (4 e 1 = cada ação virou 4).
    numerator: str
    denominator: str


class DividendYearOut(BaseModel):
    year: int
    per_share: str  # bruto, em ações de hoje (ajustado por desdobramento)
    payments: int


class AssetHistoryOut(BaseModel):
    ticker: str
    currency: str
    dividends: list[DividendOut]
    splits: list[SplitOut]
    years: list[DividendYearOut]
    last_12_months: str  # por ação de hoje, bruto


def get_public_history_provider() -> PublicHistoryProvider:
    """O mesmo Yahoo das cotações (substituível nos testes)."""
    return yahoo_provider()


@router.get("/asset-history", dependencies=[Depends(require_web_client)])
def asset_history(
    *,
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    provider: Annotated[PublicHistoryProvider, Depends(get_public_history_provider)],
    limiter: Annotated[CloseLookupLimiter, Depends(get_history_limiter)],
    current: Today,
    ticker: Annotated[str, Query(max_length=12)],
    currency: Literal["BRL", "USD"] = "BRL",
) -> AssetHistoryOut:
    """Proventos por ação e desdobramentos do ativo, do mais novo ao mais antigo."""
    code = ticker.strip().upper()
    if not _TICKER.fullmatch(code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Código de ativo inválido.")
    try:
        with limiter.slot(user_id):
            found = load_history(provider, code, Currency(currency), today=current)
    except CloseLookupBusyError:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas buscas de histórico seguidas. Aguarde um minuto.",
        ) from None
    except ArithmeticError:
        found = None  # números do provedor que não fecham (desdobramentos absurdos)
    if found is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "O Yahoo não respondeu agora. Tente de novo mais tarde.",
        )
    return AssetHistoryOut(
        ticker=code,
        currency=currency,
        dividends=[DividendOut(ex_date=d, per_share=plain(v)) for d, v in found.dividends],
        splits=[
            SplitOut(ex_date=d, numerator=str(r.numerator), denominator=str(r.denominator))
            for d, r in found.splits
        ],
        years=[
            DividendYearOut(year=y.year, per_share=plain(y.per_share), payments=y.payments)
            for y in found.years
        ],
        last_12_months=plain(found.last_12_months),
    )


@router.get("/premises", dependencies=[Depends(require_web_client), Depends(logged_in_user_id)])
def premises(
    today: Today,
    rate_repo: Annotated[IndexRateRepository, Depends(index_rates)],
    provider: Annotated[RateProvider | None, Depends(get_rate_provider)],
    ipca: Annotated[curve.InflationProvider | None, Depends(get_inflation_provider)],
) -> PremisesOut:
    found = curve.market_premises(rates_for(rate_repo, provider, today), ipca, today)
    return premises_out(found) or PremisesOut(
        cdi_annual_pct=None, cdi_days=0, ipca_12m_pct=None, ipca_until=None
    )


_MAX_COMPARE_DAYS = 366 * 40
_MAX_CURVE_DAYS = 40
_ShiftPoints = Annotated[Decimal, Field(ge=-20, le=20, max_digits=4, decimal_places=2)]


class CompareOptionIn(BaseModel):
    indexer: IndexerIn
    # Sem "exempt": hoje a isenção das letras sai da data da aplicação, em "flat" (rf-002).
    tax_regime: Literal["regressive", "flat"]


class CompareIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    until: dt.date
    options: list[CompareOptionIn] = Field(min_length=1, max_length=6)
    # Outras datas de resgate, para o gráfico e a tabela de prazos.
    days: list[dt.date] = Field(default=[], max_length=_MAX_CURVE_DAYS)
    # Cenário: pontos ao ano somados ao CDI e à Selic, e ao IPCA.
    rates_shift: _ShiftPoints = Decimal(0)
    ipca_shift: _ShiftPoints = Decimal(0)


class CompareOut(BaseModel):
    gross: str
    iof: str
    income_tax: str
    net: str
    net_annual_pct: str | None
    cdb_cdi_pct: str | None  # % do CDI de um CDB com o mesmo líquido


class CurvePointOut(BaseModel):
    until: dt.date
    nets: list[str | None]  # o líquido de cada opção, na ordem pedida


class ComparisonOut(BaseModel):
    today: dt.date
    premises: PremisesOut | None  # já no cenário pedido
    results: list[CompareOut | None]  # na ordem pedida; nulo sem a premissa do indexador
    curve: list[CurvePointOut]  # uma linha por data de `days`, em ordem


def _compared(item: Outcome | None) -> CompareOut | None:
    if item is None:
        return None
    found = item.estimate
    return CompareOut(
        gross=str(found.gross),
        iof=str(found.iof),
        income_tax=str(found.income_tax),
        net=str(found.net),
        net_annual_pct=pct_out(item.net_annual_pct),
        cdb_cdi_pct=pct_out(item.cdb_cdi_pct),
    )


@router.post(
    "/fixed-income/compare",
    dependencies=[Depends(require_web_client), Depends(logged_in_user_id)],
)
def compare_fixed_income(
    *,
    body: CompareIn,
    today: Today,
    rate_repo: Annotated[IndexRateRepository, Depends(index_rates)],
    provider: Annotated[RateProvider | None, Depends(get_rate_provider)],
    selic: Annotated[SelicProvider | None, Depends(get_selic_provider)],
    ipca: Annotated[curve.InflationProvider | None, Depends(get_inflation_provider)],
) -> ComparisonOut:
    if any(not 0 < (day - today).days <= _MAX_COMPARE_DAYS for day in (body.until, *body.days)):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Escolha uma data de resgate depois de hoje, em até 40 anos.",
        )
    try:
        options = [
            Option(
                Indexer(IndexKind(item.indexer.kind), item.indexer.rate),
                TaxRegime(item.tax_regime),
            )
            for item in body.options
        ]
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    # O CDI entra sempre (CDB equivalente); IPCA e Selic, só se alguma opção usa.
    kinds = {option.indexer.kind for option in options}
    found = curve.market_premises(
        rates_for(rate_repo, provider, today),
        ipca if IndexKind.IPCA in kinds else None,
        today,
        selic_for(rate_repo, selic, today) if IndexKind.SELIC in kinds else None,
    )
    found = shifted(found, body.rates_shift, body.ipca_shift)
    days = sorted(set(body.days))
    try:
        results = compare(body.amount, today, body.until, options, found.assumptions)
        nets = nets_on(body.amount, today, days, options, found.assumptions)
    except ArithmeticError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "O resultado ficou grande demais. Confira o valor, a taxa e a data.",
        ) from None
    return ComparisonOut(
        today=today,
        premises=premises_out(found),
        results=[_compared(item) for item in results],
        curve=[
            CurvePointOut(until=day, nets=[None if net is None else str(net) for net in row])
            for day, row in zip(days, nets, strict=True)
        ],
    )


class VacancyOut(BaseModel):
    reference: dt.date  # fim do trimestre
    percent: str  # 0 a 100
    buildings: int
    doubtful: bool  # alta demais para acreditar: pode ser a ocupação no campo errado


class FundReportOut(BaseModel):
    ticker: str
    reference: dt.date  # mês do informe
    book_value: str  # valor patrimonial por cota, em reais
    net_worth: str | None
    holders: int | None
    vacancy: VacancyOut | None
    vacancy_before: VacancyOut | None  # do trimestre anterior


class FundReportsOut(BaseModel):
    items: list[FundReportOut]  # só os encontrados
    usual_month: dt.date | None  # o do informe mais novo da maioria dos fundos


_REPORTS: CvmReportProvider | None = None
_REPORTS_LOCK = threading.Lock()
# Cota de FII na B3: quatro letras e 11 (recibos e direitos, 12 a 15, não têm informe).
_MAX_AVERAGES = 60
_FII_CODE = re.compile(r"([A-Z]{4})11B?")
_CENT = Decimal("0.01")


def get_fund_report_provider() -> FundReportProvider:
    """Um por processo: o índice da CVM vale por um dia."""
    global _REPORTS  # noqa: PLW0603 - índice baixado reaproveitado
    with _REPORTS_LOCK:
        if _REPORTS is None:
            _REPORTS = CvmReportProvider()
        return _REPORTS


def _report_out(ticker: str, report: FundReport) -> FundReportOut:
    worth = report.net_worth
    return FundReportOut(
        ticker=ticker,
        reference=report.reference,
        book_value=plain(report.book_value.quantize(Decimal("0.000001"), ROUND_HALF_EVEN)),
        net_worth=None if worth is None else str(worth.quantize(_CENT, ROUND_HALF_EVEN)),
        holders=report.holders,
        vacancy=_vacancy_out(report.vacancy),
        vacancy_before=_vacancy_out(report.vacancy_before),
    )


def _vacancy_out(vacancy: Vacancy | None) -> VacancyOut | None:
    if vacancy is None:
        return None
    return VacancyOut(
        reference=vacancy.reference,
        percent=str(vacancy.percent),
        buildings=vacancy.buildings,
        doubtful=vacancy.doubtful,
    )


@router.get("/fund-reports", dependencies=[Depends(require_web_client), Depends(logged_in_user_id)])
def fund_reports(
    provider: Annotated[FundReportProvider, Depends(get_fund_report_provider)],
    ticker: Annotated[list[str], Query(min_length=1, max_length=100)],
) -> FundReportsOut:
    """Os informes dos FIIs pedidos; o que a CVM não tem (ETF, Fiagro) fica de fora."""
    reports = provider.reports()
    if not reports:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Os dados da CVM não estão disponíveis agora. Tente de novo mais tarde.",
        )
    items: list[FundReportOut] = []
    for code in sorted({raw.strip().upper() for raw in ticker}):
        found = _FII_CODE.fullmatch(code)
        report = reports.get(found.group(1)) if found else None
        if report is not None:
            items.append(_report_out(code, report))
    return FundReportsOut(items=items, usual_month=usual_month(reports.values()))


class PlaceOut(BaseModel):
    place: int
    total: int


class FundPlacesOut(BaseModel):
    ticker: str
    # Entre todos os FIIs com informe do mesmo mês ou mais novo; nulo sem o dado.
    net_worth: PlaceOut | None
    holders: PlaceOut | None


def _place_out(found: FundPlace | None) -> PlaceOut | None:
    return None if found is None else PlaceOut(place=found.place, total=found.total)


@router.get("/fund-places", dependencies=[Depends(require_web_client), Depends(logged_in_user_id)])
def fund_place(
    provider: Annotated[FundReportProvider, Depends(get_fund_report_provider)],
    ticker: Annotated[str, Query(min_length=1, max_length=12)],
) -> FundPlacesOut:
    """O lugar do FII entre todos os do mercado, pelos informes da CVM que a API já tem."""
    code = ticker.strip().upper()
    match = _FII_CODE.fullmatch(code)
    worth, holders = fund_places(provider.reports(), match.group(1)) if match else (None, None)
    return FundPlacesOut(ticker=code, net_worth=_place_out(worth), holders=_place_out(holders))


class CompanyReportOut(BaseModel):
    ticker: str
    reference: dt.date  # fim do período do balanço
    book_value: str  # patrimônio por ação ou unit, em reais; negativo se deve mais do que tem
    profit: str | None  # lucro de 12 meses por ação ou unit; negativo no prejuízo


class CompanyReportsOut(BaseModel):
    items: list[CompanyReportOut]  # só os encontrados


_BALANCES: CvmBalanceProvider | None = None
_BALANCES_LOCK = threading.Lock()
_SHARE_CODE = re.compile(r"([A-Z][A-Z0-9]{3})[0-9]{1,2}")
_PER_SHARE = Decimal("0.0001")


def get_company_report_provider() -> CvmBalanceProvider:
    """Um por processo: o índice da CVM vale por um dia."""
    global _BALANCES  # noqa: PLW0603 - índice baixado reaproveitado
    with _BALANCES_LOCK:
        if _BALANCES is None:
            _BALANCES = CvmBalanceProvider()
        return _BALANCES


@router.get(
    "/company-reports", dependencies=[Depends(require_web_client), Depends(logged_in_user_id)]
)
def company_reports(
    provider: Annotated[CompanyReportProvider, Depends(get_company_report_provider)],
    ticker: Annotated[list[str], Query(min_length=1, max_length=100)],
) -> CompanyReportsOut:
    """Os balanços das ações pedidas; sem número confiável (ou fora da CVM), fica de fora."""
    reports = provider.reports()
    if not reports:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Os dados da CVM não estão disponíveis agora. Tente de novo mais tarde.",
        )
    items: list[CompanyReportOut] = []
    for code in sorted({raw.strip().upper() for raw in ticker}):
        report = reports.get(code[:4]) if _SHARE_CODE.fullmatch(code) else None
        shares = shares_in(code)
        if report is None or shares is None:
            continue
        profit = report.profit
        items.append(
            CompanyReportOut(
                ticker=code,
                reference=report.reference,
                book_value=plain((shares * report.book_value).quantize(_PER_SHARE)),
                profit=None if profit is None else plain((shares * profit).quantize(_PER_SHARE)),
            )
        )
    return CompanyReportsOut(items=items)


class CompanyYearOut(BaseModel):
    year: int
    equity: str  # patrimônio dos sócios, em reais
    profit: str  # lucro dos sócios no exercício; negativo no prejuízo


class CompanyHistoryOut(BaseModel):
    ticker: str
    years: list[CompanyYearOut]  # do mais antigo ao mais novo; vazio sem balanço


@router.get(
    "/company-history", dependencies=[Depends(require_web_client), Depends(logged_in_user_id)]
)
def company_history(
    provider: Annotated[CompanyHistoryProvider, Depends(get_company_report_provider)],
    ticker: Annotated[str, Query(max_length=12)],
) -> CompanyHistoryOut:
    """Lucro e patrimônio da empresa nos últimos cinco exercícios (CVM)."""
    histories = provider.histories()
    if not histories:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Os dados da CVM não estão disponíveis agora. Tente de novo mais tarde.",
        )
    code = ticker.strip().upper()
    known = _SHARE_CODE.fullmatch(code) is not None
    return CompanyHistoryOut(
        ticker=code,
        years=[
            CompanyYearOut(year=y.year, equity=plain(y.equity), profit=plain(y.profit))
            for y in (histories.get(code[:4], ()) if known else ())
        ],
    )


class FundMonthOut(BaseModel):
    month: str  # AAAA-MM
    # Na cota de hoje: desdobramentos e grupamentos já ajustados.
    book_value: str
    price: str | None
    price_to_book: str | None
    holders: int | None


class FundHistoryOut(BaseModel):
    ticker: str
    quotes_requested: bool
    months: list[FundMonthOut]  # vazio: a CVM não tem o fundo
    average_price_to_book: str | None  # média dos meses com preço


def _month_closes(
    store: PriceHistoryRepository,
    provider: PriceHistoryProvider,
    books: Mapping[str, Sequence[MonthlyBook]],
    today: dt.date,
) -> dict[str, dict[dt.date, Decimal]]:
    """Por código: primeiro dia do mês → último fechamento do próprio mês, no preço da época."""
    ends = {
        YearMonth.from_date(b.reference).last_day() for months in books.values() for b in months
    }
    wanted: dict[str, tuple[Currency, dt.date | None]] = dict.fromkeys(books, (Currency.BRL, None))
    closes = closes_for(store, provider, wanted, sorted(ends), today)
    return {code: _last_of_month(books[code], closes.get(code, {})) for code in books}


def _last_of_month(
    books: Sequence[MonthlyBook], closes: Mapping[dt.date, Decimal]
) -> dict[dt.date, Decimal]:
    ends = {b.reference: YearMonth.from_date(b.reference).last_day() for b in books}
    found: dict[dt.date, Decimal] = {}
    for first, end in ends.items():
        days = [day for day in closes if first.replace(day=1) <= day <= end]
        if days:
            found[first] = closes[max(days)]
    return found


@router.get("/fund-history", dependencies=[Depends(require_web_client)])
def fund_history(
    *,
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    limiter: Annotated[CloseLookupLimiter, Depends(get_fund_history_limiter)],
    provider: Annotated[FundReportProvider, Depends(get_fund_report_provider)],
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    closes: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    today: Today,
    ticker: Annotated[str, Query(min_length=1, max_length=12)],
    quotes: Annotated[bool, Query(description="Busca preços (envia só o ticker)")] = False,
) -> FundHistoryOut:
    """Valor patrimonial da cota e P/VP mês a mês de um FII: os informes da CVM e, com as
    cotações ligadas, o último fechamento de cada mês. Dado público, sem nada da pessoa."""
    code = ticker.strip().upper()
    found = _FII_CODE.fullmatch(code)
    histories = provider.histories() if found else {}
    if found and not histories:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Os dados da CVM não estão disponíveis agora. Tente de novo mais tarde.",
        )
    books = histories.get(found.group(1), []) if found else []
    month_closes: dict[dt.date, Decimal] = {}
    if quotes and books:
        try:
            with limiter.slot(user_id):
                month_closes = _month_closes(prices, closes, {code: books}, today)[code]
        except CloseLookupBusyError:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Muitas buscas de histórico seguidas. Aguarde um minuto.",
            ) from None
    months = price_to_book_history(books, month_closes)
    average = average_price_to_book(months)
    return FundHistoryOut(
        ticker=code,
        quotes_requested=quotes,
        months=[
            FundMonthOut(
                month=str(YearMonth.from_date(m.reference)),
                book_value=str(m.book_value.quantize(_CENT, ROUND_HALF_EVEN)),
                price=None if m.price is None else str(m.price.quantize(_CENT, ROUND_HALF_EVEN)),
                price_to_book=None if m.price_to_book is None else str(m.price_to_book),
                holders=m.holders,
            )
            for m in months
        ],
        average_price_to_book=None if average is None else str(average),
    )


class FundAverageOut(BaseModel):
    ticker: str
    average_price_to_book: str | None
    months: int  # meses com P/VP que entram na média
    book_change_12m: str | None  # %, sem contar os rendimentos pagos


class FundAveragesOut(BaseModel):
    quotes_requested: bool
    items: list[FundAverageOut]  # sem o fundo que a CVM não tem


@router.get("/fund-averages", dependencies=[Depends(require_web_client)])
def fund_averages(
    *,
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    limiter: Annotated[CloseLookupLimiter, Depends(get_fund_history_limiter)],
    provider: Annotated[FundReportProvider, Depends(get_fund_report_provider)],
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    closes: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    today: Today,
    ticker: Annotated[list[str], Query(min_length=1, max_length=_MAX_AVERAGES)],
    quotes: Annotated[bool, Query(description="Busca preços (envia só os tickers)")] = False,
) -> FundAveragesOut:
    """P/VP médio de cada FII pelos meses da CVM. Dado público, sem nada da pessoa."""
    histories = provider.histories()
    if not histories:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Os dados da CVM não estão disponíveis agora. Tente de novo mais tarde.",
        )
    books: dict[str, Sequence[MonthlyBook]] = {}
    for code in dict.fromkeys(t.strip().upper() for t in ticker):
        found = _FII_CODE.fullmatch(code)
        if found and (months := histories.get(found.group(1))):
            books[code] = months
    month_closes: dict[str, dict[dt.date, Decimal]] = {}
    if quotes and books:
        try:
            with limiter.slot(user_id):
                month_closes = _month_closes(prices, closes, books, today)
        except CloseLookupBusyError:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Muitas buscas de histórico seguidas. Aguarde um minuto.",
            ) from None
    items: list[FundAverageOut] = []
    for code, reported in books.items():
        history = price_to_book_history(reported, month_closes.get(code, {}))
        average, change = average_price_to_book(history), book_change(history)
        items.append(
            FundAverageOut(
                ticker=code,
                average_price_to_book=None if average is None else str(average),
                months=sum(m.price_to_book is not None for m in history),
                book_change_12m=None if change is None else str(change),
            )
        )
    return FundAveragesOut(quotes_requested=quotes, items=items)
