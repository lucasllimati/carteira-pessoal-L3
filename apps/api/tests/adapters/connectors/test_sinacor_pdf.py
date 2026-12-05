"""Abrir a nota em PDF: processo separado, senha, limites (PDFs inventados nos testes)."""

import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from carteira.adapters.connectors.sinacor.parser import parse_notes
from carteira.adapters.connectors.sinacor.pdf import (
    NotAPdfError,
    PdfPasswordError,
    PdfRefusedError,
    extract_text,
)
from carteira.adapters.connectors.sinacor.pdf_worker import MAX_PAGES

FIXTURES = Path(__file__).parents[2] / "fixtures" / "sinacor"
BUY = (FIXTURES / "nota-compra.txt").read_text(encoding="utf-8")
SELL = (FIXTURES / "nota-venda.txt").read_text(encoding="utf-8")
# Gerado de `nota-compra.txt` com a senha "123" (AES-128); ver o README dos testes.
LOCKED = (FIXTURES / "nota-com-senha.pdf").read_bytes()

MakePdf = Callable[..., bytes]


def test_the_extracted_text_reads_as_the_same_notes(note_pdf: MakePdf) -> None:
    text = extract_text(note_pdf([BUY, SELL]), "")

    assert parse_notes(text) == parse_notes(BUY + "\f\n" + SELL)


def test_a_file_that_is_not_a_pdf_is_refused_before_any_reading() -> None:
    with pytest.raises(NotAPdfError):
        extract_text(b"Data;Ticker\n", "")


@pytest.mark.parametrize(
    ("password", "code"), [("", "password_required"), ("999", "wrong_password")]
)
def test_a_locked_pdf_says_what_is_wrong_with_the_password(password: str, code: str) -> None:
    with pytest.raises(PdfPasswordError) as refused:
        extract_text(LOCKED, password)

    assert refused.value.code == code


def test_a_locked_pdf_opens_with_its_password() -> None:
    result = parse_notes(extract_text(LOCKED, "123"))

    assert [note.number for note in result.notes] == ["1001"]


@pytest.mark.parametrize(
    ("pages", "size"),
    [(["a"] * (MAX_PAGES + 1), (700, 900)), (["a"], (20_000, 900))],
)
def test_too_many_or_too_large_pages_are_refused(
    note_pdf: MakePdf, pages: Sequence[str], size: tuple[int, int]
) -> None:
    with pytest.raises(PdfRefusedError, match="grande"):
        extract_text(note_pdf(pages, size=size), "")


def test_a_pdf_without_text_is_refused(note_pdf: MakePdf) -> None:
    with pytest.raises(PdfRefusedError, match="texto"):
        extract_text(note_pdf([""]), "")


def test_a_broken_pdf_is_refused() -> None:
    with pytest.raises(PdfRefusedError, match="abrir"):
        extract_text(b"%PDF-1.4\nlixo", "")


def test_the_reader_does_not_receive_the_application_secrets(
    note_pdf: MakePdf, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.adapters.connectors.sinacor import pdf  # noqa: PLC0415

    monkeypatch.setenv("APP_MASTER_KEY", "segredo")
    seen: dict[str, object] = {}
    real = pdf.subprocess.run

    def spy(*args: object, **kwargs: object) -> object:
        seen.update(kwargs, args=args)
        return real(*args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(pdf.subprocess, "run", spy)

    extract_text(note_pdf([BUY]), "senha-digitada")

    assert "APP_MASTER_KEY" not in seen["env"]  # type: ignore[operator]
    assert "senha-digitada" not in str(seen["args"])
    # O que a biblioteca escrever no erro padrão não é guardado na memória da API.
    assert seen["stderr"] == subprocess.DEVNULL


def test_the_reader_process_cannot_take_all_the_memory() -> None:
    code = (
        "from carteira.adapters.connectors.sinacor.pdf_worker import limit_memory\n"
        "limit_memory(400 * 1024 * 1024)\n"
        "try:\n    bytearray(800 * 1024 * 1024)\n"
        "except MemoryError:\n    print('limitado')\n"
    )

    done = subprocess.run(  # noqa: S603 - código fixo deste teste
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=True
    )

    assert done.stdout.strip() == "limitado"


def test_what_is_drawn_outside_the_page_is_not_read(note_pdf: MakePdf) -> None:
    page = "\n".join(["linha na folha", *[""] * 94, "texto fora da folha"])

    text = extract_text(note_pdf([page]), "")

    assert "linha na folha" in text
    assert "fora" not in text
