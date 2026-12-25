"""Lançamentos canônicos do ledger: a fonte da verdade da carteira.

Posições, preço médio, proventos e IR são sempre derivados destes lançamentos.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Currency, Money


class TradeSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


# Código de negociação: 1 a 12 caracteres ASCII (letras, números, ponto ou hífen). Barra
# espaço no meio, caracteres invisíveis ou de largura total, que criariam ativos
# "fantasma" parecidos com o real na tela.
_TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")
# Datas de negócio plausíveis: barra "0026-10-15" (ano digitado com 2 dígitos) e 9999.
MIN_BUSINESS_DATE = date(1970, 1, 1)
MAX_BUSINESS_DATE = date(2100, 12, 31)


def normalize_ticker(raw: str) -> str:
    ticker = raw.strip().upper()
    if not ticker:
        raise InvalidTransactionError("Ticker não pode ser vazio.")
    if not _TICKER.fullmatch(ticker):
        raise InvalidTransactionError(
            "Código do ativo inválido (use letras, números, ponto ou hífen, até 12)."
        )
    return ticker


def require_business_date(value: object, field: str) -> None:
    # datetime é subclasse de date; aceitar misturaria instantes com datas de negócio.
    if isinstance(value, datetime) or not isinstance(value, date):
        raise InvalidTransactionError(f"{field} deve ser uma data, sem horário.")
    if not MIN_BUSINESS_DATE <= value <= MAX_BUSINESS_DATE:
        raise InvalidTransactionError(f"{field} fora do intervalo aceito (1970 a 2100).")


def _require_positive_decimal(value: object, field: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise InvalidTransactionError(f"{field} deve ser um Decimal positivo.")


def _require_positive_int(value: object, field: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise InvalidTransactionError(f"{field} deve ser um inteiro positivo.")


@dataclass(frozen=True, slots=True)
class Trade:
    """Compra ou venda executada (B3, nota de corretagem, template)."""

    trade_date: date
    ticker: str
    side: TradeSide
    quantity: Decimal
    unit_price: Money
    fees: Money
    # Corretora ou banco em que foi feita: só para a pessoa se achar, não entra em conta
    # nenhuma nem identifica o negócio (fora da comparação).
    institution: str | None = field(default=None, compare=False)
    # Venda lançada mesmo maior que a posição, para corrigir depois: o que falta fica sem
    # custo e a central avisa (`SaleResult.shortfall`).
    accepts_shortfall: bool = field(default=False, compare=False)

    def __post_init__(self) -> None:
        require_business_date(self.trade_date, "Data da negociação")
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        try:
            # Valores vindos de banco/JSON chegam como str; normaliza para o enum.
            object.__setattr__(self, "side", TradeSide(self.side))
        except ValueError:
            raise InvalidTransactionError("Tipo de negociação desconhecido.") from None
        _require_positive_decimal(self.quantity, "Quantidade")
        if self.unit_price.amount < 0:
            raise InvalidTransactionError("Preço unitário não pode ser negativo.")
        if self.fees.amount < 0:
            raise InvalidTransactionError("Custos da operação não podem ser negativos.")
        if self.fees.currency != self.unit_price.currency:
            raise InvalidTransactionError("Custos devem estar na mesma moeda do preço.")

    @property
    def gross_value(self) -> Money:
        """Preço unitário x quantidade, sem custos."""
        return self.unit_price * self.quantity


@dataclass(frozen=True, slots=True)
class Split:
    """Desdobramento ou grupamento, com efeito na data-ex.

    Guardado como proporção inteira para ser exato: cada `from_quantity` ações viram
    `to_quantity`. Desdobramento 1:2 → (1, 2); grupamento 3:1 → (3, 1).
    """

    ex_date: date
    ticker: str
    from_quantity: int
    to_quantity: int

    def __post_init__(self) -> None:
        require_business_date(self.ex_date, "Data-ex")
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        _require_positive_int(self.from_quantity, "Quantidade de origem")
        _require_positive_int(self.to_quantity, "Quantidade de destino")
        if self.from_quantity == self.to_quantity:
            raise InvalidTransactionError("Desdobramento/grupamento com proporção 1:1.")


class CorporateEventKind(StrEnum):
    SPLIT = "split"  # desdobro
    REVERSE_SPLIT = "reverse_split"  # grupamento
    BONUS = "bonus"  # bonificação em ativos
    SUBSCRIPTION = "subscription"  # subscrição convertida em ações ou cotas
    AMORTIZATION = "amortization"  # fundo devolve parte do capital; a quantidade não muda


# Eventos em que a pessoa paga (ou a companhia atribui) um custo pelas ações novas.
COST_BEARING_EVENTS = frozenset({CorporateEventKind.BONUS, CorporateEventKind.SUBSCRIPTION})


@dataclass(frozen=True, slots=True)
class CorporateEvent:
    """Evento que muda a quantidade ou o custo (extrato da B3 ou lançado à mão).

    A quantidade segue o que a B3 mostra no extrato:
    - desdobro: ações recebidas; o custo total não muda;
    - grupamento: a nova quantidade total; o custo total não muda;
    - bonificação e subscrição: ações recebidas, ao custo unitário informado. Na
      bonificação é o valor capitalizado que a companhia atribui a cada ação (Lei
      9.249/1995, art. 10, § 1º); na subscrição, o preço pago;
    - amortização: as cotas que a pessoa tinha no fim da data com e, em `unit_cost`, só a
      parte que o comunicado do fundo chama de devolução de capital. Ela sai do custo; o
      resto do pagamento é provento. Só em reais. Nenhuma norma traz a conta para FII, então
      o valor vem sempre da pessoa (dúvida 35, caso fii-003).

    Sem `unit_cost`, o custo fica **pendente**: as ações entram com custo zero e a
    posição fica marcada até a pessoa informar o valor (o extrato não o traz).
    """

    event_date: date
    ticker: str
    kind: CorporateEventKind
    quantity: Decimal
    currency: Currency
    unit_cost: Money | None = None

    def __post_init__(self) -> None:
        require_business_date(self.event_date, "Data do evento")
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        try:
            object.__setattr__(self, "kind", CorporateEventKind(self.kind))
            object.__setattr__(self, "currency", Currency(self.currency))
        except ValueError:
            raise InvalidTransactionError("Tipo de evento ou moeda desconhecido.") from None
        _require_positive_decimal(self.quantity, "Quantidade")
        if self.kind is CorporateEventKind.AMORTIZATION:
            if self.unit_cost is None or self.unit_cost.amount <= 0:
                raise InvalidTransactionError("Informe a devolução de capital por cota.")
            if self.currency is not Currency.BRL:
                raise InvalidTransactionError("Amortização só vale para fundos em reais.")
        if self.unit_cost is None:
            return
        if self.kind not in COST_BEARING_EVENTS | {CorporateEventKind.AMORTIZATION}:
            raise InvalidTransactionError("Só bonificação e subscrição têm custo por ação.")
        if self.unit_cost.amount < 0:
            raise InvalidTransactionError("Custo por ação não pode ser negativo.")
        if self.unit_cost.currency != self.currency:
            raise InvalidTransactionError("Custo deve estar na moeda do ativo.")

    @property
    def cost_pending(self) -> bool:
        return self.kind in COST_BEARING_EVENTS and self.unit_cost is None

    @property
    def added_cost(self) -> Money:
        """Custo que o evento soma à posição (zero no desdobro, grupamento e pendente;
        negativo na amortização, que devolve capital)."""
        if self.unit_cost is None:
            return Money.zero(self.currency)
        total = self.unit_cost * self.quantity
        if self.kind is CorporateEventKind.AMORTIZATION:
            return Money.zero(self.currency) - total
        return total


type LedgerEntry = Trade | Split | CorporateEvent
