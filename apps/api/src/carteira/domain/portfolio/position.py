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
- Ordem: por data; na mesma data, eventos corporativos (data-ex) antes das
  negociações. Compra e venda do mesmo ticker no mesmo dia (day trade) são
  recusadas: o resultado dependeria da ordem de importação, e a B3 não informa a
  sequência intradiária. Vendas no mesmo dia podem vir em qualquer ordem.
- Posição zerada sai das posições abertas. Venda a descoberto não é suportada.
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
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Money

# Na mesma data: eventos antes das negociações, em ordem fixa por tipo (a ordem da
# lista, que vem do banco, não pode mudar o resultado).
_EVENT_RANK = {
    CorporateEventKind.REVERSE_SPLIT: 0,
    CorporateEventKind.SPLIT: 1,
    CorporateEventKind.BONUS: 2,
    CorporateEventKind.SUBSCRIPTION: 3,
}
_SPLIT_RANK = 1
_TRADES_AFTER = 10
DAY_TRADE_REASON = "Compra e venda no mesmo dia (day trade) ainda não são suportadas."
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
    """Um lançamento já aplicado, com o resultado da venda quando for uma venda."""

    entry: LedgerEntry
    sale: SaleResult | None


@dataclass(frozen=True, slots=True)
class CandidateOutcome:
    """Quais lançamentos novos cabem no ledger salvo (índices em `candidates`)."""

    accepted: tuple[int, ...]
    rejected: tuple[tuple[int, str], ...]  # (índice, motivo para a pessoa)


class _Engine:
    """Aplica lançamentos em ordem; cada passo roda no contexto decimal do domínio.

    Um lançamento que não cabe levanta erro **antes** de mudar o estado.
    """

    def __init__(self) -> None:
        self.positions: dict[str, Position] = {}

    def apply(self, entry: LedgerEntry) -> SaleResult | None:
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            if isinstance(entry, Split):
                _apply_split(self.positions, entry)
                return None
            if isinstance(entry, CorporateEvent):
                _apply_event(self.positions, entry)
                return None
            match entry.side:
                case TradeSide.BUY:
                    _apply_buy(self.positions, entry)
                    return None
                case TradeSide.SELL:
                    return _apply_sell(self.positions, entry)
                case _:  # pragma: no cover - checagem de exaustividade (mypy)
                    assert_never(entry.side)


def _ordered(entries: Iterable[LedgerEntry]) -> list[LedgerEntry]:
    ordered = [entry for _, entry in sorted(enumerate(entries), key=_processing_order)]
    _reject_same_day_buy_and_sell(ordered)
    return ordered


def build_portfolio(entries: Iterable[LedgerEntry]) -> PortfolioState:
    engine = _Engine()
    realized = [sale for entry in _ordered(entries) if (sale := engine.apply(entry)) is not None]
    return PortfolioState(positions=engine.positions, realized=tuple(realized))


def replay(entries: Iterable[LedgerEntry]) -> Iterator[ReplayStep]:
    """Reproduz o ledger na ordem de processamento, um passo por lançamento.

    Base das séries no tempo (aportes, valor aplicado). Valida day trade antes de
    começar, como `build_portfolio`.
    """
    engine = _Engine()
    for entry in _ordered(entries):
        yield ReplayStep(entry, engine.apply(entry))


def positions_at(
    entries: Iterable[LedgerEntry], dates: Sequence[date]
) -> list[dict[str, Position]]:
    """Posições abertas no fim de cada data (em ordem crescente), numa passada só.

    Base das séries de valor no tempo: cada foto é uma cópia, segura para guardar.
    """
    pictures: list[dict[str, Position]] = []
    engine = _Engine()
    pending = list(_ordered(entries))
    index = 0
    for day in sorted(dates):
        while index < len(pending) and _date_and_rank(pending[index])[0] <= day:
            engine.apply(pending[index])
            index += 1
        pictures.append(dict(engine.positions))
    return pictures


def apply_candidates(
    existing: Sequence[LedgerEntry], candidates: Sequence[LedgerEntry]
) -> CandidateOutcome:
    """Separa os lançamentos novos que cabem no ledger salvo dos que não cabem.

    Para extratos que começam no meio do histórico (venda sem a compra anterior,
    desdobro de ativo que veio de outra corretora): o que não fecha é recusado com o
    motivo, e o resto entra. Regras:
    - day trade entre candidatos, ou entre um candidato e um salvo: os candidatos
      daquele dia e ativo são recusados;
    - um candidato que não cabe (venda maior que a posição, evento sem posição) é
      recusado e o estado segue como se ele não existisse;
    - um candidato que faria um lançamento **salvo** deixar de caber também é recusado
      (o salvo nunca é descartado);
    - ledger salvo inconsistente levanta o erro, como `build_portfolio`.
    Ativos não interferem entre si, então cada um é verificado em separado.
    """
    _reject_same_day_buy_and_sell(existing)
    rejected = _day_trade_rejections(existing, candidates)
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
    if _run(saved + new, rejected, skip_failed_candidates=True) is None:
        return
    # Um lançamento salvo deixou de caber. Sem candidatos ele cabe? Se não, o ledger
    # salvo já estava inconsistente: erro, como em `build_portfolio`.
    base = _run(saved, {}, skip_failed_candidates=False)
    if base is not None:
        raise base[1]
    work = len(new) * (len(saved) + len(new))
    if work > budget.left:
        ticker = saved[0][0].ticker if saved else new[0][0].ticker
        raise UnsupportedOperationError(
            f"Lançamentos demais de {ticker} conflitam com os já salvos. Desfaça a "
            "importação anterior deste período e importe de novo.",
            ticker=ticker,
            trade_date=_date_and_rank(new[0][0])[0],
        )
    budget.left -= work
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


