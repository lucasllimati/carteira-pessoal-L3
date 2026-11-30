# ruff: noqa: T201 - roteiro de terminal: o resultado sai no console
"""Peças comuns dos roteiros de QA no navegador (Playwright + axe).

Uso num roteiro (fora do repo, na pasta temporária da sessão):

    import sys
    sys.path.insert(0, r"<repo>/.claude/skills/qa-browser/scripts")
    from qa_kit import Qa

    qa = Qa(out_dir=sys.argv[1])
    with qa.browser() as browser:
        for width in (1366, 390):
            ctx, page = qa.new_person(browser, width, tag="f3")
            page.goto(qa.base + "/financas")
            qa.axe(page, f"{width} finanças")
            qa.no_overflow(page, f"{width} finanças")
            qa.shot(page, f"financas-{width}")
            ctx.close()
    sys.exit(qa.summary())

Só dados sintéticos: cada execução cria uma pessoa nova com e-mail de exemplo.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

AXE = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"
WEB_HEADER = {"X-Carteira-Client": "web"}
PASSWORD = "senha de demonstracao longa"  # noqa: S105 - pessoa sintética do QA local


class Qa:
    def __init__(self, out_dir: str | Path, base: str | None = None) -> None:
        port = os.environ.get("QA_WEB_PORT", "3029")
        self.base = base or f"http://127.0.0.1:{port}"
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.results: list[tuple[str, bool, str]] = []

    @contextmanager
    def browser(self) -> Iterator[Browser]:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            try:
                yield browser
            finally:
                browser.close()

    def new_person(
        self, browser: Browser, width: int, tag: str = "qa"
    ) -> tuple[BrowserContext, Page]:
        """Contexto novo (CSP liberada só para injetar o axe) com uma pessoa recém-criada."""
        ctx = browser.new_context(
            viewport={"width": width, "height": 900}, locale="pt-BR", bypass_csp=True
        )
        email = f"{tag}-{width}-{time.time_ns()}@exemplo.com"
        ctx.request.post(
            self.base + "/api/auth/register",
            data={"email": email, "password": PASSWORD},
            headers=WEB_HEADER,
        )
        return ctx, ctx.new_page()

    def api(self, ctx: BrowserContext, method: str, path: str, data: object = None) -> object:
        """Atalho para montar dados pela API com a sessão do contexto."""
        response = ctx.request.fetch(
            self.base + "/api" + path, method=method, data=data, headers=WEB_HEADER
        )
        if not response.ok:
            raise RuntimeError(f"{method} {path}: {response.status} {response.text()[:200]}")
        return response.json() if response.text() else None

    def check(self, name: str, *, ok: bool, detail: str = "") -> None:
        self.results.append((name, ok, detail))
        print(
            ("OK    " if ok else "FALHA ") + name + (f" :: {detail}" if detail and not ok else "")
        )

    def soft(self, name: str, action: Callable[[], object]) -> None:
        """Roda um `expect(...)` sem derrubar o roteiro inteiro."""
        try:
            action()
            self.check(name, ok=True)
        except AssertionError as exc:
            self.check(name, ok=False, detail=str(exc)[:200])

    def axe(self, page: Page, label: str) -> None:
        page.add_script_tag(url=AXE)
        found = page.evaluate(
            "async () => (await axe.run()).violations.map(v => v.id + ':' + v.nodes.length)"
        )
        self.check(f"axe sem violações ({label})", ok=not found, detail=", ".join(found))

    def no_overflow(self, page: Page, label: str) -> None:
        wide = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        self.check(f"sem rolagem lateral ({label})", ok=not wide)

    def shot(self, page: Page, name: str) -> Path:
        path = self.out / f"{name}.png"
        page.screenshot(path=path, full_page=True)
        return path

    def summary(self) -> int:
        failed = [r for r in self.results if not r[1]]
        print(f"{len(self.results) - len(failed)}/{len(self.results)} OK")
        return 1 if failed else 0
