from carteira.core.plural import count, pick


def test_one_is_singular_and_everything_else_is_plural() -> None:
    assert pick(1, "novo", "novos") == "novo"
    assert pick(0, "novo", "novos") == "novos"
    assert pick(2, "novo", "novos") == "novos"


def test_count_writes_the_number_and_the_word() -> None:
    assert count(1, "lançamento") == "1 lançamento"
    assert count(0, "lançamento") == "0 lançamentos"
    assert count(3, "lançamento") == "3 lançamentos"


def test_count_takes_an_irregular_plural() -> None:
    assert count(1, "sessão", "sessões") == "1 sessão"
    assert count(2, "sessão", "sessões") == "2 sessões"
    assert count(2, "item", "itens") == "2 itens"
