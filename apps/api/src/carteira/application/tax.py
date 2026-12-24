"""IR mensal de renda variável a partir do ledger (nada de imposto é guardado).

O ledger é reproduzido para obter cada venda com o resultado (preço médio com custos);
a classe de cada ativo diz a categoria: Ações, ETFs, BDRs e FIIs em reais entram na
apuração mensal. O resto fica de fora com o motivo: exterior (apuração anual, Lei
14.754/2023), ETF de renda fixa (regra própria), vendas de antes das regras cadastradas
(2005) e classes sem apuração em bolsa (renda fixa, fundos, Tesouro, cripto, outros).

Venda sem todo o custo (`CostGap`, caso custos-002): a conta segue com o que há, e o
relatório diz quais são, para a tela avisar antes de a pessoa pagar ou declarar.

O único dado fiscal guardado é o prejuízo a compensar de antes do primeiro lançamento
(`tax_opening_losses`); o saldo dos meses é sempre recalculado. A leitura (`load_tax_data`)
é separada da conta (`tax_report_from`) para o IRPF ler o banco uma vez só.
"""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    LedgerRepository,
    TaxRepository,
)
from carteira.application.allocation import resolve_classes
from carteira.domain.asset_group import rights_target
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Trade
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass, is_fixed_income_etf, is_unit_ticker
from carteira.domain.portfolio.position import SaleResult, replay
from carteira.domain.portfolio.rights import RightsMove, RightsSale, receipt_sales, rights_sales
from carteira.domain.tax.monthly import MonthTax, TaxableSale, monthly_tax
from carteira.domain.tax.rules import SaleKind, TaxPool, monthly_rules_cover

KIND_OF_CLASS: dict[AssetClass, SaleKind] = {
    AssetClass.ACOES: SaleKind.STOCK,
    AssetClass.ETFS: SaleKind.ETF,
    AssetClass.BDRS: SaleKind.BDR,
    AssetClass.FIIS: SaleKind.FII,
}
# Teto do prejuízo inicial digitado (R$ 1 trilhão): barra erro de digitação absurdo.
MAX_OPENING_LOSS = Decimal("1000000000000")
FOREIGN = "Exterior: apuração anual (Lei 14.754/2023), na aba Exterior."
BEFORE_RULES = "Antes de 2005: as regras dessa época não estão cadastradas no app."
FIXED_INCOME_ETF = "ETF de renda fixa: regra própria (Lei 13.043/2014), fora do DARF desta tela."
FII_DAY_TRADE = (
    "Day trade de FII: não há regra clara de compensação (só com FII ou só com day "
    "trade), confira com um contador."
)
RIGHTS_WITHOUT_PRICE = (
    "Venda de direitos sem preço no extrato: informe o valor recebido para apurar o imposto "
    "(15%, operações comuns)."
)
RECEIPT_SALE = (
    "Venda de recibo de subscrição: a regra do imposto ainda está em aberto (dúvida 32); "
    "confira com um contador."
)
OTHER_CLASS = (
    "Esta classe não tem apuração mensal aqui. Se for ação, FII, ETF ou BDR negociado em "
    "bolsa, ajuste a classe em Posições."
)


@dataclass(frozen=True, slots=True)
class CostGap:
    """Venda com o custo incompleto: o resultado dela muda quando ele entrar.

    `shortfall`: a venda passou do que havia em carteira, então falta uma compra antes
    dela. Sem isso, há ação recebida (ou direito comprado) sem o custo informado.
    """

    ticker: str
    day: date
    shortfall: bool


def cost_gaps(sales: Iterable[SaleResult]) -> list[CostGap]:
    """Uma por ativo, dia e motivo, da mais antiga para a mais nova."""
    found = {
        CostGap(sale.ticker, sale.trade_date, shortfall=sale.shortfall > 0)
        for sale in sales
        if sale.cost_pending
    }
    return sort_gaps(found)


def sort_gaps(gaps: Iterable[CostGap]) -> list[CostGap]:
    return sorted(gaps, key=lambda gap: (gap.day, gap.ticker, gap.shortfall))


@dataclass(frozen=True, slots=True)
class OutsideSale:
    """Venda que não entra na apuração mensal, com o motivo."""

    day: date
    ticker: str
    asset_class: AssetClass
    currency: Currency
    profit: Money
    reason: str
    day_trade: bool = False
    cost_pending: bool = False


