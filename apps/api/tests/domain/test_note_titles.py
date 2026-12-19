"""Código do ativo pelo nome que a nota de corretagem traz ("TAURUS ARMAS PN N2")."""

from carteira.domain.note_titles import suggest_ticker, title_key


def test_the_title_key_ignores_spacing_case_and_accents() -> None:
    assert title_key("  Itaúsa   pn  N1 ") == "ITAUSA PN N1"


def test_the_class_picks_the_code_of_a_known_company() -> None:
    names = {"TASA3": "TAURUS ARMAS S.A."}

    assert suggest_ticker("TAURUS ARMAS PN N2", names) == "TASA4"
    assert suggest_ticker("TAURUS ARMAS ON N2", names) == "TASA3"


def test_units_and_preferred_classes_get_their_digits() -> None:
    names = {"SANB11": "BANCO SANTANDER (BRASIL) S.A.", "USIM5": "USINAS SID DE MINAS GERAIS"}

    assert suggest_ticker("SANTANDER BR UNT", names) == "SANB11"
    assert suggest_ticker("USIMINAS PNA N1", names) is None  # abreviado diferente
    assert suggest_ticker("USINAS SID PNA N1", names) == "USIM5"


def test_two_companies_with_the_name_give_no_suggestion() -> None:
    names = {"BBAS3": "BANCO DO BRASIL S.A.", "BRSR6": "BANCO DO ESTADO DO RIO GRANDE DO SUL"}

    assert suggest_ticker("BANCO ON", names) is None


def test_without_a_class_only_a_single_known_code_is_suggested() -> None:
    assert suggest_ticker("ITAUSA", {"ITSA4": "ITAUSA S.A."}) == "ITSA4"
    assert suggest_ticker("ITAUSA", {"ITSA4": "ITAUSA S.A.", "ITSA3": "ITAUSA S.A."}) is None


def test_a_title_with_only_listing_words_gives_no_suggestion() -> None:
    assert suggest_ticker("ON NM", {"VALE3": "VALE S.A."}) is None
