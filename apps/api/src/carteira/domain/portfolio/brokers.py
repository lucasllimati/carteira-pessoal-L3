"""Em que corretoras cada ativo está, pelas negociações que dizem a corretora.

- Conta compras menos vendas de cada corretora: entra na lista quem ainda tem saldo. Se
  nenhuma tem (a venda foi por outra corretora, depois de uma transferência de custódia que o
  app não conhece), valem todas as das compras: é onde a pessoa deve procurar.
- Desdobramentos e bonificações não mudam a lista: só o sinal do saldo interessa.
- Negociação sem corretora informada fica fora; ativo só com elas não aparece.
- Só para a pessoa se achar: não entra em conta nenhuma.
"""

from collections.abc import Iterable
from decimal import Decimal, localcontext

from carteira.domain.ledger import LedgerEntry, Trade, TradeSide
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT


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
