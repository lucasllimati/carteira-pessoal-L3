"""Em que corretoras cada ativo está, pelas negociações que dizem a corretora.

- Conta compras menos vendas de cada corretora: entra na lista quem ainda tem saldo. Se
  nenhuma tem (a venda foi por outra corretora, depois de uma transferência de custódia que o
  app não conhece), valem todas as das compras: é onde a pessoa deve procurar.
- Desdobramentos e bonificações não mudam a lista: só o sinal do saldo interessa.
- Negociação sem corretora informada fica fora; ativo só com elas não aparece.
- `broker_split`: quanto de cada ativo está em cada corretora, em %, para o gráfico. Aqui os
  eventos contam (a compra de antes do desdobramento vale pela quantidade de hoje) e a parte
  sem corretora informada aparece como `None`. Saldo negativo (vendeu por onde não comprou)
  sai da conta e o resto é dividido na mesma proporção. A ordem no mesmo dia e a venda maior
  que o saldo seguem a posição (`position.py`): zerou o ativo, a divisão recomeça.
- Só para a pessoa se achar: não entra em posição, preço médio nem imposto.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal, localcontext

from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Split,
    Trade,
    TradeSide,
)
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.portfolio.position import _date_and_rank


def brokers_by_ticker(entries: Iterable[LedgerEntry]) -> dict[str, tuple[str, ...]]:
    """Código → corretoras em ordem alfabética."""
    held: dict[str, dict[str, Decimal]] = {}
    bought: dict[str, set[str]] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for entry in entries:
            if not isinstance(entry, Trade) or not entry.institution:
                continue
            balances = held.setdefault(entry.ticker, {})
            balance = balances.get(entry.institution, Decimal(0))
            if entry.side is TradeSide.BUY:
                bought.setdefault(entry.ticker, set()).add(entry.institution)
                balances[entry.institution] = balance + entry.quantity
            else:
                balances[entry.institution] = balance - entry.quantity
    return {
        ticker: tuple(sorted({n for n, left in held[ticker].items() if left > 0} or names))
        for ticker, names in bought.items()
    }


_PCT = Decimal("0.0001")
_ZERO = Decimal(0)


@dataclass(slots=True)
class _Held:
    """Saldo de um ativo por corretora.

    Cada saldo fica guardado sem os eventos (`units`) e `scale` diz por quanto multiplicar:
    assim um evento custa o mesmo com uma corretora ou com milhares.
    """

    units: dict[str | None, Decimal] = field(default_factory=dict)
    scale: Decimal = Decimal(1)
    total: Decimal = _ZERO

    def add(self, broker: str | None, quantity: Decimal) -> None:
        self.units[broker] = self.units.get(broker, _ZERO) + quantity / self.scale
        self.total += quantity

    def trade(self, trade: Trade) -> None:
        broker = trade.institution or None
        if trade.side is TradeSide.BUY:
            self.add(broker, trade.quantity)
            return
        oversold = trade.accepts_shortfall and trade.quantity > self.total
        if oversold or trade.quantity == self.total:  # zerou, como na posição
            self.units, self.scale, self.total = {}, Decimal(1), _ZERO
            return
        self.add(broker, -trade.quantity)

    def event(self, event: Split | CorporateEvent) -> None:
        if isinstance(event, CorporateEvent) and event.kind is CorporateEventKind.AMORTIZATION:
            return  # só o custo muda
        if isinstance(event, Split):
            self._rescale(self.total * event.to_quantity / event.from_quantity)
        elif event.kind is CorporateEventKind.REVERSE_SPLIT:
            self._rescale(event.quantity)
        elif self.total > 0:
            self._rescale(self.total + event.quantity)
        elif event.kind is not CorporateEventKind.SPLIT:
            self.add(None, event.quantity)  # bonificação ou subscrição que abre a posição

    def _rescale(self, total: Decimal) -> None:
        if self.total > 0:
            self.scale *= total / self.total
            self.total = total

    def parts(self) -> tuple[tuple[str | None, Decimal], ...]:
        kept = {broker: units for broker, units in self.units.items() if units > 0}
        total = sum(kept.values(), _ZERO)
        parts = [(b, (units / total * 100).quantize(_PCT)) for b, units in kept.items()]
        # Fator que é dízima deixa um resto ínfimo em quem já vendeu tudo.
        return tuple(sorted((p for p in parts if p[1] > 0), key=lambda p: (-p[1], p[0] or "")))


def broker_split(
    entries: Iterable[LedgerEntry],
) -> dict[str, tuple[tuple[str | None, Decimal], ...]]:
    """Código → (corretora, %) da maior parte para a menor; `None` = sem corretora."""
    held: dict[str, _Held] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for entry in sorted(entries, key=_date_and_rank):
            balance = held.setdefault(entry.ticker, _Held())
            if isinstance(entry, Trade):
                balance.trade(entry)
            else:
                balance.event(entry)
        split = {ticker: balance.parts() for ticker, balance in held.items()}
    return {ticker: parts for ticker, parts in split.items() if parts}