@dataclass(frozen=True, slots=True)
class TaxReport:
    months: list[MonthTax]
    outside: list[OutsideSale]
    opening_losses: dict[TaxPool, Money]
    # Vendas em reais com o custo incompleto, dentro e fora da apuração mensal.
    gaps: list[CostGap]
    # O último dia em que cada ativo, em qualquer moeda, vendeu mais do que tinha: a compra
    # que falta é de antes dele, e até lá o preço médio e a posição podem estar errados.
    short_until: dict[str, date]


@dataclass(frozen=True, slots=True)
class TaxData:
    """Tudo o que a apuração lê do banco, carregado uma vez."""

    flagged: list[tuple[LedgerEntry, bool]]  # ledger com a marca de data de liquidação
    classes: dict[str, AssetClass]
    opening_losses: dict[TaxPool, Money]
    # id() da venda → a parte dela no IRRF impresso na nota de corretagem
    withheld: Mapping[int, Money] = field(default_factory=dict)
    # Movimentos de direitos e recibos (ADR 0030): a venda de direitos paga 15% (direitos-001).
    rights: Sequence[RightsMove] = ()

    @property
    def entries(self) -> list[LedgerEntry]:
        return [entry for entry, _ in self.flagged]


def entry_pairs(entries: Iterable[LedgerEntry]) -> set[tuple[str, Currency]]:
    """(ativo, moeda) de negociações e eventos: inclui o ativo que só tem bonificação."""
    pairs: set[tuple[str, Currency]] = set()
    for entry in entries:
        if isinstance(entry, Trade):
            pairs.add((entry.ticker, entry.unit_price.currency))
        elif isinstance(entry, CorporateEvent):
            pairs.add((entry.ticker, entry.currency))
    return pairs


def load_tax_data(
    ledger: LedgerRepository,
    assets: AssetRepository,
    tax: TaxRepository,
    user_id: uuid.UUID,
    extra: Iterable[tuple[str, Currency]] = (),
) -> TaxData:
    rows = ledger.list_ledger_for_tax(user_id)
    flagged = [(entry, flag) for entry, flag, _ in rows]
    pairs = entry_pairs(entry for entry, _ in flagged) | set(extra)
    return TaxData(
        flagged=flagged,
        classes=resolve_classes(sorted(pairs), assets.classes(user_id)),
        opening_losses=opening_losses(tax, user_id),
        withheld={
            id(entry): Money(held, Currency.BRL) for entry, _, held in rows if held is not None
        },
        rights=ledger.list_rights_for_tax(user_id),
    )


def opening_losses(tax: TaxRepository, user_id: uuid.UUID) -> dict[TaxPool, Money]:
    saved = tax.opening_losses(user_id)
    return {pool: Money(saved.get(pool.value, Decimal(0)), Currency.BRL) for pool in TaxPool}


def set_opening_losses(
    tax: TaxRepository, user_id: uuid.UUID, losses: Mapping[TaxPool, Decimal]
) -> None:
    for amount in losses.values():
        if not amount.is_finite() or amount < 0 or amount >= MAX_OPENING_LOSS:
            raise InvalidTransactionError("Prejuízo a compensar fora do intervalo aceito.")
    tax.set_opening_losses(user_id, {pool.value: amount for pool, amount in losses.items()})


def _outside_reason(trade: Trade, asset_class: AssetClass) -> str | None:
    if trade.unit_price.currency is not Currency.BRL:
        return FOREIGN
    if not monthly_rules_cover(trade.trade_date):
        return BEFORE_RULES
    if asset_class not in KIND_OF_CLASS:
        return OTHER_CLASS
    if asset_class is AssetClass.ETFS and is_fixed_income_etf(trade.ticker):
        return FIXED_INCOME_ETF
    return None


