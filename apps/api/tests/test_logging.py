import io
import logging
from pathlib import Path

import pytest

from carteira.core.logging import configure_logging, redact


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("cpf 123.456.789-09 ok", "cpf ***CPF*** ok"),
        ("cpf 12345678909", "cpf ***CPF***"),
        ("cnpj 11.222.333/0001-81", "cnpj ***CNPJ***"),
        ("cartao 4111111111111111", "cartao ***NUM***"),
        ("valor 1234.56", "valor 1234.56"),
    ],
)
def test_redact_masks_pii(raw: str, expected: str) -> None:
    assert redact(raw) == expected


def test_exception_traceback_and_args_are_redacted() -> None:
    stream = io.StringIO()
    configure_logging("INFO", stream=stream)
    logger = logging.getLogger("carteira.tests")

    try:
        raise ValueError("cpf 123.456.789-09")  # noqa: TRY301
    except ValueError:
        logger.exception("falhou para %s", "98765432100")

    output = stream.getvalue()
    assert "123.456.789-09" not in output
    assert "98765432100" not in output
    assert "***CPF***" in output


@pytest.mark.parametrize("name", ["uvicorn", "uvicorn.error", "uvicorn.access"])
def test_uvicorn_loggers_are_redacted(name: str) -> None:
    stream = io.StringIO()
    configure_logging("INFO", stream=stream)

    logging.getLogger(name).info("GET /x?cpf=12345678909")

    output = stream.getvalue()
    assert "12345678909" not in output
    assert "***CPF***" in output


def test_the_access_log_drops_the_query_of_the_url() -> None:
    """Filtros levam texto que a pessoa escreveu (setor do cadastro) e os ativos dela."""
    stream = io.StringIO()
    configure_logging("INFO", stream=stream)

    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d',
        "127.0.0.1:5000",
        "GET",
        "/income/analysis?sector=Heran%C3%A7a&ticker=ITSA4",
        "1.1",
        200,
    )

    output = stream.getvalue()
    assert '"GET /income/analysis HTTP/1.1" 200' in output
    assert "sector" not in output
    assert "ITSA4" not in output


def test_the_http_library_does_not_log_the_assets_asked() -> None:
    stream = io.StringIO()
    configure_logging("INFO", stream=stream)

    logging.getLogger("httpx").info("HTTP Request: GET https://example.com/chart/ITSA4.SA")
    logging.getLogger("httpx").warning("aviso da biblioteca")

    assert "ITSA4" not in stream.getvalue()
    assert "aviso da biblioteca" in stream.getvalue()


def test_the_file_is_redacted_and_the_terminal_keeps_working(tmp_path: Path) -> None:
    stream = io.StringIO()
    target = tmp_path / "logs" / "api.log"
    configure_logging("INFO", stream=stream, file=str(target))

    logging.getLogger("carteira.tests").info("cpf 12345678909")
    logging.getLogger("uvicorn.error").info("subiu")
    configure_logging("INFO", stream=stream)  # fecha o arquivo (o Windows não apaga aberto)

    text = target.read_text(encoding="utf-8")
    assert "***CPF***" in text
    assert "12345678909" not in text
    assert "subiu" in text
    assert "***CPF***" in stream.getvalue()
