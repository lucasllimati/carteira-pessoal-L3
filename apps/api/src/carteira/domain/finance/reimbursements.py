"""Reembolso: a parte de um gasto que outra pessoa devolveu.

Paguei 1.500 no mercado e recebi 1.000 de volta: o gasto é 500 e a entrada não é renda.
"""

from decimal import Decimal


class InvalidReimbursementError(ValueError):
    """Mensagem em português, pronta para a tela."""


def check_share(paid: Decimal, own_share: Decimal) -> None:
    """A parte da pessoa num gasto dividido: de zero (tudo dos outros) a menos que o total."""
    if own_share < 0 or own_share != round(own_share, 2):
        raise InvalidReimbursementError("Sua parte: zero ou mais, até 2 casas.")
    if own_share >= paid:
        raise InvalidReimbursementError("Sua parte precisa ser menor que o valor do gasto.")


def reimbursed_amount(
    expense_left: Decimal, income_left: Decimal, wanted: Decimal | None
) -> Decimal:
    """Quanto ligar. `expense_left` e `income_left` são positivos: o que sobra de cada lado
    depois dos reembolsos já ligados. Sem valor pedido, o maior possível."""
    most = min(expense_left, income_left)
    if most <= 0:
        raise InvalidReimbursementError("Um dos dois lançamentos já foi todo conciliado.")
    if wanted is None:
        return most
    if wanted <= 0 or wanted != round(wanted, 2):
        raise InvalidReimbursementError("Valor do reembolso: positivo, até 2 casas.")
    if wanted > most:
        raise InvalidReimbursementError(
            "O reembolso não passa do que sobra do gasto nem do que sobra da entrada."
        )
    return wanted
