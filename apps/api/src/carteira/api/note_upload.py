"""O que o envio de notas em PDF (negociação e aluguel) tem em comum: limites, leitura dos
arquivos, uma leitura por pessoa e as respostas de erro. A senha nunca entra em mensagem."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import NoReturn

from fastapi import HTTPException, UploadFile, status

from carteira.adapters.connectors.sinacor.pdf import NotAPdfError, PdfPasswordError
from carteira.api.report_gate import ReportBusyError, ReportGate
from carteira.api.routes.portfolio import MAX_UPLOAD_BYTES
from carteira.domain.errors import DomainError

MAX_PASSWORD = 128
MAX_FILES = 100
MAX_BATCH_BYTES = 40 * 1024 * 1024  # o envio inteiro; cada arquivo segue o limite de 2 MB


@contextmanager
def slot(
    gate: ReportGate, user_id: uuid.UUID, waiting: str = "Ainda lendo a nota anterior."
) -> Iterator[None]:
    try:
        with gate.slot(user_id):
            yield
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, waiting) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None


def unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def contents_of(files: list[UploadFile], password: str) -> list[bytes]:
    if len(password) > MAX_PASSWORD:
        raise unprocessable("Senha grande demais.")
    if len(files) > MAX_FILES:
        raise unprocessable(f"Escolha no máximo {MAX_FILES} arquivos por vez.")
    found: list[bytes] = []
    total = 0
    for number, file in enumerate(files, start=1):
        content = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            which = f"O arquivo {number} é" if len(files) > 1 else "Arquivo"
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, f"{which} maior que 2 MB.")
        total += len(content)
        if total > MAX_BATCH_BYTES:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE, "Os arquivos juntos passam de 40 MB."
            )
        found.append(content)
    return found


def refuse(problem: DomainError, number: int | None = None) -> NoReturn:
    """O motivo de um arquivo não ter sido lido, como resposta do pedido inteiro."""
    message = f"Arquivo {number}: {problem}" if number else str(problem)
    if isinstance(problem, NotAPdfError):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, message)
    if isinstance(problem, PdfPasswordError):
        # o `main` responde com o `code` que a tela usa
        raise PdfPasswordError(message, code=problem.code)
    raise unprocessable(message)
