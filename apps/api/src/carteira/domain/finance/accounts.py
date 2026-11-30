"""Contas de Finanças: tipo e instituição (lista fixa das citadas pelo dono + "outra")."""

from enum import StrEnum


class AccountKind(StrEnum):
    CHECKING = "checking"  # conta corrente ou de pagamento
    SAVINGS = "savings"  # poupança
    CASH = "cash"  # dinheiro vivo
    CREDIT_CARD = "credit_card"  # cartão de crédito (F2): fatura por fechamento


class Institution(StrEnum):
    INTER = "inter"
    NUBANK = "nubank"
    BRADESCO = "bradesco"
    ITAU = "itau"
    MERCADO_PAGO = "mercado_pago"
    RICO = "rico"
    XP = "xp"
    AMEX = "amex"
    PORTO_SEGURO = "porto_seguro"
    CAIXA = "caixa"
    OTHER = "outra"
