"""A categoria que um lançamento parece ter."""

from decimal import Decimal

import pytest

from carteira.domain.finance.categories import DEFAULT_CATEGORIES
from carteira.domain.finance.guess import KNOWN_NAMES, History, by_word, payee
from carteira.domain.finance.text import normalize

OUT, IN = Decimal(-10), Decimal(10)


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("SUPERMERCADO EXEMPLO", "Mercado"),
        ("Mercado Livre", "Compras"),
        ("Transferência enviada pelo Pix - JOSE BARBEIRO - •••.111.222-•• - BANCO X", None),
        ("Pagamento de boleto efetuado - TELECOM EXEMPLO LTDA", "Contas da casa"),
        ("Compra no débito - Drogaria Exemplo", "Saúde"),
        ("UBER *TRIP", "Transporte"),
        # O banco não é a loja, e um pedaço de palavra não vale.
        ("Transferência enviada pelo Pix - FULANA DE TAL - 111 - MERCADO PAGO", None),
        ("Compra no débito - EXTRATERRESTRE BAZAR", None),
    ],
)
def test_the_word_in_the_name(text: str, name: str | None) -> None:
    expected = "Cuidados pessoais" if "BARBEIRO" in text else name
    assert by_word(normalize(text), OUT) == expected


def test_each_side_has_its_own_words() -> None:
    assert by_word("SALARIO EMPRESA EXEMPLO", IN) == "Salário"
    assert by_word("SALARIO EMPRESA EXEMPLO", OUT) is None
    assert by_word("SUPERMERCADO EXEMPLO", IN) is None


def test_the_payee_is_only_the_name() -> None:
    text = "TRANSFERENCIA RECEBIDA PELO PIX - ANA - 111 - BANCO X"
    assert payee(text) == "ANA"
    assert payee("RESGATE RDB") == "RESGATE RDB"


def test_what_the_person_usually_chose_wins_by_count_then_by_the_last() -> None:
    history = History([("FEIRA", OUT, "a"), ("FEIRA", OUT, "b"), ("PADARIA", OUT, "a")])
    assert history.pick("FEIRA", OUT) == "b"
    assert history.pick("FEIRA", IN) is None
    assert history.pick("", OUT) is None


def test_every_known_name_is_a_default_category() -> None:
    assert {(c.kind, c.name) for c in DEFAULT_CATEGORIES} >= KNOWN_NAMES
