"""Comprovantes: o tipo vem dos primeiros bytes, nunca do nome nem do Content-Type."""

import pytest

from carteira.domain.finance.attachments import AttachmentKind, detect_kind

PDF = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00"
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 "


@pytest.mark.parametrize(
    ("content", "kind"),
    [
        (PDF, AttachmentKind.PDF),
        (PNG, AttachmentKind.PNG),
        (JPEG, AttachmentKind.JPEG),
        (WEBP, AttachmentKind.WEBP),
    ],
)
def test_detect_kind_reads_the_magic_bytes(content: bytes, kind: AttachmentKind) -> None:
    assert detect_kind(content) is kind


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html><script>alert(1)</script>",
        b"<svg xmlns='http://www.w3.org/2000/svg'/>",
        b"GIF89a\x01\x00",
        b"RIFF\x24\x00\x00\x00WAVEfmt ",
        b"PK\x03\x04",
        b"  %PDF-1.7",
    ],
)
def test_detect_kind_refuses_anything_else(content: bytes) -> None:
    assert detect_kind(content) is None


def test_each_kind_has_a_media_type_and_an_extension() -> None:
    assert AttachmentKind.PDF.media_type == "application/pdf"
    assert AttachmentKind.JPEG.extension == "jpg"
    assert {k.media_type for k in AttachmentKind} == {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/webp",
    }
