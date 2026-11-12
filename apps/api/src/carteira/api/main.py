"""Ponto de entrada da API."""

from fastapi import FastAPI

from carteira import __version__
from carteira.core.config import get_settings
from carteira.core.logging import configure_logging


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.app_log_level)
    app = FastAPI(title="Carteira Pessoal API", version=__version__)

    @app.get("/health", tags=["infra"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    return app


app = create_app()
