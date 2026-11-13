"""Erros de regra de negócio.

Mensagens em pt-BR: a camada HTTP as devolve ao usuário (4xx). Nunca incluir PII.
"""


class DomainError(Exception):
    """Base de todos os erros de domínio."""


class InvalidAmountError(DomainError):
    """Valor monetário inválido (não-Decimal, infinito ou NaN)."""


class CurrencyMismatchError(DomainError):
    """Operação entre valores de moedas diferentes."""


class InvalidTransactionError(DomainError):
    """Lançamento com dados inconsistentes."""


class InsufficientPositionError(DomainError):
    """Venda maior que a quantidade em carteira."""
