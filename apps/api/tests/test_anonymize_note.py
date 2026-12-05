"""`scripts/anonymize_note.py`: nada que identifique a pessoa sobra no texto (dados
sintéticos)."""

import importlib.util
import random
import re
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "anonymize_note.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("anonymize_note", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


NOTE = """NOTA DE CORRETAGEM      Data pregão 03/02/2026
Cliente 1234567 FULANA BELTRANA DE TAL     CPF 123.456.789-09
Rua das Acácias, 77 - Bairro Inventado     fulana.tal@exemplo.com
1-BOVESPA C VISTA ITSA4 PN        100      10,00     1.000,00 D
F U L A N A"""


def scrubbed() -> str:
    rng = random.Random(7)  # noqa: S311 - semente fixa no teste
    return str(load().anonymize(NOTE, rng))


def test_names_address_email_and_tickers_become_x() -> None:
    result = scrubbed().upper()

    for secret in ("FULANA", "BELTRANA", "ACÁCIAS", "INVENTADO", "EXEMPLO", "ITSA", "F U L"):
        assert secret not in result


def test_no_number_survives_and_the_date_is_fixed() -> None:
    result = scrubbed()

    for secret in ("1234567", "123.456.789-09", "1.000,00", "10,00", "03/02/2026"):
        assert secret not in result
    assert "15/01/2030" in result


def test_the_layout_and_the_note_labels_stay() -> None:
    result = scrubbed()

    assert result.startswith("NOTA DE CORRETAGEM      Data pregão 15/01/2030")
    assert "BOVESPA C VISTA XXXX" in result
    assert [len(line) for line in result.splitlines()] == [len(line) for line in NOTE.splitlines()]
    assert re.search(r"CPF \d{3}\.\d{3}\.\d{3}-\d{2}", result)


class LockedError(Exception):
    pass


def test_a_locked_file_asks_for_the_password_and_remembers_it() -> None:
    module = load()
    asked: list[str] = []

    def read(_: Path, password: str) -> str:
        if password != "certa":
            raise LockedError
        return "texto"

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return "certa"

    known: list[str] = []
    for number in (1, 2):
        text = module.unlock(Path("a.pdf"), number, known, ask=ask, read=read, locked=is_locked)
        assert text == "texto"

    assert len(asked) == 1


@pytest.mark.parametrize(("typed", "attempts"), [("", 1), ("errada", 3)])
def test_giving_up_on_a_password_skips_the_file(typed: str, attempts: int) -> None:
    asked: list[str] = []

    def read(_: Path, __: str) -> str:
        raise LockedError

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return typed

    assert load().unlock(Path("a.pdf"), 1, [], ask=ask, read=read, locked=is_locked) is None
    assert len(asked) == attempts


def is_locked(error: Exception) -> bool:
    return isinstance(error, LockedError)


def test_fee_labels_and_exact_abbreviations_stay() -> None:
    text = "Total CBLC  Taxa A.N.A.  I.R.R.F. s/ operações  Taxa Operacional  Taxa de Transf. Ana"

    result = str(load().anonymize(text, random.Random(7)))  # noqa: S311 - semente fixa no teste

    assert result == text[:-3] + "XXX"  # "Ana" solto é nome: não passa


def test_lending_note_labels_stay_and_names_do_not() -> None:
    text = (
        "Número da Nota   Lado: Doador   Abertura: Carência: Qtd. Original:\n"
        "Renovação Automática?: Sim   Antecipação: Não   Saldo Atual:   X (I.R.R.F): I.R.R.F:\n"
        "Modalidade: Neutro   Beltrana Fulano"
    )

    result = str(load().anonymize(text, random.Random(7)))  # noqa: S311 - semente fixa no teste

    assert result == text.removesuffix("Beltrana Fulano") + "XXXXXXXX XXXXXX"
