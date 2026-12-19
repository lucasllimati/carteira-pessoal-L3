"""Texto de uma nota em PDF, lido num processo separado (ADR 0017).

O arquivo vem de fora e o leitor de PDF é uma biblioteca grande: ele roda num processo
próprio (`pdf_worker`), sem as variáveis de ambiente do app (que têm segredos) e com tempo
e memória limitados. A senha vai pela entrada do processo (nunca por argumento, que aparece
na lista de processos), fica só em memória e nunca é registrada.
"""

import json
import logging
import os
import subprocess
import sys

from carteira.adapters.connectors.sinacor import pdf_worker
from carteira.domain.errors import DomainError

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 30
# O mínimo para o Python subir; nada de URL de banco, chave mestra ou tokens.
_ENVIRONMENT = ("SYSTEMROOT", "SystemRoot", "PATH", "TEMP", "TMP", "LANG", "LC_ALL")
_REFUSALS = {
    pdf_worker.TOO_BIG: "O PDF é grande demais para uma nota (páginas ou tamanho da folha).",
    pdf_worker.NO_TEXT: "O PDF não tem texto (parece uma foto). Baixe a nota no site da corretora.",
}
_BROKEN = "Não consegui abrir o PDF. Baixe a nota de novo no site da corretora."


class NotAPdfError(DomainError):
    """O arquivo não é um PDF."""


class PdfPasswordError(DomainError):
    """PDF protegido: `code` diz à tela se faltou a senha ou se ela está errada."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


class PdfRefusedError(DomainError):
    """PDF que não dá para ler (grande demais, sem texto, quebrado ou lento)."""


class PdfTimeoutError(PdfRefusedError):
    """O processo de leitura passou do prazo que recebeu."""


def extract_text(content: bytes, password: str, *, timeout: float = TIMEOUT_SECONDS) -> str:
    """O texto do PDF com o desenho da página, uma página por `\\f`."""
    if not content.startswith(b"%PDF-"):
        raise NotAPdfError("O arquivo não é um PDF. Envie a nota como a corretora entrega.")
    header = json.dumps({"password": password}).encode() + b"\n"
    try:
        done = subprocess.run(  # noqa: S603 - comando fixo; o arquivo vai pela entrada
            [sys.executable, "-I", "-m", pdf_worker.__name__],
            input=header + content,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # nunca lido: não pode ocupar a memória da API
            timeout=timeout,
            env={name: os.environ[name] for name in _ENVIRONMENT if name in os.environ},
            check=False,
        )
    except subprocess.TimeoutExpired:
        logger.warning("pdf reader timed out")
        raise PdfTimeoutError(
            "Este PDF demorou demais para abrir e ficou de fora. "
            "Envie-o sozinho para tentar de novo."
        ) from None
    if done.returncode == pdf_worker.OK:
        return done.stdout.decode("utf-8")
    if done.returncode == pdf_worker.LOCKED:
        if password:
            raise PdfPasswordError("Senha do PDF incorreta.", code="wrong_password")
        raise PdfPasswordError(
            "Este PDF pede senha. Digite a senha e leia de novo.", code="password_required"
        )
    logger.info("pdf reader refused a file code=%s", done.returncode)
    raise PdfRefusedError(_REFUSALS.get(done.returncode, _BROKEN))
