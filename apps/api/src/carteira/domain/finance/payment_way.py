"""A forma de pagamento que o texto do banco conta: Pix, boleto, débito ou saque.

O extrato não traz esse dado à parte. Quando o texto não diz ("Pagamento efetuado"), a resposta
é `OTHER`: o app não adivinha.
"""

import re
from enum import StrEnum

from carteira.domain.finance.text import normalize


class PaymentWay(StrEnum):
    CARD = "card"  # cartão de crédito: vem da conta, não do texto
    PIX = "pix"
    TRANSFER = "transfer"  # o banco diz só "transferência": pode ter sido Pix
    BOLETO = "boleto"
    DEBIT = "debit"
    CASH = "cash"
    OTHER = "other"


_WORDS = (
    (PaymentWay.PIX, re.compile(r"\bpix\b")),
    (PaymentWay.BOLETO, re.compile(r"\b(boletos?|pagamento de titulo|cod(igo)? de barras)\b")),
    (PaymentWay.CASH, re.compile(r"\bsaques?\b")),
    (PaymentWay.DEBIT, re.compile(r"\b(debito|compra (no )?cartao|cartao de debito)\b")),
    (PaymentWay.TRANSFER, re.compile(r"\b(transferencia|transf|ted|doc)\b")),
)


def payment_way(description: str) -> PaymentWay:
    text = normalize(description).lower()
    return next((way for way, words in _WORDS if words.search(text)), PaymentWay.OTHER)
