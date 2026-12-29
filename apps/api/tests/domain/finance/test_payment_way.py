import pytest

from carteira.domain.finance.payment_way import payment_way


@pytest.mark.parametrize(
    ("text", "way"),
    [
        ("Transferência enviada pelo Pix - FULANO", "pix"),
        ("PIX ENVIADO MERCADO", "pix"),
        ("Transferência enviada|FULANO", "transfer"),
        ("TED 341 FULANO", "transfer"),
        ("Pagamento de boleto efetuado - ESCOLA", "boleto"),
        ("Compra no débito - PADARIA", "debit"),
        ("SAQUE 24H", "cash"),
        ("Pagamento efetuado|LOJA", "other"),
        ("PIXEL STUDIO", "other"),
        ("IOF sobre operacao", "fee"),
        ("Debito IRRF sobre rendimento", "fee"),
    ],
)
def test_only_what_the_bank_says(text: str, way: str) -> None:
    assert payment_way(text).value == way
