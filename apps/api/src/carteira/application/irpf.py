"""Relatório anual para a declaração (IRPF), recalculado dos dados da pessoa.

- **Bens e Direitos de bolsa** (ações, BDR, FII, ETF no Brasil): posição em 31/12 do
  ano anterior e do ano, pelo custo, com código e descrição prontos.
- **Pendentes de conferência:** ativos do exterior (conversão pela PTAX e código ainda
  em aberto), ativos de bolsa em classe sem código conferido e investimentos
  acompanhados pelo valor (o valor vem do informe do banco).
- **Rendimentos:** dividendos e JCP de ações, rendimentos de FII e bonificações do ano
  por ativo, lucro isento das ações (da apuração mensal) e o que fica de fora (outras
  classes, exterior), com o motivo.
- **Renda variável:** os meses do ano da apuração mensal, o prejuízo e o IRRF que sobram.
- **Ficha por ativo** (plano 2026-12-18-ficha-irpf-por-ativo): cada linha de Bens e
  Direitos leva o CNPJ, a razão social e o administrador do cadastro e o histórico (por
  ano, do primeiro com posição ou provento até o ano pedido: quantidade e custo em 31/12
  e proventos recebidos, reais em reais, sem os estimados).

Lê o banco uma vez por pedido: ledger (com a marca de liquidação), proventos,
investimentos pelo valor e o prejuízo inicial.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import IncomeEventRow
from carteira.adapters.persistence.repositories import (
    AssetProfileRepository,
    AssetRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    LendingRepository,
    TaxRepository,
    to_income_event,
)
from carteira.application.foreign_tax import FOREIGN_CLASSES
from carteira.application.high_income import HighIncome, high_income
from carteira.application.holdings import HoldingView, list_holdings
from carteira.application.lending import records as lending_records
from carteira.application.tax import (
    CostGap,
    TaxData,
    TaxReport,
    load_tax_data,
    tax_report_from,
)
from carteira.domain.holdings import (
    HoldingEntry,
    invested_at,
    invested_caveats,
    summarize_holding,
)
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Trade,
    TradeSide,
)
from carteira.domain.lending import YearTotal, year_total
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass, is_fixed_income_etf
from carteira.domain.portfolio.position import Position, positions_at
from carteira.domain.tax.irpf import (
    ASSET_CODES,
    DeclarationCode,
    code_for,
    codes_confirmed,
    description,
    jcp_credit_day,
    same_year_description,
)
from carteira.domain.tax.monthly import SETTLEMENT_SPILL_DAYS, MonthTax
from carteira.domain.tax.pension import PensionPlan
from carteira.domain.tax.rules import SaleKind, TaxPool

BRL = Currency.BRL
ZERO = Money.zero(BRL)
FIRST_DECLARATION_YEAR = 2000
# Código provável dos investimentos acompanhados pelo valor (depende do produto).
HOLDING_CODE_HINT: dict[AssetClass, str] = {
    AssetClass.TESOURO: "04.02",
    AssetClass.RENDA_FIXA: "04.02 (CDB, RDB) ou 04.03 (LCI, LCA, CRI, CRA)",
    AssetClass.FUNDOS: "07.01 (fundos com come-cotas) ou o código do tipo do fundo",
}
FOREIGN_REASON = (
    "Exterior: aqui fica na moeda original. Na aba Exterior estão o imposto do ano e a ficha "
    "de Bens e Direitos (grupo 03, código 01, com o país), com o custo em reais de cada compra "
    "pela PTAX de venda do dia. Confira com um contador."
)
OTHER_CURRENCY_REASON = (
    "Em outra moeda e fora da aba Exterior (cripto, renda fixa ou conta em dólar): tem regras "
    "próprias e fica para conferir; confira com um contador."
)
CLASS_REASON = (
    "Classe sem código conferido aqui: confira o código no programa. Se for ação, FII, ETF "
    "ou BDR, ajuste a classe em Posições."
)
# Previdência (caso previdencia-001; Perguntas e Respostas IRPF 2026, pergunta 187).
PENSION_LINE: dict[PensionPlan, tuple[str | None, str]] = {
    PensionPlan.PGBL: (
        None,
        "PGBL não vai em Bens e Direitos: os aportes do ano vão em Pagamentos Efetuados, "
        "código 36.",
    ),
    PensionPlan.VGBL: (
        "99.06",
        "VGBL: informe a soma do que foi pago até 31/12, não o saldo com o rendimento.",
    ),
}
HOLDING_REASON = "Acompanhado pelo valor: use o valor do informe de rendimentos do banco em 31/12."
# Dúvida 11 (decisão do dono em 18/12/2026; caso irpf-007): renda fixa e Tesouro pelo valor
# aplicado, pelo custo, sem o rendimento (Lei 9.250/1995, art. 25); resgate parcial abate o
# custo proporcional.
INVESTED_CLASSES = frozenset({AssetClass.RENDA_FIXA, AssetClass.TESOURO})
INVESTED_REASON = (
    "Sugestão: o valor aplicado (o custo do que ainda está investido; um resgate parcial abate "
    "a parte proporcional e o rendimento dos saldos não entra), pelo custo de aquisição "
    "(Lei 9.250/1995, art. 25). Confira com o informe de rendimentos "
    "do banco, que pode trazer outro valor (sem o saldo informado antes de um resgate, o "
    "abatimento usa só os aportes). Confira com um contador; regras podem mudar."
)
STARTED_BY_BALANCE = (
    " Este investimento começou por um saldo informado: esse saldo conta como aplicado e "
    "inclui o rendimento de antes do cadastro."
)
INCOMPLETE_HISTORY = (
    " Há resgate sem a aplicação lançada (histórico incompleto): o valor aplicado pode estar "
    "menor que o real."
)
# Caso irpf-005 (decisão do dono em 28/11/2026): estimado nunca vai para as linhas.
ESTIMATED_INCOME = (
    "Estimado (anúncio da B3 ou histórico do Yahoo): declare o valor do informe de rendimentos "
    "da corretora (ou importe o Excel de Movimentação, que traz o real)."
)
BDR_DIVIDEND = "Dividendo de BDR: regra própria (dúvida aberta); não vai no código 09."
FII_NOTE = (
    "Se for Fiagro, o código é 07.02 (mesma alíquota de 20%). FI-Infra (Lei 12.431/2011) "
    "tem regra própria e código 07.10: nesse caso, mude a classe para Fundos."
)
FIXED_INCOME_ETF_NOTE = (
    "ETF de renda fixa (Lei 13.043/2014): código 07.08. Outro ETF de renda fixa fora da "
    "lista do app é tratado como ETF de ações: confira."
)
OTHER_INCOME = "Classe sem regra de rendimento aqui: confira no informe de rendimentos."
FOREIGN_INCOME = "Exterior: Lei 14.754/2023, apuração anual, na aba Exterior."
REIMBURSEMENT = (
    "Reembolso de ação alugada, que já vem líquido (Lei 15.265/2025, art. 20): confira no informe "
    "da corretora ou da B3 em qual ficha entra."
)
OTHER_KIND = "Outro tipo: confira no informe de rendimentos."
# Classes cujos proventos têm código conferido: dividendos e JCP de ações; FII.
_INCOME_CLASS: dict[IncomeKind, AssetClass] = {
    IncomeKind.DIVIDEND: AssetClass.ACOES,
    IncomeKind.JCP: AssetClass.ACOES,
    IncomeKind.FII_INCOME: AssetClass.FIIS,
}


@dataclass(frozen=True, slots=True)
class YearRow:
    """Uma linha do histórico do ativo: 31/12 do ano e os proventos recebidos nele."""

    year: int
    quantity: Decimal
    cost: Money
    income: Money


@dataclass(frozen=True, slots=True)
class AssetLine:
    ticker: str
    asset_class: AssetClass
    code: DeclarationCode | None  # None: tabela do ano não conferida
    quantity_before: Decimal
    cost_before: Money
    quantity: Decimal
    cost: Money
    description: str
    cost_pending: bool
    # Negócio com data de liquidação logo depois de 31/12: pode ser de um pregão do ano.
    estimated: bool
    note: str | None = None  # aviso do tipo de ativo (Fiagro, FI-Infra, ETF de renda fixa)
    # Do cadastro do ativo (ficha do IRPF); vazio = a pessoa preenche em Cadastro.
    cnpj: str | None = None
    legal_name: str | None = None
    administrator: str | None = None
    history: tuple[YearRow, ...] = ()


@dataclass(frozen=True, slots=True)
class PendingAsset:
    name: str
    asset_class: AssetClass
    currency: Currency
    code_hint: str | None
    reason: str
    quantity: Decimal | None = None
    cost: Money | None = None
    # Valor aplicado em 31/12 do ano anterior e do ano (renda fixa e Tesouro, dúvida 11).
    invested_before: Money | None = None
    invested: Money | None = None
    # JCP creditado no ano e pago no seguinte: o valor a receber em 31/12 (dúvida 30).
    receivable: Money | None = None
    cost_pending: bool = False  # falta uma compra ou um custo: a posição pode estar errada


@dataclass(frozen=True, slots=True)
class IncomeLine:
    ticker: str
    amount: Money


@dataclass(frozen=True, slots=True)
class OtherIncome:
    ticker: str
    kind: IncomeKind
    amount: Money
    reason: str


@dataclass(frozen=True, slots=True)
class JcpMoved:
    ticker: str
    pay_date: date
    credit_date: date
    amount: Money


# Dúvida 30 (decisão do dono em 18/12/2026; caso jcp-002): só um lembrete, sem código. As
# fontes conferidas não dizem se o JCP a receber em 31/12 vai também em Bens e Direitos.
JCP_RECEIVABLE_REASON = (
    "JCP aprovado em {credit} e pago em {pay}: em 31/12/{year} era um valor a receber "
    "(o líquido lançado). Ele já entra nos rendimentos de {year}; as fontes conferidas não "
    "dizem se vai também em Bens e Direitos, por isso não há código sugerido. Confira com um "
    "contador; regras podem mudar."
)


def jcp_receivables(
    moved: Iterable[JcpMoved], year: int, classes: Mapping[str, AssetClass] | None = None
) -> list[PendingAsset]:
    """Lembretes do JCP creditado em `year` e pago depois (a receber em 31/12)."""
    return [
        PendingAsset(
            name=item.ticker,
            asset_class=(classes or {}).get(item.ticker, AssetClass.ACOES),
            currency=item.amount.currency,
            code_hint=None,
            reason=JCP_RECEIVABLE_REASON.format(
                credit=f"{item.credit_date:%d/%m/%Y}", pay=f"{item.pay_date:%d/%m/%Y}", year=year
            ),
            receivable=item.amount,
        )
        for item in moved
        if item.credit_date.year == year < item.pay_date.year
    ]


@dataclass(frozen=True, slots=True)
class IrpfReport:
    year: int
    years: list[int]
    codes_confirmed: bool
    assets: list[AssetLine]
    pending: list[PendingAsset]
    dividends: list[IncomeLine]
    fii_income: list[IncomeLine]
    jcp: list[IncomeLine]
    bonus: list[IncomeLine]
    exempt_stock_gains: Money
    other_income: list[OtherIncome]
    months: list[MonthTax]
    losses_end: dict[TaxPool, Money]
    withholding_left_end: Money
    # JCP com crédito (aprovação da B3) num ano e pagamento no outro (dúvida 18, jcp-002).
    jcp_moved: list[JcpMoved] = field(default_factory=list)
    # Lei 15.270/2025 (dúvida 2, caso altas-rendas-001): só avisos.
    high_income: HighIncome = field(default_factory=lambda: HighIncome([], None))
    # Remuneração do aluguel de ações de quem emprestou (dúvida 23, caso aluguel-001).
    lending: YearTotal | None = None
    # Vendas em reais com o custo incompleto que mexem nesta declaração (caso custos-002).
    gaps: list[CostGap] = field(default_factory=list)
    # O que ainda pode mudar por causa delas: o lucro isento das ações e o prejuízo que segue.
    exempt_uncertain: bool = False
    doubtful_losses: frozenset[TaxPool] = frozenset()


def _declared_days(
    rows: Sequence[IncomeEventRow],
    events: Sequence[IncomeEvent],
    approvals: Mapping[tuple[str, date], date],
) -> dict[int, date]:
    """Dia que conta para o ano de cada provento: o pagamento; no JCP, o crédito (a
    aprovação da B3, também pelo código antigo do ativo) quando houver (dúvida 18)."""
    days: dict[int, date] = {}
    for row, event in zip(rows, events, strict=True):
        approved = None
        if event.kind is IncomeKind.JCP:
            approved = approvals.get((row.ticker, row.pay_date))
            if approved is None and row.ticker_before:
                approved = approvals.get((row.ticker_before, row.pay_date))
        days[id(event)] = jcp_credit_day(event.pay_date, approved)
    return days


def _year_end(year: int) -> date:
    return date(year, 12, 31)


def _early_january(data: TaxData, year: int) -> set[str]:
    """Ativos com negócio do extrato nos primeiros dias depois de 31/12 de `year`."""
    start = date(year + 1, 1, 1)
    end = start + timedelta(days=SETTLEMENT_SPILL_DAYS - 1)
    return {
        entry.ticker
        for entry, flag in data.flagged
        if flag and isinstance(entry, Trade) and start <= entry.trade_date <= end
    }


def _asset_note(asset_class: AssetClass, ticker: str) -> str | None:
    if asset_class is AssetClass.FIIS:
        return FII_NOTE
    if asset_class is AssetClass.ETFS and is_fixed_income_etf(ticker):
        return FIXED_INCOME_ETF_NOTE
    return None


def _gaps_of(gaps: Iterable[CostGap], year: int) -> list[CostGap]:
    """As vendas com custo incompleto que mexem na declaração de `year`: as do ano, as de
    antes (o prejuízo que segue) e, das seguintes, só as que passaram do que havia (a compra
    que falta pode ser de antes de 31/12, e a posição do ano está menor)."""
    return [gap for gap in gaps if gap.day.year <= year or gap.shortfall]


def _short_later(report: TaxReport, year: int) -> set[str]:
    """Ativos em que falta uma compra que pode mudar a posição de 31/12 de um dos dois anos."""
    return {ticker for ticker, day in report.short_until.items() if day.year >= year}


def _exempt_uncertain(months: Iterable[MonthTax]) -> bool:
    """Alguma venda de ação de um mês isento ainda pode mudar de resultado."""
    return any(
        sale.cost_pending or sale.cost_may_change
        for month in months
        if month.stock_exempt
        for sale in month.sales
        if sale.kind is SaleKind.STOCK
    )


def _same_year(data: TaxData, year: int, skip: set[str], incomplete: set[str]) -> list[AssetLine]:
    """Comprados e vendidos dentro do ano (zero nas duas datas): também se declaram."""
    buys: dict[str, list[Trade]] = defaultdict(list)
    sells: dict[str, list[Trade]] = defaultdict(list)
    for entry in data.entries:
        if not isinstance(entry, Trade) or entry.trade_date.year != year:
            continue
        if entry.ticker in skip or entry.unit_price.currency is not BRL:
            continue
        (buys if entry.side is TradeSide.BUY else sells)[entry.ticker].append(entry)
    lines: list[AssetLine] = []
    for ticker in sorted(set(buys) & set(sells)):
        asset_class = data.classes[ticker]
        if asset_class not in ASSET_CODES:
            continue
        bought, sold = buys[ticker], sells[ticker]
        days = [t.trade_date for t in (*bought, *sold)]
        text = same_year_description(
            asset_class,
            ticker,
            bought=(
                sum((t.quantity for t in bought), Decimal(0)),
                sum(((t.gross_value + t.fees).amount for t in bought), Decimal(0)),
            ),
            sold=(
                sum((t.quantity for t in sold), Decimal(0)),
                sum((t.gross_value.amount for t in sold), Decimal(0)),
            ),
            first=min(days),
            last=max(days),
            year=year,
        )
        lines.append(
            AssetLine(
                ticker=ticker,
                asset_class=asset_class,
                code=code_for(asset_class, year, fixed_income_etf=is_fixed_income_etf(ticker)),
                quantity_before=Decimal(0),
                cost_before=ZERO,
                quantity=Decimal(0),
                cost=ZERO,
                description=text,
                cost_pending=ticker in incomplete,
                estimated=False,
                note=_asset_note(asset_class, ticker),
            )
        )
    return lines


def _assets(
    data: TaxData, year: int, report: TaxReport
) -> tuple[list[AssetLine], list[PendingAsset]]:
    before, now = positions_at(data.entries, [_year_end(year - 1), _year_end(year)])
    unsure = _early_january(data, year - 1) | _early_january(data, year)
    short = _short_later(report, year)
    lines: list[AssetLine] = []
    pending: list[PendingAsset] = []
    held_at_ends = set(before) | set(now)
    for ticker in sorted(held_at_ends):
        old, new = before.get(ticker), now.get(ticker)
        held: Position = new if new is not None else before[ticker]
        currency = held.total_cost.currency
        asset_class = data.classes[ticker]
        if currency is not BRL or asset_class not in ASSET_CODES:
            if new is not None:
                pending.append(
                    PendingAsset(
                        name=ticker,
                        asset_class=asset_class,
                        currency=currency,
                        code_hint=None,
                        reason=CLASS_REASON
                        if currency is BRL
                        else FOREIGN_REASON
                        if asset_class in FOREIGN_CLASSES
                        else OTHER_CURRENCY_REASON,
                        quantity=new.quantity,
                        cost=new.total_cost,
                        cost_pending=new.cost_pending or ticker in short,
                    )
                )
            continue
        quantity = new.quantity if new else Decimal(0)
        cost = new.total_cost if new else ZERO
        lines.append(
            AssetLine(
                ticker=ticker,
                asset_class=asset_class,
                code=code_for(asset_class, year, fixed_income_etf=is_fixed_income_etf(ticker)),
                quantity_before=old.quantity if old else Decimal(0),
                cost_before=old.total_cost if old else ZERO,
                quantity=quantity,
                cost=cost,
                description=description(asset_class, ticker, quantity, cost.amount, year),
                cost_pending=ticker in short
                or bool((new and new.cost_pending) or (old and old.cost_pending)),
                estimated=ticker in unsure,
                note=_asset_note(asset_class, ticker),
            )
        )
    this_year = {gap.ticker for gap in report.gaps if gap.day.year == year}
    lines += _same_year(data, year, held_at_ends, short | this_year)
    return sorted(lines, key=lambda line: line.ticker), pending


def _holding_value(view: HoldingView, until: date) -> Decimal:
    entries = [e.entry for e in view.entries if e.entry.entry_date <= until]
    return summarize_holding(entries, view.currency).current_value.amount


def _invested_reason(entries: Sequence[HoldingEntry], currency: Currency, until: date) -> str:
    """O aviso do valor aplicado, com as ressalvas do histórico até `until` (caso irpf-007)."""
    caveats = invested_caveats(entries, currency, until)
    reason = INVESTED_REASON
    if caveats.started_by_balance:
        reason += STARTED_BY_BALANCE
    if caveats.incomplete:
        reason += INCOMPLETE_HISTORY
    return reason


def _holdings_of_year(views: Sequence[HoldingView], year: int) -> list[PendingAsset]:
    """Investimentos pelo valor com saldo em 31/12 de algum dos dois anos ou movimento no
    ano, inclusive os da reserva (que também vão para a declaração)."""
    pending: list[PendingAsset] = []
    for view in views:
        moved = any(e.entry.entry_date.year == year for e in view.entries)
        held = any(_holding_value(view, _year_end(y)) > 0 for y in (year - 1, year))
        if not (moved or held):
            continue
        entries = [e.entry for e in view.entries]
        # Só em reais: em outra moeda o custo pediria cada aporte pela PTAX (fora daqui).
        by_cost = view.asset_class in INVESTED_CLASSES and view.currency is BRL
        pension = None if view.pension_plan is None else PENSION_LINE[view.pension_plan]
        pending.append(
            PendingAsset(
                name=view.name,
                asset_class=view.asset_class,
                currency=view.currency,
                code_hint=pension[0] if pension else HOLDING_CODE_HINT.get(view.asset_class),
                reason=pension[1]
                if pension
                else _invested_reason(entries, view.currency, _year_end(year))
                if by_cost
                else OTHER_CURRENCY_REASON
                if view.currency is not BRL
                else HOLDING_REASON,
                invested_before=(
                    invested_at(entries, view.currency, _year_end(year - 1)) if by_cost else None
                ),
                invested=invested_at(entries, view.currency, _year_end(year)) if by_cost else None,
            )
        )
    return pending


def _by_ticker(events: Iterable[IncomeEvent]) -> list[IncomeLine]:
    totals: dict[str, Money] = defaultdict(lambda: ZERO)
    for event in events:
        totals[event.ticker] = totals[event.ticker] + event.amount
    return [IncomeLine(ticker, amount) for ticker, amount in sorted(totals.items())]


def _income_reason(event: IncomeEvent, asset_class: AssetClass) -> str | None:
    """Motivo para o provento ficar fora dos códigos; `None` = entra no código dele."""
    if event.amount.currency is not BRL:
        return FOREIGN_INCOME
    if event.reimbursement:
        return REIMBURSEMENT
    if event.kind is IncomeKind.OTHER:
        return OTHER_KIND
    if _INCOME_CLASS.get(event.kind) is asset_class:
        return None
    if event.kind is IncomeKind.DIVIDEND and asset_class is AssetClass.BDRS:
        return BDR_DIVIDEND
    return OTHER_INCOME


def _bonus(
    entries: Iterable[LedgerEntry], classes: dict[str, AssetClass], year: int
) -> list[IncomeLine]:
    totals: dict[str, Money] = defaultdict(lambda: ZERO)
    for event in entries:
        if (
            isinstance(event, CorporateEvent)
            and event.kind is CorporateEventKind.BONUS
            and event.event_date.year == year
            and event.currency is BRL
            and event.unit_cost is not None
            and classes.get(event.ticker) is AssetClass.ACOES
        ):
            totals[event.ticker] = totals[event.ticker] + event.unit_cost * event.quantity
    return [IncomeLine(ticker, amount) for ticker, amount in sorted(totals.items())]


def _entry_date(entry: LedgerEntry) -> date:
    if isinstance(entry, Trade):
        return entry.trade_date
    return entry.event_date if isinstance(entry, CorporateEvent) else entry.ex_date


def _years(dates: Iterable[date], today: date) -> list[int]:
    """Do primeiro ano com lançamento ou provento até o ano corrente, do mais novo."""
    first = max(min((d.year for d in dates), default=today.year - 1), FIRST_DECLARATION_YEAR)
    return list(range(today.year, first - 1, -1))


def _history(
    data: TaxData,
    received: Sequence[IncomeEvent],
    tickers: set[str],
    year: int,
    days: Mapping[int, date],
) -> dict[str, tuple[YearRow, ...]]:
    """Por ativo, os anos até `year` com posição em 31/12, provento recebido ou negócio
    (o ano da venda total aparece zerado; ano parado sem nada fica de fora)."""
    dates = [_entry_date(e) for e in data.entries if e.ticker in tickers]
    moved = {(e.ticker, _entry_date(e).year) for e in data.entries if e.ticker in tickers}
    dates += [days[id(e)] for e in received if e.ticker in tickers]
    first = min((d.year for d in dates), default=year)
    years = list(range(max(first, FIRST_DECLARATION_YEAR), year + 1))
    ends = positions_at(data.entries, [_year_end(y) for y in years])
    paid: dict[tuple[str, int], Money] = defaultdict(lambda: ZERO)
    for event in received:
        declared = days[id(event)].year
        if event.ticker in tickers and declared <= year:
            key = (event.ticker, declared)
            paid[key] = paid[key] + event.amount
    history: dict[str, tuple[YearRow, ...]] = {}
    for ticker in tickers:
        rows: list[YearRow] = []
        for y, held in zip(years, ends, strict=True):
            position = held.get(ticker)
            quantity = position.quantity if position else Decimal(0)
            cost = position.total_cost if position and position.total_cost.currency is BRL else ZERO
            income_of_year = paid.get((ticker, y), ZERO)
            if quantity or income_of_year.amount or (ticker, y) in moved:
                rows.append(YearRow(y, quantity, cost, income_of_year))
        history[ticker] = tuple(rows)
    return history


def _with_registry(
    lines: list[AssetLine],
    profiles: AssetProfileRepository,
    user_id: uuid.UUID,
    history: dict[str, tuple[YearRow, ...]],
) -> list[AssetLine]:
    rows = profiles.list_rows(user_id)
    filled = []
    for line in lines:
        row = rows.get(line.ticker)
        filled.append(
            replace(
                line,
                cnpj=row.cnpj if row else None,
                legal_name=row.legal_name if row else None,
                administrator=row.administrator if row else None,
                history=history.get(line.ticker, ()),
            )
        )
    return filled


def irpf_report(  # noqa: PLR0917 - os repositórios de tudo que vai para a declaração
    ledger: LedgerRepository,
    assets: AssetRepository,
    income: IncomeRepository,
    holdings: HoldingRepository,
    tax: TaxRepository,
    profiles: AssetProfileRepository,
    user_id: uuid.UUID,
    year: int,
    today: date,
    *,
    lending: LendingRepository | None = None,
) -> IrpfReport:
    rows = income.list_rows(user_id)
    all_income = [to_income_event(row) for row in rows]
    days = _declared_days(rows, all_income, income.jcp_approvals(user_id))
    estimated = {
        id(event) for event, row in zip(all_income, rows, strict=True) if row.origin == "auto"
    }
    data = load_tax_data(
        ledger,
        assets,
        tax,
        user_id,
        extra=((e.ticker, e.amount.currency) for e in all_income),
    )
    report = tax_report_from(data)
    lines, pending = _assets(data, year, report)
    received = [e for e in all_income if id(e) not in estimated and e.amount.currency is BRL]
    lines = _with_registry(
        lines,
        profiles,
        user_id,
        _history(data, received, {line.ticker for line in lines}, year, days),
    )
    pending += _holdings_of_year(list_holdings(holdings, user_id), year)

    events = [e for e in all_income if days[id(e)].year == year]
    jcp_moved = [
        JcpMoved(e.ticker, e.pay_date, days[id(e)], e.amount)
        for e in received
        if e.kind is IncomeKind.JCP
        and days[id(e)].year != e.pay_date.year
        and year in {days[id(e)].year, e.pay_date.year}
    ]
    jcp_moved.sort(key=lambda item: (item.pay_date, item.ticker))
    pending += jcp_receivables(jcp_moved, year, data.classes)
    reasons = {
        id(e): ESTIMATED_INCOME if id(e) in estimated else _income_reason(e, data.classes[e.ticker])
        for e in events
    }
    coded = [e for e in events if reasons[id(e)] is None]
    other = [
        OtherIncome(e.ticker, e.kind, e.amount, reason)
        for e in events
        if (reason := reasons[id(e)]) is not None
    ]

    mine = [m for m in report.months if m.month.year == year]
    upto = [m for m in report.months if m.month.year <= year]
    losses = (
        {pool: upto[-1].pools[pool].loss_after for pool in TaxPool}
        if upto
        else report.opening_losses
    )
    exempt = ZERO
    gains = ZERO
    for month in mine:
        exempt += month.pools[TaxPool.COMMON].exempt_gain
        for pool in month.pools.values():
            if pool.result.amount > 0:
                gains += pool.result
    return IrpfReport(
        year=year,
        years=_years(
            [*(_entry_date(e) for e in data.entries), *(days[id(e)] for e in all_income)], today
        ),
        codes_confirmed=codes_confirmed(year),
        assets=lines,
        pending=pending,
        dividends=_by_ticker(e for e in coded if e.kind is IncomeKind.DIVIDEND),
        fii_income=_by_ticker(e for e in coded if e.kind is IncomeKind.FII_INCOME),
        jcp=_by_ticker(e for e in coded if e.kind is IncomeKind.JCP),
        bonus=_bonus(data.entries, data.classes, year),
        exempt_stock_gains=exempt,
        other_income=other,
        months=mine,
        losses_end=losses,
        withholding_left_end=mine[-1].withholding_left if mine else ZERO,
        jcp_moved=jcp_moved,
        high_income=high_income(
            [e for e in all_income if id(e) not in estimated],
            data.classes,
            (gains + exempt).amount,
            year,
        ),
        lending=None if lending is None else year_total(lending_records(lending, user_id), year),
        gaps=_gaps_of(report.gaps, year),
        exempt_uncertain=_exempt_uncertain(mine),
        doubtful_losses=upto[-1].doubtful_losses if upto else frozenset(),
    )
