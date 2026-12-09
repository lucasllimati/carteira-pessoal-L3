"""Peças comuns dos testes de ponta a ponta (Playwright) contra o ambiente de QA.

O ambiente é o do `qa.sh` (banco descartável, API e build de produção da web, sem `.env`).
Cada teste cria uma pessoa sintética nova (e-mail de exemplo), então os testes não
dependem uns dos outros nem de dado deixado por outra execução.
"""

from __future__ import annotations

import os
import time
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

REPO = Path(__file__).resolve().parents[2]
# Única fonte de dados: arquivo sintético versionado junto dos testes da API.
FIXTURE = REPO / "apps/api/tests/fixtures/template_csv/carteira-e2e.csv"
WEB_HEADER = {"X-Carteira-Client": "web"}
PASSWORD = "senha de demonstracao longa"  # pessoa sintética do QA local


def _base_url() -> str:
    url = os.environ.get("E2E_BASE_URL")
    if not url:
        url = f"http://127.0.0.1:{os.environ.get('QA_WEB_PORT', '3029')}"
    return url.rstrip("/")


@pytest.fixture(scope="session")
def base_url() -> str:
    url = _base_url()
    try:
        with urllib.request.urlopen(url + "/api/health", timeout=5) as response:  # noqa: S310 - URL local do QA
            healthy = response.status == 200  # noqa: PLR2004
    except OSError:
        healthy = False
    if not healthy:
        pytest.exit(
            f"Ambiente de QA fora do ar em {url}. Suba com o qa.sh (db, build, api, web); "
            "veja scripts/e2e/README.md.",
            returncode=2,
        )
    return url


@pytest.fixture(scope="session")
def chrome() -> Iterator[Browser]:
    channel = os.environ.get("E2E_BROWSER_CHANNEL", "chrome") or None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel)
        try:
            yield browser
        finally:
            browser.close()


@dataclass
class Person:
    email: str
    context: BrowserContext
    page: Page

    def import_fixture(self) -> dict[str, object]:
        """Importa o CSV sintético pela API, como a tela faz (`POST /imports`)."""
        response = self.context.request.post(
            "/api/imports",
            multipart={
                "file": {
                    "name": FIXTURE.name,
                    "mimeType": "text/csv",
                    "buffer": FIXTURE.read_bytes(),
                }
            },
            headers=WEB_HEADER,
        )
        assert response.ok, f"importação falhou: {response.status} {response.text()[:200]}"
        result: dict[str, object] = response.json()
        return result


def _new_email(tag: str) -> str:
    return f"e2e-{tag}-{time.time_ns()}@exemplo.com"


def new_context(chrome: Browser, base_url: str) -> BrowserContext:
    return chrome.new_context(
        base_url=base_url, viewport={"width": 1366, "height": 900}, locale="pt-BR"
    )


def register(context: BrowserContext, email: str) -> None:
    response = context.request.post(
        "/api/auth/register",
        data={"email": email, "password": PASSWORD},
        headers=WEB_HEADER,
    )
    assert response.ok, f"cadastro falhou: {response.status} {response.text()[:200]}"


@pytest.fixture
def account(chrome: Browser, base_url: str) -> str:
    """Conta sintética criada num contexto descartável: o teste começa sem sessão."""
    email = _new_email("login")
    context = new_context(chrome, base_url)
    try:
        register(context, email)
    finally:
        context.close()
    return email


@pytest.fixture
def chrome_page(chrome: Browser, base_url: str) -> Iterator[Page]:
    """Aba nova, sem sessão nenhuma."""
    context = new_context(chrome, base_url)
    try:
        yield context.new_page()
    finally:
        context.close()


@pytest.fixture
def person(chrome: Browser, base_url: str, request: pytest.FixtureRequest) -> Iterator[Person]:
    """Pessoa sintética já com sessão (o cadastro entra direto)."""
    context = new_context(chrome, base_url)
    email = _new_email(request.node.name.removeprefix("test_").replace("_", "-"))
    register(context, email)
    try:
        yield Person(email=email, context=context, page=context.new_page())
    finally:
        context.close()
