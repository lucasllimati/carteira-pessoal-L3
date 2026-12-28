"""Que texto ou categoria é de pagamento de fatura. Textos sintéticos."""

import pytest

from carteira.domain.finance.bill_payments import looks_like_bill_payment


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("PAGAMENTO DE FATURA", ""),
        ("PAGTO FATURA CARTAO", ""),
        ("DEBITO AUTOMATICO FATURA CARTAO", ""),
        ("PAGAMENTO CARTAO DE CREDITO", "MORADIA"),
        ("TRANSFERENCIA ENVIADA BANCO QUALQUER", "CARTAO DE CREDITO"),
        ("PIX ENVIADO BANCO QUALQUER", "FATURA"),
    ],
)
def test_a_bill_payment_is_known_by_text_or_category(text: str, category: str) -> None:
    assert looks_like_bill_payment(text, category)


@pytest.mark.parametrize(
    "text",
    [
        "COMPRA NO CARTAO DE DEBITO",
        "COMPRA CARTAO DE CREDITO LOJA",
        "PAGAMENTO DE ALUGUEL",
        "CINEMA",
    ],
)
def test_a_purchase_is_not_a_bill_payment(text: str) -> None:
    assert not looks_like_bill_payment(text)
