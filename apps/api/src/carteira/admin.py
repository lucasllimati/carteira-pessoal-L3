"""Comandos de quem administra o servidor (rodam na máquina do servidor, nunca pela web).

    uv run python -m carteira.admin reset-link pessoa@exemplo.com --base-url http://localhost:3000

`reset-link` gera um link de redefinição de senha de uso único, válido por 30 minutos
(ADR 0010). Entregue o link à pessoa por um canal de confiança; ele não é gravado em log.
"""

import argparse
import logging
import sys
from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.db import (
    database_url,
    make_engine,
    make_session_factory,
    transaction,
)
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    PasswordResetRepository,
    UserRepository,
)
from carteira.application import passwords
from carteira.core.config import get_settings
from carteira.domain.errors import DomainError

logger = logging.getLogger(__name__)


def _base(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("--base-url precisa ser um endereço http(s), ex.: http://localhost:3000")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def issue_reset_link(
    factory: sessionmaker[Session], email: str, *, base_url: str, now: datetime | None = None
) -> str:
    """Link `<base>/redefinir-senha#<token>`; o token vai depois do `#`, que o navegador
    não envia ao servidor (fica fora de logs e do `Referer`)."""
    moment = now or datetime.now(UTC)
    base = _base(base_url)
    with transaction(factory) as session:
        user_id, token = passwords.create_reset_token(
            UserRepository(session), PasswordResetRepository(session), email=email, now=moment
        )
        AuditRepository(session).record(
            user_id, "password.reset_link", "Link de redefinição de senha gerado pelo administrador"
        )
    logger.info("password reset link issued user_id=%s", user_id)
    return f"{base}/redefinir-senha#{token}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m carteira.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    link = commands.add_parser("reset-link", help="link de redefinição de senha (30 min)")
    link.add_argument("email")
    link.add_argument("--base-url", default="http://localhost:3000")
    args = parser.parse_args(argv)

    engine = make_engine(database_url(get_settings()))
    try:
        url = issue_reset_link(make_session_factory(engine), args.email, base_url=args.base_url)
    except (DomainError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    finally:
        engine.dispose()
    sys.stdout.write(
        f"Link de redefinição (uso único, vale 30 minutos). Envie só para a pessoa:\n{url}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