def tax_report_from(data: TaxData) -> TaxReport:
    settlement = {id(entry) for entry, flag in data.flagged if flag}
    sales: list[TaxableSale] = []
    outside: list[OutsideSale] = []
    steps = [
        (trade, step) for step in replay(data.entries) if isinstance(trade := step.entry, Trade)
    ]
    # Num dia com day trade, o IRRF impresso na nota mistura o 1% do day trade com o
    # 0,005% e é repartido entre todas as vendas: as vendas do dia ficam estimadas.
    day_trade_days = {trade.trade_date for trade, step in steps if step.day_trade is not None}
    short_until: dict[str, date] = {}
    for trade, step in steps:
        if any(result.shortfall > 0 for result in step.sales):
            last = short_until.get(trade.ticker, trade.trade_date)
            short_until[trade.ticker] = max(last, trade.trade_date)
    for trade, step in steps:
        withheld = None if trade.trade_date in day_trade_days else data.withheld.get(id(trade))
        for result in step.sales:  # só venda gera resultado
            asset_class = data.classes[trade.ticker]
            reason = _outside_reason(trade, asset_class)
            if reason is None and result.day_trade and asset_class is AssetClass.FIIS:
                reason = FII_DAY_TRADE
            if reason is not None:
                outside.append(
                    OutsideSale(
                        trade.trade_date,
                        trade.ticker,
                        asset_class,
                        trade.unit_price.currency,
                        result.profit,
                        reason,
                        day_trade=result.day_trade,
                        cost_pending=result.cost_pending,
                    )
                )
                continue
            kind = KIND_OF_CLASS[asset_class]
            sales.append(
                TaxableSale(
                    day=trade.trade_date,
                    ticker=trade.ticker,
                    kind=kind,
                    gross=result.gross or trade.gross_value,
                    profit=result.profit,
                    settlement_date=id(trade) in settlement,
                    cost_pending=result.cost_pending,
                    cost_may_change=not result.cost_pending
                    and trade.ticker in short_until
                    and trade.trade_date <= short_until[trade.ticker],
                    is_unit=kind is SaleKind.STOCK and is_unit_ticker(trade.ticker),
                    withheld=withheld,
                    day_trade=result.day_trade,
                )
            )
    gaps = set(
        cost_gaps(
            result
            for trade, step in steps
            if trade.unit_price.currency is Currency.BRL
            for result in step.sales
        )
    )
    for right in rights_sales(data.rights):
        _add_rights_sale(right, data, sales, outside)
        if right.cost_pending:
            gaps.add(CostGap(right.ticker, right.day, shortfall=False))
    for receipt in receipt_sales(data.rights):
        outside.append(
            OutsideSale(
                receipt.day,
                receipt.ticker,
                _rights_class(receipt.ticker, data),
                Currency.BRL,
                Money(Decimal(0), Currency.BRL),
                RECEIPT_SALE,
            )
        )
    months = monthly_tax(sales, opening_losses=data.opening_losses)
    return TaxReport(months, outside, data.opening_losses, sort_gaps(gaps), short_until)


def _add_rights_sale(
    right: RightsSale, data: TaxData, sales: list[TaxableSale], outside: list[OutsideSale]
) -> None:
    """Venda de direito (caso direitos-001): operações comuns a 15%, nunca isenta, fora do
    limite de R$ 20 mil das ações. A data é a do extrato (liquidação): fica estimada."""
    gross, profit = right.gross, right.profit
    reason = None
    if gross is None or profit is None:
        reason = RIGHTS_WITHOUT_PRICE
    elif gross.currency is not Currency.BRL:
        reason = FOREIGN
    elif not monthly_rules_cover(right.day):
        reason = BEFORE_RULES
    if reason is not None or gross is None or profit is None:
        outside.append(
            OutsideSale(
                right.day,
                right.ticker,
                _rights_class(right.ticker, data),
                Currency.BRL,
                profit or Money(Decimal(0), Currency.BRL),
                reason or RIGHTS_WITHOUT_PRICE,
                cost_pending=right.cost_pending,
            )
        )
        return
    sales.append(
        TaxableSale(
            day=right.day,
            ticker=right.ticker,
            kind=SaleKind.RIGHTS,
            gross=gross,
            profit=profit,
            settlement_date=True,
            cost_pending=right.cost_pending,
        )
    )


def _rights_class(code: str, data: TaxData) -> AssetClass:
    """Classe do ativo principal do direito ou recibo (só para exibir o que fica fora)."""
    main = rights_target(code) or ""
    known = data.classes.get(main)
    if known is not None:
        return known
    return AssetClass.FIIS if main.endswith("11") else AssetClass.ACOES


def tax_report(
    ledger: LedgerRepository, assets: AssetRepository, tax: TaxRepository, user_id: uuid.UUID
) -> TaxReport:
    return tax_report_from(load_tax_data(ledger, assets, tax, user_id))
