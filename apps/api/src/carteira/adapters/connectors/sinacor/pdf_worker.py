"""Processo que abre o PDF da nota (quem chama é o `pdf.py`).

Entrada: uma linha JSON `{"password": ...}` e os bytes do PDF. Saída: o texto com o desenho
da página, em UTF-8, uma página por `\\f`; o motivo de uma recusa vai no código de saída.
Nada vai para o disco nem para o erro padrão: o conteúdo e a senha são dados pessoais.
"""

import io
import json
import logging
import sys
import warnings

from carteira.adapters.connectors.sinacor.win_memory import limit_windows_memory

OK = 0
LOCKED = 10
TOO_BIG = 11
UNREADABLE = 12
NO_TEXT = 13
MAX_PAGES = 30
MAX_PAGE_POINTS = 3000  # a folha A4 tem 595 x 842
MAX_CHARS = 2_000_000
MAX_MEMORY_BYTES = 1024 * 1024 * 1024


class _TooBigError(Exception):
    pass


def limit_memory(max_bytes: int) -> None:
    """Acima deste teto, alocar falha com `MemoryError`."""
    if sys.platform == "win32":
        limit_windows_memory(max_bytes)
    else:
        import resource  # noqa: PLC0415

        resource.setrlimit(resource.RLIMIT_AS, (max_bytes, max_bytes))


def _text(content: bytes, password: str) -> str:
    import pdfplumber  # noqa: PLC0415 - carregado só aqui, já com o limite de memória

    with pdfplumber.open(io.BytesIO(content), password=password) as pdf:
        if len(pdf.pages) > MAX_PAGES:
            raise _TooBigError
        pages: list[str] = []
        size = 0
        for page in pdf.pages:
            if max(page.width, page.height) > MAX_PAGE_POINTS:
                raise _TooBigError
            inside = page.crop(page.bbox)  # o que está desenhado fora da folha não conta
            pages.append(inside.extract_text(layout=True) or "")
            size += len(pages[-1])
            if size > MAX_CHARS:
                raise _TooBigError
    return "\n\f\n".join(pages)


def main() -> int:
    logging.disable(logging.CRITICAL)  # a biblioteca não escreve sobre o conteúdo
    warnings.simplefilter("ignore")
    header = sys.stdin.buffer.readline()
    content = sys.stdin.buffer.read()
    try:
        limit_memory(MAX_MEMORY_BYTES)
        text = _text(content, str(json.loads(header)["password"]))
    except (_TooBigError, MemoryError):
        return TOO_BIG
    except Exception as error:  # borda do processo: o motivo vira o código de saída
        locked = "PDFPasswordIncorrect" in f"{type(error).__name__} {error!r}"
        return LOCKED if locked else UNREADABLE
    if not text.strip():
        return NO_TEXT
    sys.stdout.buffer.write(text.encode("utf-8"))
    return OK


if __name__ == "__main__":
    sys.exit(main())
