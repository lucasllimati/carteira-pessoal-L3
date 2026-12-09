"""Comprovantes anexados aos lançamentos: que arquivos valem e quanto cabe.

O tipo vem dos primeiros bytes do arquivo (magic bytes), nunca do nome nem do
Content-Type enviado: só PDF, PNG, JPEG e WebP. HTML, SVG e o resto são recusados (um
SVG ou HTML aberto pelo navegador poderia rodar script).
"""

from enum import StrEnum

MAX_ATTACHMENT_BYTES = 2 * 1024 * 1024  # o mesmo teto de corpo da API
MAX_PER_TRANSACTION = 5
MAX_PER_USER = 500


class AttachmentKind(StrEnum):
    PDF = "pdf"
    PNG = "png"
    JPEG = "jpeg"
    WEBP = "webp"

    @property
    def media_type(self) -> str:
        return "application/pdf" if self is AttachmentKind.PDF else f"image/{self.value}"

    @property
    def extension(self) -> str:
        return "jpg" if self is AttachmentKind.JPEG else self.value


def detect_kind(content: bytes) -> AttachmentKind | None:
    if content.startswith(b"%PDF-"):
        return AttachmentKind.PDF
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return AttachmentKind.PNG
    if content.startswith(b"\xff\xd8\xff"):
        return AttachmentKind.JPEG
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return AttachmentKind.WEBP
    return None
