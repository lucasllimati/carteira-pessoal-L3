"""O lançamento escrito numa frase: valor, data, parcelas e forma."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.finance.payment_way import PaymentWay
from carteira.domain.finance.phrase import read_phrase

TODAY = date(2026, 12, 29)  # terça-feira


@pytest.mark.parametrize(
    ("text", "name", "amount"),
    [
        ("mercado 120", "Mercado", "120"),
        ("gastei 50 no mercado", "Mercado", "50"),
        ("Padaria do bairro R$ 12,50", "Padaria do bairro", "12.50"),
        ("aluguel 1.500,00", "Aluguel", "1500.00"),
        ("aluguel 1.500", "Aluguel", "1500"),
        ("posto 24 horas 80", "Posto 24 horas", "80"),
        ("farmácia 24 horas 35 reais", "Farmácia 24 horas", "35"),
        ("2 pizzas 89,90", "2 pizzas", "89.90"),
        ("89,90 2 pizzas", "2 pizzas", "89.90"),
        ("notebook 3 mil", "Notebook", "3000"),
        ("99app 23.40", "99app", "23.40"),
        ("mercado", "Mercado", None),
        ("mercado 0", "Mercado", None),
        ("120", "", "120"),
    ],
)
def test_name_and_amount(text: str, name: str, amount: str | None) -> None:
    found = read_phrase(text, TODAY)
    assert (found.name, found.amount) == (name, None if amount is None else Decimal(amount))
    assert (found.incoming, found.day, found.installments) == (False, TODAY, None)


@pytest.mark.parametrize(
    ("said", "day"),
    [
        ("hoje", TODAY),
        ("ontem", date(2026, 12, 28)),
        ("anteontem", date(2026, 12, 27)),
        ("dia 5", date(2026, 12, 5)),
        ("dia 30", date(2026, 11, 30)),  # o deste mês ainda não chegou
        ("dia 31", date(2026, 10, 31)),  # novembro não tem
        ("05/12", date(2026, 12, 5)),
        ("30/12", date(2025, 12, 30)),
        ("em 30/12/2026", date(2026, 12, 30)),
        ("1/2/26", date(2026, 2, 1)),
        ("29/02", date(2024, 2, 29)),
        ("na sexta", date(2026, 12, 25)),
        ("na terça", TODAY),
        ("quarta-feira", date(2026, 12, 23)),
        ("no sábado passado", date(2026, 12, 26)),
    ],
)
def test_the_day(said: str, day: date) -> None:
    for text in (f"mercado 40 {said}", f"mercado {said} 40"):
        found = read_phrase(text, TODAY)
        assert (found.name, found.amount, found.day) == ("Mercado", Decimal(40), day)


def test_a_day_that_does_not_exist_stays_in_the_name() -> None:
    assert read_phrase("mercado 31/02 40,00", TODAY).day == TODAY
    assert read_phrase("segunda via do RG 40", TODAY).name == "Segunda via do RG"


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("tênis 300 em 3x", "300"),
        ("tênis em 3 vezes 300", "300"),
        ("tênis 3x de 100", "300"),
        ("tênis 3x de 100 no cartão", "300"),
    ],
)
def test_installments_give_the_total(text: str, amount: str) -> None:
    found = read_phrase(text, TODAY)
    assert (found.name, found.amount, found.installments) == ("Tênis", Decimal(amount), 3)
    assert found.card


@pytest.mark.parametrize(
    ("said", "way"),
    [
        ("no pix", PaymentWay.PIX),
        ("boleto", PaymentWay.BOLETO),
        ("no débito", PaymentWay.DEBIT),
        ("no cartão de débito", PaymentWay.DEBIT),
        ("por transferência", PaymentWay.TRANSFER),
        ("em dinheiro", PaymentWay.CASH),
    ],
)
def test_the_way(said: str, way: PaymentWay) -> None:
    found = read_phrase(f"escola 500 {said}", TODAY)
    assert (found.name, found.way, found.card) == ("Escola", way, False)


def test_money_that_came_in_and_the_card() -> None:
    found = read_phrase("recebi 2.000,00 de salário", TODAY)
    assert (found.name, found.amount, found.incoming) == ("Salário", Decimal(2000), True)
    assert read_phrase("livro 30 no crédito", TODAY).card
