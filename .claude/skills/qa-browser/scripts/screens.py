# ruff: noqa: T201 - roteiro de terminal: o resultado sai no console
"""Retrato das telas: print e medidas de todas as rotas, para comparar antes e depois.

    python .claude/skills/qa-browser/scripts/screens.py <pasta de saída> [--only financas,ativo]

Entra com a pessoa de demonstração (`scripts/demo_portfolio.py`) no ambiente de QA e abre
cada rota em 1366 e 390 px. Por tela, grava `<rota>-<largura>.png` e uma linha em
`resumo.md` (e `resumo.json`): tempo até parar de carregar, saltos de layout (CLS), altura,
cartões, textos quebrados à toa, erros do navegador, chamadas que falharam, violações do axe
e rolagem lateral.
Só dados sintéticos, só no próprio computador.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import Browser, StorageState, async_playwright
from playwright.async_api import Error as PlaywrightError

AXE = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"
PASSWORD = "senha de demonstracao longa"  # noqa: S105 - pessoa sintética do QA local
WIDTHS = (1366, 390)
PARALLEL = 5
APP = Path(__file__).resolve().parents[4] / "apps" / "web" / "src" / "app"
QUERY = {"ativo": "?codigo=ITSA4"}
MAX_CLS = 0.1  # acima disto a tela pula ao abrir (o limite "bom" do Web Vitals)
CLS = """
window.__cls = 0;
new PerformanceObserver((list) => {
  for (const e of list.getEntries()) if (!e.hadRecentInput) window.__cls += e.value;
}).observe({ type: "layout-shift", buffered: true });
"""
MEASURE = """() => ({
  cls: Math.round(window.__cls * 1000) / 1000,
  height: document.documentElement.scrollHeight,
  overflow: document.documentElement.scrollWidth > window.innerWidth,
  cards: document.querySelectorAll("main section, main article").length,
  // Texto cortado em linhas por um limite de largura com espaço livre ao lado.
  broken: [...document.querySelectorAll("main p, main h1, main h2, main h3, main li, main dd")]
    .filter((el) => { const c = getComputedStyle(el); const box = el.getBoundingClientRect();
      const up = el.parentElement; const upStyle = getComputedStyle(up);
      if (box.height < parseFloat(c.lineHeight) * 1.6 || c.maxWidth === "none") return false;
      const room = up.clientWidth - parseFloat(upStyle.paddingLeft)
        - parseFloat(upStyle.paddingRight);
      return upStyle.display !== "grid" && room - box.width > 60; })
    .map((el) => el.textContent.trim().slice(0, 50)),
  // Grade de uma linha só com coluna vazia à direita.
  empty: [...document.querySelectorAll("main dl, main ul, main div")]
    .filter((el) => { const c = getComputedStyle(el); if (c.display !== "grid") return false;
      const kids = [...el.children].map((k) => k.getBoundingClientRect())
        .filter((r) => r.width > 0);
      if (kids.length < 2 || new Set(kids.map((r) => Math.round(r.top))).size > 1) return false;
      return el.getBoundingClientRect().right - Math.max(...kids.map((r) => r.right)) > 120; })
    .map((el) => el.textContent.trim().slice(0, 40)),
  // Botão, aba, valor ou título de coluna em duas linhas.
  wrapped: [...document.querySelectorAll(
    "main button, main [role=tab], main th, main dt, main .tabular-nums")]
    .filter((el) => { const c = getComputedStyle(el); const range = document.createRange();
      if (el.children.length > 0 || !el.textContent.trim()) return false;
      range.selectNodeContents(el);
      return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size > 1; })
    .map((el) => el.textContent.trim().slice(0, 40)),
  small: [...document.querySelectorAll("main button, main a, main input, main select")]
    .filter((el) => { const r = el.getBoundingClientRect();
      return r.width > 0 && getComputedStyle(el).display !== "inline" && r.height < 24; }).length,
})"""


def routes() -> list[str]:
    """As rotas saem das pastas com `page.tsx`: tela nova entra sozinha."""
    found = (p.parent.relative_to(APP).as_posix() for p in APP.rglob("page.tsx"))
    return sorted("" if r == "." else r for r in found)


async def visit(
    browser: Browser, state: StorageState, args: argparse.Namespace, route: str, width: int
) -> tuple[dict[str, Any], list[str], list[str]]:
    ctx = await browser.new_context(
        viewport={"width": width, "height": 900},
        locale="pt-BR",
        bypass_csp=True,
        storage_state=state,
        has_touch=width < 768,  # noqa: PLR2004 - a mesma quebra "md" do Tailwind
        color_scheme=args.scheme,
    )
    await ctx.add_init_script(CLS)
    page = await ctx.new_page()
    errors: list[str] = []
    failed: list[str] = []
    page.on("console", lambda m: errors.append(m.text[:160]) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)[:160]))
    page.on(
        "response",
        lambda r: failed.append(f"{r.status} {urlparse(r.url).path}") if r.status >= 400 else None,  # noqa: PLR2004
    )
    started = time.perf_counter()
    await page.goto(f"{args.base}/{route}{QUERY.get(route, '')}", wait_until="networkidle")
    seconds = round(time.perf_counter() - started - 0.5, 2)  # networkidle espera 0,5 s parado
    row: dict[str, Any] = await page.evaluate(MEASURE)
    for attempt in range(3):
        try:
            await page.add_script_tag(url=AXE)
            break
        except PlaywrightError:  # a rede falhou: não perde a volta inteira por um download
            if attempt == 2:  # noqa: PLR2004 - a terceira e última tentativa
                raise
            await asyncio.sleep(2)
    row["axe"] = await page.evaluate(
        "async () => (await axe.run()).violations.map(v => v.id + ':' + v.nodes.length)"
    )
    name = (route or "visao-geral").replace("/", "-")
    await page.screenshot(path=args.out / f"{name}-{width}.png", full_page=True)
    await ctx.close()
    return {"tela": name, "largura": width, "segundos": seconds, **row}, errors, failed


async def run(args: argparse.Namespace) -> int:
    only = set(args.only.split(",")) if args.only else None
    wanted = [r for r in routes() if only is None or (r or "visao-geral") in only]
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome")
        login = await browser.new_context()
        response = await login.request.post(
            args.base + "/api/auth/login",
            data={"email": args.email, "password": PASSWORD},
            headers={"X-Carteira-Client": "web"},
        )
        if not response.ok:
            print(f"Não entrou ({response.status}): rode antes o scripts/demo_portfolio.py.")
            return 2
        state = await login.storage_state()
        gate = asyncio.Semaphore(PARALLEL)

        async def one(route: str, width: int) -> dict[str, Any]:
            async with gate:
                row, errors, failed = await visit(browser, state, args, route, width)
                return {**row, "erros": errors, "falhas": failed}

        rows = await asyncio.gather(*(one(r, w) for r in wanted for w in WIDTHS))
        await browser.close()
    report(args.out, rows)
    return 1 if any(r["cls"] > MAX_CLS for r in rows) else 0


def report(out: Path, rows: list[dict[str, Any]]) -> None:
    (out / "resumo.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    lines = [
        "| Tela | px | s | CLS | altura | cartões | alvos < 24 px | problemas |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        problems = [*r["axe"], *r["falhas"], *r["erros"]]
        if r["overflow"]:
            problems.append("rolagem lateral")
        problems += [f"quebra com espaço: {text}" for text in r["broken"][:5]]
        problems += [f"coluna vazia: {text}" for text in r["empty"][:5]]
        problems += [f"duas linhas: {text}" for text in r["wrapped"][:5]]
        if r["cls"] > MAX_CLS:
            problems.append("pula ao abrir")
        lines.append(
            f"| {r['tela']} | {r['largura']} | {r['segundos']} | {r['cls']} | {r['height']} "
            f"| {r['cards']} | {r['small']} | {'; '.join(problems) or 'ok'} |"
        )
    text = "\n".join(lines) + "\n"
    (out / "resumo.md").write_text(text, "utf-8")
    print(text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    port = os.environ.get("QA_WEB_PORT", "3029")
    parser.add_argument("--base", default=f"http://127.0.0.1:{port}")
    parser.add_argument("--email", default="demo@exemplo.com")
    parser.add_argument("--only", help="rotas separadas por vírgula (ex.: financas,ativo)")
    parser.add_argument("--scheme", choices=("light", "dark"), default="light")
    args = parser.parse_args()
    if urlparse(args.base).hostname not in {"127.0.0.1", "localhost"}:
        print("Recusado: só roda contra o próprio computador.")
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
