"""Posição e preço médio derivados do ledger.

Regras:
- Compra soma quantidade e custo (preço x quantidade + custos da operação).
- Venda não altera o preço médio: baixa o custo proporcional e registra o resultado
  realizado (valor líquido da venda - custo baixado). Vender tudo baixa o custo exato.
- Desdobramento/grupamento: quantidade x to / from (proporção inteira, exata quando
  divisível); custo total mantido.
- Eventos da B3 (`CorporateEvent`): desdobro soma as ações recebidas e grupamento
  define a nova quantidade, ambos sem mudar o custo total (exigem posição);
  bonificação e subscrição somam ações e o custo informado. Custo ainda não
  informado marca a posição (`cost_pending`) e as vendas feitas com ela, até a
  posição zerar.
- Amortização: o capital devolvido (cotas x valor por cota) sai do custo total e a
  quantidade fica igual. Não pode passar das cotas nem do custo que havia: o que passa do
  custo é ganho, e o app não o calcula (dúvida 35).
- Ordem: por data; na mesma data, eventos corporativos (data-ex) antes das
  negociações. A amortização vem depois delas: vale quem tinha a cota no fim da data com.
- Day trade (compra e venda do mesmo ticker no mesmo dia): a quantidade casada é a
  menor entre a comprada e a vendida no dia; ela fica fora da posição e do preço médio
  (IN RFB 1.585/2015, art. 65, § 2º: o estoque anterior não entra). O resultado do day
  trade usa o custo médio das compras do dia e o valor médio das vendas do dia, então
  não depende da ordem de importação (a B3 não informa a sequência intradiária; a
  regra oficial casa pela ordem dos negócios, dúvida 5 de docs/fiscal/duvidas.md).
  A sobra de um lado só (compra a mais entra na posição pelo custo médio do dia;
  venda a mais sai da posição pelo preço médio) segue como operação comum. Só em
  reais (bolsa no Brasil).
- Exterior (dólar), compra e venda no mesmo dia: não é day trade (a Lei 14.754/2023 não
  separa). A venda sai primeiro do que já havia em carteira, pelo preço médio; o que
  passar disso sai das compras do dia, pelo custo médio delas; o resto das compras entra
  na posição. O resultado do dia e a posição não dependem da ordem de importação: com duas
  vendas no dia, ela só decide qual leva cada parte do custo (caso exterior-003, dúvida 33).
  `abroad=True` vale para o ledger do exterior já convertido em reais.
- Moedas misturadas no mesmo dia são recusadas (`UnsupportedOperationError`).
- Posição zerada sai das posições abertas. Venda maior que a posição é recusada, menos a
  que a pessoa aceitou lançar para corrigir depois (`Trade.accepts_shortfall`): ela zera a
  posição, o custo é só o do que havia e a parte sem compra vai em `shortfall`, com o custo
  a informar. Lançada a compra que faltava, tudo se acerta sozinho.
- Contas no contexto DOMAIN_DECIMAL_CONTEXT (34 dígitos significativos).
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
from types import MappingProxyType
from typing import assert_never

from carteira.domain.errors import (
    CurrencyMismatchError,
    DomainError,
    InsufficientPositionError,
    InvalidTransactionError,
    NoPositionError,
    UnsupportedOperationError,
)
from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Split,
    Trade,
    TradeSide,
)
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money

# Na mesma data: eventos antes das negociações, em ordem fixa por tipo (a ordem da
# lista, que vem do banco, não pode mudar o resultado).
_EVENT_RANK = {
    CorporateEventKind.REVERSE_SPLIT: 0,
    CorporateEventKind.SPLIT: 1,
    CorporateEventKind.BONUS: 2,
    CorporateEventKind.SUBSCRIPTION: 3,
    CorporateEventKind.AMORTIZATION: 20,  # depois das negociações: fim da data com
}
_SPLIT_RANK = 1
_TRADES_AFTER = 10
BREAKS_SAVED_REASON = "Conflita com lançamentos já salvos deste ativo."
# Teto de lançamentos reaplicados quando um candidato quebra um lançamento salvo
# (decisão candidato a candidato): protege a API de um extrato montado para ser lento.
MAX_RECHECK_WORK = 2_000_000


@dataclass(frozen=True, slots=True)
class Position:
    ticker: str
    quantity: Decimal
    total_cost: Money
    cost_pending: bool = False  # bonificação/subscrição sem custo informado

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise InvalidTransactionError("Posição aberta deve ter quantidade positiva.")

    @property
    def average_cost(self) -> Money:
        """Custo total / quantidade (34 dígitos; arredondar só na exibição)."""
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return Money(self.total_cost.amount / self.quantity, self.total_cost.currency)


@dataclass(frozen=True, slots=True)
class SaleResult:
    trade_date: date
    ticker: str
    quantity: Decimal
    proceeds: Money
    cost_basis: Money
    cost_pending: bool = False  # custo baixado inclui ações com custo a informar
    day_trade: bool = False  # parte casada com compra do mesmo dia (day trade)
    # Valor da alienação (preço x quantidade, sem custos) desta parte da venda.
    gross: Money | None = None
    # Quanto foi vendido além do que havia (venda aceita para corrigir depois).
    shortfall: Decimal = Decimal(0)

    @property
    def profit(self) -> Money:
        """Resultado realizado: positivo é lucro, negativo é prejuízo."""
        return self.proceeds - self.cost_basis


@dataclass(frozen=True, slots=True)
class PortfolioState:
    positions: Mapping[str, Position] = field(hash=False)
    realized: tuple[SaleResult, ...]

    def __post_init__(self) -> None:
        # Cópia somente leitura: quem chamou não consegue alterar o estado depois.
        object.__setattr__(self, "positions", MappingProxyType(dict(self.positions)))
        object.__setattr__(self, "realized", tuple(self.realized))


@dataclass(frozen=True, slots=True)
class ReplayStep:
    """Um lançamento já aplicado, com o resultado da venda quando for uma venda.

    Venda com day trade se divide: `day_trade` é a parte casada com compras do mesmo
    dia e `sale` a parte que sai da posição (operação comum); uma delas pode faltar.
    """

    entry: LedgerEntry
    sale: SaleResult | None
    day_trade: SaleResult | None = None

    @property
    def sales(self) -> tuple[SaleResult, ...]:
        return tuple(part for part in (self.day_trade, self.sale) if part is not None)


@dataclass(frozen=True, slots=True)
class CandidateOutcome:
    """Quais lançamentos novos cabem no ledger salvo (índices em `candidates`)."""

    accepted: tuple[int, ...]
    rejected: tuple[tuple[int, str], ...]  # (índice, motivo para a pessoa)


type _DayKey = tuple[date, str]


@dataclass(slots=True)
class _DayGroup:
    """Compras e vendas de um ticker num dia com os dois lados (day trade).

    `matched` = quantidade casada; `buys_left`/`sells_left` = quanto dela ainda falta
    atribuir aos lançamentos do dia, na ordem de processamento. Os valores usam as
    médias do dia, então a ordem só decide **qual** lançamento leva a parte casada.
    """

    bought: Decimal
    sold: Decimal
    buy_cost: Money  # preço x quantidade + custos das compras do dia
    sell_net: Money  # preço x quantidade - custos das vendas do dia
    sell_gross: Money  # preço x quantidade das vendas do dia
    buys_left: Decimal
    sells_left: Decimal

    def share_of_buys(self, quantity: Decimal) -> Money:
        return Money(self.buy_cost.amount * quantity / self.bought, self.buy_cost.currency)

    def share_of_sells(self, value: Money, quantity: Decimal) -> Money:
        return Money(value.amount * quantity / self.sold, value.currency)


@dataclass(slots=True)
class _AbroadDay:
    """Compras e vendas de um ativo do exterior no mesmo dia (caso exterior-003).

    As vendas são aplicadas antes das compras do dia (`_date_and_rank`): `sold` = quanto
    delas saiu das compras do dia; `assigned` = quanto disso já foi atribuído às compras.
    """

    bought: Decimal
    buy_cost: Money  # preço x quantidade + custos das compras do dia
    sold: Decimal = Decimal(0)
    assigned: Decimal = Decimal(0)

    def cost_of(self, quantity: Decimal) -> Money:
        return Money(self.buy_cost.amount * quantity / self.bought, self.buy_cost.currency)


def _day_groups(
    entries: Sequence[LedgerEntry], *, abroad: bool = False
) -> dict[_DayKey, _DayGroup | _AbroadDay | None]:
    """Dias com compra e venda do mesmo ticker; None = moedas misturadas (sem suporte)."""
    trades: defaultdict[_DayKey, list[Trade]] = defaultdict(list)
    for entry in entries:
        if isinstance(entry, Trade):
            trades[(entry.trade_date, entry.ticker)].append(entry)
    groups: dict[_DayKey, _DayGroup | _AbroadDay | None] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for key, items in trades.items():
            if {item.side for item in items} != set(TradeSide):
                continue
            currencies = {item.unit_price.currency for item in items}
            if len(currencies) > 1:
                groups[key] = None
                continue
            [currency] = currencies
            zero = Money.zero(currency)
            buys = [item for item in items if item.side is TradeSide.BUY]
            sells = [item for item in items if item.side is TradeSide.SELL]
            bought = sum((item.quantity for item in buys), Decimal(0))
            buy_cost = _sum(zero, (item.gross_value + item.fees for item in buys))
            if abroad or currency is not Currency.BRL:
                groups[key] = _AbroadDay(bought=bought, buy_cost=buy_cost)
                continue
            sold = sum((item.quantity for item in sells), Decimal(0))
            matched = min(bought, sold)
            groups[key] = _DayGroup(
                bought=bought,
                sold=sold,
                buy_cost=buy_cost,
                sell_net=_sum(zero, (item.gross_value - item.fees for item in sells)),
                sell_gross=_sum(zero, (item.gross_value for item in sells)),
                buys_left=matched,
                sells_left=matched,
            )
    return groups


def _sum(zero: Money, values: Iterable[Money]) -> Money:
    total = zero
    for value in values:
        total += value
    return total


class _Engine:
    """Aplica lançamentos em ordem; cada passo roda no contexto decimal do domínio.

    Um lançamento que não cabe levanta erro **antes** de mudar o estado. Recebe todos
    os lançamentos que vai aplicar para separar o day trade de cada dia. `abroad`: o
    ledger é do exterior, mesmo com os valores já em reais (`domain/tax/foreign.py`).
    """

    def __init__(self, entries: Sequence[LedgerEntry], *, abroad: bool = False) -> None:
        self.positions: dict[str, Position] = {}
        self._groups = _day_groups(entries, abroad=abroad)

    def apply(self, entry: LedgerEntry) -> ReplayStep:
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            if isinstance(entry, Split):
                _apply_split(self.positions, entry)
                return ReplayStep(entry, None)
            if isinstance(entry, CorporateEvent):
                _apply_event(self.positions, entry)
                return ReplayStep(entry, None)
            key = (entry.trade_date, entry.ticker)
            if key in self._groups:
                group = self._groups[key]
                if isinstance(group, _AbroadDay):
                    return self._apply_abroad(entry, group)
                return self._apply_day_trade(entry, group)
            match entry.side:
                case TradeSide.BUY:
                    _apply_buy(self.positions, entry)
                    return ReplayStep(entry, None)
                case TradeSide.SELL:
                    return ReplayStep(entry, _apply_sell(self.positions, entry))
                case _:  # pragma: no cover - checagem de exaustividade (mypy)
                    assert_never(entry.side)

    def _apply_abroad(self, trade: Trade, day: _AbroadDay) -> ReplayStep:
        if trade.side is TradeSide.BUY:
            matched = min(trade.quantity, day.sold - day.assigned)
            rest = trade.quantity - matched
            if rest > 0:
                _add_to_position(self.positions, trade.ticker, rest, day.cost_of(rest))
            day.assigned += matched
            return ReplayStep(trade, None)
        current = self.positions.get(trade.ticker)
        held = current.quantity if current is not None else Decimal(0)
        before = min(trade.quantity, held)
        today = min(trade.quantity - before, day.bought - day.sold)
        missing = trade.quantity - before - today
        if missing > 0 and not trade.accepts_shortfall:
            raise InsufficientPositionError(
                trade.ticker, requested=trade.quantity, held=held + day.bought - day.sold
            )
        cost, pending = _take(self.positions, trade, before)
        day.sold += today
        sale = SaleResult(
            trade_date=trade.trade_date,
            ticker=trade.ticker,
            quantity=trade.quantity,
            proceeds=trade.gross_value - trade.fees,
            cost_basis=cost + day.cost_of(today),
            cost_pending=pending or missing > 0,
            gross=trade.gross_value,
            shortfall=missing,
        )
        return ReplayStep(trade, sale)

    def _apply_day_trade(self, trade: Trade, group: _DayGroup | None) -> ReplayStep:
        if group is None:
            raise UnsupportedOperationError(
                f"Compra e venda de {trade.ticker} no mesmo dia em moedas diferentes: "
                "confira a moeda dos lançamentos.",
                ticker=trade.ticker,
                trade_date=trade.trade_date,
            )
        if trade.side is TradeSide.BUY:
            matched = min(trade.quantity, group.buys_left)
            rest = trade.quantity - matched
            if rest > 0:
                _add_to_position(self.positions, trade.ticker, rest, group.share_of_buys(rest))
            group.buys_left -= matched
            return ReplayStep(trade, None)
        matched = min(trade.quantity, group.sells_left)
        rest = trade.quantity - matched
        sale = None
        if rest > 0:
            # Valida e baixa a sobra antes de mexer no grupo (erro sem mudar o estado).
            sale = _sell_from_position(
                self.positions,
                trade,
                rest,
                proceeds=group.share_of_sells(group.sell_net, rest),
                gross=group.share_of_sells(group.sell_gross, rest),
            )
        group.sells_left -= matched
        day_trade = None
        if matched > 0:
            day_trade = SaleResult(
                trade_date=trade.trade_date,
                ticker=trade.ticker,
                quantity=matched,
                proceeds=group.share_of_sells(group.sell_net, matched),
                cost_basis=group.share_of_buys(matched),
                day_trade=True,
                gross=group.share_of_sells(group.sell_gross, matched),
            )
        return ReplayStep(trade, sale, day_trade)


def _ordered(entries: Iterable[LedgerEntry], *, abroad: bool = False) -> list[LedgerEntry]:
    keyed = (
        (*_date_and_rank(entry, abroad=abroad), index, entry) for index, entry in enumerate(entries)
    )
    return [item[-1] for item in sorted(keyed, key=lambda item: item[:3])]


def build_portfolio(entries: Iterable[LedgerEntry]) -> PortfolioState:
    ordered = _ordered(entries)
    engine = _Engine(ordered)
    realized = [sale for entry in ordered for sale in engine.apply(entry).sales]
    return PortfolioState(positions=engine.positions, realized=tuple(realized))


def replay(entries: Iterable[LedgerEntry], *, abroad: bool = False) -> Iterator[ReplayStep]:
    """Reproduz o ledger na ordem de processamento, um passo por lançamento.

    Base das séries no tempo (aportes, valor aplicado) e da apuração do IR. `abroad`: ver
    `_Engine`.
    """
    ordered = _ordered(entries, abroad=abroad)
    engine = _Engine(ordered, abroad=abroad)
    for entry in ordered:
        yield engine.apply(entry)


def replay_with_positions(
    entries: Iterable[LedgerEntry],
) -> Iterator[tuple[ReplayStep, Position | None]]:
    """Como `replay`, com a posição do ativo de cada passo logo depois dele (`None` =
    zerada). Base do histórico do ativo."""
    ordered = _ordered(entries)
    engine = _Engine(ordered)
    for entry in ordered:
        step = engine.apply(entry)
        yield step, engine.positions.get(entry.ticker)


def positions_at(
    entries: Iterable[LedgerEntry], dates: Sequence[date], *, abroad: bool = False
) -> list[dict[str, Position]]:
    """Posições abertas no fim de cada data (em ordem crescente), numa passada só.

    Base das séries de valor no tempo: cada foto é uma cópia, segura para guardar.
    `abroad`: ver `_Engine`.
    """
    pictures: list[dict[str, Position]] = []
    pending = _ordered(entries, abroad=abroad)
    engine = _Engine(pending, abroad=abroad)
    index = 0
    for day in sorted(dates):
        while index < len(pending) and _date_and_rank(pending[index])[0] <= day:
            engine.apply(pending[index])
            index += 1
        pictures.append(dict(engine.positions))
    return pictures


def quantities_at(
    entries: Iterable[LedgerEntry], wanted: Iterable[tuple[str, date]]
) -> dict[tuple[str, date], Decimal]:
    """Quantidade de cada ativo pedido no fim da data dele (ausente = sem posição).

    Uma passada só e sem guardar fotos: custa lançamentos mais pares, não ativos vezes
    datas como `positions_at`.
    """
    by_day: defaultdict[date, set[str]] = defaultdict(set)
    for ticker, day in wanted:
        by_day[day].add(ticker)
    held: dict[tuple[str, date], Decimal] = {}
    pending = _ordered(entries)
    engine = _Engine(pending)
    index = 0
    for day in sorted(by_day):
        while index < len(pending) and _date_and_rank(pending[index])[0] <= day:
            engine.apply(pending[index])
            index += 1
        for ticker in by_day[day]:
            position = engine.positions.get(ticker)
            if position is not None and position.quantity > 0:
                held[(ticker, day)] = position.quantity
    return held


def apply_candidates(
    existing: Sequence[LedgerEntry], candidates: Sequence[LedgerEntry]
) -> CandidateOutcome:
    """Separa os lançamentos novos que cabem no ledger salvo dos que não cabem.

    Para extratos que começam no meio do histórico (venda sem a compra anterior,
    desdobro de ativo que veio de outra corretora): o que não fecha é recusado com o
    motivo, e o resto entra. Regras:
    - day trade (entre candidatos ou com um salvo) entra como qualquer lançamento;
    - um candidato que não cabe (venda maior que a posição, evento sem posição) é
      recusado e o estado segue como se ele não existisse;
    - um candidato que faria um lançamento **salvo** deixar de caber também é recusado
      (o salvo nunca é descartado);
    - ledger salvo inconsistente levanta o erro, como `build_portfolio`.
    Ativos não interferem entre si, então cada um é verificado em separado.
    """
    rejected: dict[int, str] = {}
    # Uma passada só para separar por ativo (não uma por ativo: seria quadrático).
    saved_by: defaultdict[str, list[_Tagged]] = defaultdict(list)
    new_by: defaultdict[str, list[_Tagged]] = defaultdict(list)
    for entry in existing:
        saved_by[entry.ticker].append((entry, None))
    for index, entry in enumerate(candidates):
        if index not in rejected:
            new_by[entry.ticker].append((entry, index))
    budget = _Budget(MAX_RECHECK_WORK)
    for ticker in sorted(new_by):
        _check_ticker(saved_by.get(ticker, []), new_by[ticker], rejected, budget)
    accepted = tuple(index for index in range(len(candidates)) if index not in rejected)
    return CandidateOutcome(accepted=accepted, rejected=tuple(sorted(rejected.items())))


type _Tagged = tuple[LedgerEntry, int | None]  # índice do candidato; None = salvo


@dataclass(slots=True)
class _Budget:
    """Trabalho que ainda cabe na importação inteira (somado entre os ativos)."""

    left: int


def _check_ticker(
    saved: list[_Tagged], new: list[_Tagged], rejected: dict[int, str], budget: _Budget
) -> None:
    if _first_pass(saved, new, rejected, budget) is None:
        return
    # Um lançamento salvo deixou de caber. Sem candidatos ele cabe? Se não, o ledger
    # salvo já estava inconsistente: erro, como em `build_portfolio`.
    base = _run(saved, {}, skip_failed_candidates=False)
    if base is not None:
        raise base[1]
    _spend(budget, len(new) * (len(saved) + len(new)), saved, new)
    # Decide candidato a candidato, na ordem: entra só o que mantém tudo cabendo.
    accepted: list[_Tagged] = []
    for item in sorted(new, key=_tagged_order):
        index = item[1]
        if index is None or index in rejected:
            continue
        failure = _run([*saved, *accepted, item], {}, skip_failed_candidates=False)
        if failure is None:
            accepted.append(item)
        else:
            failed_index, error = failure
            rejected[index] = str(error) if failed_index == index else BREAKS_SAVED_REASON


def _spend(budget: _Budget, work: int, saved: list[_Tagged], new: list[_Tagged]) -> None:
    if work > budget.left:
        ticker = saved[0][0].ticker if saved else new[0][0].ticker
        raise UnsupportedOperationError(
            f"Lançamentos demais de {ticker} conflitam com os já salvos. Desfaça a "
            "importação anterior deste período e importe de novo.",
            ticker=ticker,
            trade_date=_date_and_rank(new[0][0])[0],
        )
    budget.left -= work


def _first_pass(
    saved: list[_Tagged], new: list[_Tagged], rejected: dict[int, str], budget: _Budget
) -> tuple[int | None, DomainError] | None:
    """Aplica tudo pulando os candidatos que não cabem.

    Um candidato recusado num dia de day trade mudaria a quantidade casada daquele dia:
    refaz sem ele (cada volta gasta do orçamento), até nenhuma recusa nova mexer num dia
    de day trade. Assim o estado segue mesmo como se o recusado não existisse.
    """
    items = saved + new
    days = set(_day_groups([entry for entry, _ in items]))
    dropped: dict[int, str] = {}  # recusados em dia de day trade: saem da próxima volta
    while True:
        local: dict[int, str] = {}
        kept = [item for item in items if item[1] is None or item[1] not in dropped]
        failure = _run(kept, local, skip_failed_candidates=True)
        in_day_trade = {
            index: local[index]
            for entry, index in new
            if index is not None
            and index in local
            and isinstance(entry, Trade)
            and (entry.trade_date, entry.ticker) in days
        }
        if failure is not None or not in_day_trade:
            rejected.update(dropped)
            rejected.update(local)
            return failure
        dropped.update(in_day_trade)
        _spend(budget, len(items), saved, new)


def _run(
    items: list[_Tagged], rejected: dict[int, str], *, skip_failed_candidates: bool
) -> tuple[int | None, DomainError] | None:
    """Aplica em ordem; devolve (índice ou None, erro) do primeiro que não coube.

    Com `skip_failed_candidates`, candidatos que não cabem vão para `rejected` e o
    processamento segue; só um salvo que não cabe interrompe.
    """
    ordered = sorted(items, key=_tagged_order)
    engine = _Engine([entry for entry, _ in ordered])
    for entry, index in ordered:
        try:
            engine.apply(entry)
        except DomainError as exc:
            if index is None or not skip_failed_candidates:
                return (index, exc)
            rejected[index] = str(exc)
    return None


def _tagged_order(item: _Tagged) -> tuple[date, int, int, int]:
    entry, index = item
    day, rank = _date_and_rank(entry)
    # Salvos antes dos candidatos na mesma data e tipo: ordem estável e previsível.
    return (day, rank, 0 if index is None else 1, index or 0)


def _date_and_rank(entry: LedgerEntry, *, abroad: bool = False) -> tuple[date, int]:
    if isinstance(entry, Split):
        return (entry.ex_date, _SPLIT_RANK)
    if isinstance(entry, CorporateEvent):
        return (entry.event_date, _EVENT_RANK[entry.kind])
    foreign = abroad or entry.unit_price.currency is not Currency.BRL
    # Exterior: as vendas do dia antes das compras (elas saem primeiro do que já havia).
    after_sales = foreign and entry.side is TradeSide.BUY
    return (entry.trade_date, _TRADES_AFTER + 1 if after_sales else _TRADES_AFTER)


def _apply_buy(positions: dict[str, Position], trade: Trade) -> None:
    _add_to_position(positions, trade.ticker, trade.quantity, trade.gross_value + trade.fees)


def _add_to_position(
    positions: dict[str, Position], ticker: str, quantity: Decimal, cost: Money
) -> None:
    current = positions.get(ticker)
    if current is None:
        positions[ticker] = Position(ticker, quantity, cost)
        return
    positions[ticker] = Position(
        ticker, current.quantity + quantity, current.total_cost + cost, current.cost_pending
    )


def _apply_sell(positions: dict[str, Position], trade: Trade) -> SaleResult:
    return _sell_from_position(
        positions,
        trade,
        trade.quantity,
        proceeds=trade.gross_value - trade.fees,
        gross=trade.gross_value,
    )


def _sell_from_position(
    positions: dict[str, Position],
    trade: Trade,
    quantity: Decimal,
    *,
    proceeds: Money,
    gross: Money,
) -> SaleResult:
    current = positions.get(trade.ticker)
    held = current.quantity if current is not None else Decimal(0)
    if quantity > held and not trade.accepts_shortfall:
        raise InsufficientPositionError(trade.ticker, requested=quantity, held=held)
    taken = min(quantity, held)
    cost_basis, pending = _take(positions, trade, taken)
    return SaleResult(
        trade_date=trade.trade_date,
        ticker=trade.ticker,
        quantity=quantity,
        proceeds=proceeds,
        cost_basis=cost_basis,
        cost_pending=pending or quantity > taken,
        gross=gross,
        shortfall=quantity - taken,
    )


def _take(positions: dict[str, Position], trade: Trade, quantity: Decimal) -> tuple[Money, bool]:
    """Baixa `quantity` (que a posição tem) e devolve o custo e se há custo a informar."""
    current = positions.get(trade.ticker)
    if current is None:
        return Money.zero(trade.unit_price.currency), False
    if trade.unit_price.currency != current.total_cost.currency:
        raise CurrencyMismatchError(
            f"Venda de {trade.ticker} em moeda diferente da posição em carteira."
        )
    if quantity == current.quantity:
        del positions[trade.ticker]
        return current.total_cost, current.cost_pending
    cost = Money(
        current.total_cost.amount * quantity / current.quantity, current.total_cost.currency
    )
    positions[trade.ticker] = Position(
        trade.ticker,
        current.quantity - quantity,
        current.total_cost - cost,
        current.cost_pending,
    )
    return cost, current.cost_pending


def _apply_split(positions: dict[str, Position], split: Split) -> None:
    current = positions.get(split.ticker)
    if current is None:
        return
    # Multiplica antes de dividir: exato sempre que a quantidade for divisível.
    quantity = current.quantity * split.to_quantity / split.from_quantity
    positions[split.ticker] = Position(
        split.ticker, quantity, current.total_cost, current.cost_pending
    )


def _apply_event(positions: dict[str, Position], event: CorporateEvent) -> None:
    current = positions.get(event.ticker)
    if current is not None and current.total_cost.currency != event.currency:
        raise CurrencyMismatchError(
            f"Evento de {event.ticker} em moeda diferente da posição em carteira."
        )
    match event.kind:
        case CorporateEventKind.SPLIT | CorporateEventKind.REVERSE_SPLIT:
            if current is None:
                raise NoPositionError(event.ticker, event.event_date)
            if (
                event.kind is CorporateEventKind.REVERSE_SPLIT
                and event.quantity >= current.quantity
            ):
                raise InvalidTransactionError(
                    f"Grupamento de {event.ticker} deveria reduzir a quantidade em carteira."
                )
            quantity = (
                current.quantity + event.quantity
                if event.kind is CorporateEventKind.SPLIT
                else event.quantity
            )
            positions[event.ticker] = Position(
                event.ticker, quantity, current.total_cost, current.cost_pending
            )
        case CorporateEventKind.BONUS | CorporateEventKind.SUBSCRIPTION:
            if current is None:
                positions[event.ticker] = Position(
                    event.ticker, event.quantity, event.added_cost, event.cost_pending
                )
                return
            positions[event.ticker] = Position(
                event.ticker,
                current.quantity + event.quantity,
                current.total_cost + event.added_cost,
                current.cost_pending or event.cost_pending,
            )
        case CorporateEventKind.AMORTIZATION:
            if current is None:
                raise NoPositionError(event.ticker, event.event_date)
            if event.quantity > current.quantity:
                raise InvalidTransactionError(
                    f"Amortização de {event.ticker} com mais cotas do que havia na data com."
                )
            left = current.total_cost + event.added_cost
            if left.amount < 0:
                raise InvalidTransactionError(
                    f"A devolução de capital de {event.ticker} passa do custo das cotas. "
                    "Lance só até o custo: o que passar pode ter imposto, confira com um contador."
                )
            positions[event.ticker] = Position(
                event.ticker, current.quantity, left, current.cost_pending
            )
        case _:  # pragma: no cover - checagem de exaustividade (mypy)
            assert_never(event.kind)
