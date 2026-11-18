"""Erros de regra de negócio.

Mensagens em pt-BR e genéricas: a camada HTTP as devolve ao usuário (4xx) e elas
podem acabar em log. Nunca colocar PII nem valores/quantidades na mensagem; dados
de diagnóstico vão em atributos da exceção.
"""

from datetime import date
from decimal import Decimal


class DomainError(Exception):
    """Base de todos os erros de domínio."""


class InvalidAmountError(DomainError):
    """Valor monetário inválido (não-Decimal, infinito, NaN ou moeda desconhecida)."""


class CurrencyMismatchError(DomainError):
    """Operação entre valores de moedas diferentes."""


class InvalidTransactionError(DomainError):
    """Lançamento com dados inconsistentes."""


class InsufficientPositionError(DomainError):
    """Venda maior que a quantidade em carteira (venda a descoberto não é suportada)."""

    def __init__(self, ticker: str, requested: Decimal, held: Decimal) -> None:
        super().__init__(f"Venda de {ticker} maior que a posição em carteira.")
        self.ticker = ticker
        self.requested = requested
        self.held = held


class UnsupportedOperationError(DomainError):
    """Operação válida no mundo real que o domínio ainda não sabe calcular."""

    def __init__(self, message: str, *, ticker: str, trade_date: date) -> None:
        super().__init__(message)
        self.ticker = ticker
        self.trade_date = trade_date


class NoPositionError(DomainError):
    """Evento que muda a quantidade de um ativo que não está em carteira."""

    def __init__(self, ticker: str, event_date: date) -> None:
        super().__init__(f"Desdobro ou grupamento de {ticker} sem posição em carteira.")
        self.ticker = ticker
        self.event_date = event_date