def _run(
    items: list[_Tagged], rejected: dict[int, str], *, skip_failed_candidates: bool
) -> tuple[int | None, DomainError] | None:
    """Aplica em ordem; devolve (índice ou None, erro) do primeiro que não coube.

    Com `skip_failed_candidates`, candidatos que não cabem vão para `rejected` e o
    processamento segue; só um salvo que não cabe interrompe.
    """
    engine = _Engine()
    for entry, index in sorted(items, key=_tagged_order):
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


def _day_trade_rejections(
    existing: Sequence[LedgerEntry], candidates: Sequence[LedgerEntry]
) -> dict[int, str]:
    sides: defaultdict[tuple[date, str], set[TradeSide]] = defaultdict(set)
    for entry in [*existing, *candidates]:
        if isinstance(entry, Trade):
            sides[(entry.trade_date, entry.ticker)].add(entry.side)
    return {
        index: DAY_TRADE_REASON
        for index, entry in enumerate(candidates)
        if isinstance(entry, Trade) and len(sides[(entry.trade_date, entry.ticker)]) > 1
    }


def _date_and_rank(entry: LedgerEntry) -> tuple[date, int]:
    if isinstance(entry, Split):
        return (entry.ex_date, _SPLIT_RANK)
    if isinstance(entry, CorporateEvent):
        return (entry.event_date, _EVENT_RANK[entry.kind])
    return (entry.trade_date, _TRADES_AFTER)


def _processing_order(item: tuple[int, LedgerEntry]) -> tuple[date, int, int]:
    index, entry = item
    day, rank = _date_and_rank(entry)
    return (day, rank, index)


def _reject_same_day_buy_and_sell(entries: Iterable[LedgerEntry]) -> None:
    sides: defaultdict[tuple[date, str], set[TradeSide]] = defaultdict(set)
    for entry in entries:
        if isinstance(entry, Trade):
            key = (entry.trade_date, entry.ticker)
            sides[key].add(entry.side)
            if len(sides[key]) > 1:
                raise UnsupportedOperationError(
                    f"Compra e venda de {entry.ticker} no mesmo dia (day trade) "
                    "ainda não são suportadas.",
                    ticker=entry.ticker,
                    trade_date=entry.trade_date,
                )


def _apply_buy(positions: dict[str, Position], trade: Trade) -> None:
    cost = trade.gross_value + trade.fees
    current = positions.get(trade.ticker)
    if current is None:
        positions[trade.ticker] = Position(trade.ticker, trade.quantity, cost)
        return
    positions[trade.ticker] = Position(
        trade.ticker,
        current.quantity + trade.quantity,
        current.total_cost + cost,
        current.cost_pending,
    )


def _apply_sell(positions: dict[str, Position], trade: Trade) -> SaleResult:
    current = positions.get(trade.ticker)
    if current is None or trade.quantity > current.quantity:
        held = current.quantity if current is not None else Decimal(0)
        raise InsufficientPositionError(trade.ticker, requested=trade.quantity, held=held)
    if trade.unit_price.currency != current.total_cost.currency:
        raise CurrencyMismatchError(
            f"Venda de {trade.ticker} em moeda diferente da posição em carteira."
        )
    if trade.quantity == current.quantity:
        cost_basis = current.total_cost
        del positions[trade.ticker]
    else:
        cost_basis = Money(
            current.total_cost.amount * trade.quantity / current.quantity,
            current.total_cost.currency,
        )
        positions[trade.ticker] = Position(
            trade.ticker,
            current.quantity - trade.quantity,
            current.total_cost - cost_basis,
            current.cost_pending,
        )
    return SaleResult(
        trade_date=trade.trade_date,
        ticker=trade.ticker,
        quantity=trade.quantity,
        proceeds=trade.gross_value - trade.fees,
        cost_basis=cost_basis,
        cost_pending=current.cost_pending,
    )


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
        case _:  # pragma: no cover - checagem de exaustividade (mypy)
            assert_never(event.kind)
