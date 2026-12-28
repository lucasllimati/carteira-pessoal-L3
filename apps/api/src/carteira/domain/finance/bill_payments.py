"""Pagamento de fatura lançado como gasto: as compras do cartão já contaram, então o pagamento
contaria de novo. Reconhece pelo texto do extrato ou pelo nome da categoria escolhida."""

import re

# Textos já normalizados (`text.normalize`): maiúsculos e sem acento.
_TEXT = re.compile(
    r"\b(PAG|PAGTO|PGTO|PAGAMENTO|DEB|DEBITO)\b.*\b(FATURA|CARTAO)\b"
    r"|\bFATURA\b.*\bCARTAO\b|\bCARTAO (DE )?CREDITO\b"
)
_CATEGORY = re.compile(r"\bCART(AO|OES) (DE )?CREDITO\b|\bFATURAS?\b")
# "Compra no cartão de débito" fala de cartão e não é fatura.
_PURCHASE = re.compile(r"\bCOMPRAS?\b|\bCARTAO (DE )?DEBITO\b")


def looks_like_bill_payment(text: str, category: str = "") -> bool:
    if _PURCHASE.search(text):
        return False
    return _TEXT.search(text) is not None or _CATEGORY.search(category) is not None
