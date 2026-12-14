"""Privacidade de ponta a ponta: uma pessoa não vê nada da outra, e "Ocultar valores"
esconde os números em todas as telas principais.

As pessoas são sintéticas e novas a cada teste. Os dados saem do mesmo CSV sintético
dos outros fluxos (ver o README desta pasta).
"""

from __future__ import annotations

import re

from playwright.sync_api import Browser, expect

from conftest import WEB_HEADER, Person, new_context, register

# Um valor em reais à vista, com centavos como o `formatMoney` mostra (o `Intl` põe um
# espaço não separável depois do R$). Os exemplos do glossário ("R$ 5.000") não têm centavos.
MONEY = re.compile(r"R\$\s?[\d.]+,\d{2}")
SCREENS = ("/", "/carteira", "/proventos", "/imposto", "/lancamentos", "/analise")
HIDDEN = "•••••"  # o que `formatMoney` mostra com os valores ocultos
WITH_MARKER = ("/", "/carteira", "/lancamentos")  # telas que sempre mostram valores


def test_other_person_gets_404(person: Person, chrome: Browser, base_url: str) -> None:
    person.import_fixture()
    mine = person.context.request.get("/api/trades", headers=WEB_HEADER).json()
    assert mine, "a primeira pessoa deveria ter negociações"
    trade_id = mine[0]["id"]
    imports = person.context.request.get("/api/imports", headers=WEB_HEADER).json()
    import_id = imports[0]["id"]

    other = new_context(chrome, base_url)
    try:
        register(other, f"e2e-outra-{trade_id[:8]}@exemplo.com")
        api = other.request
        assert api.get("/api/trades", headers=WEB_HEADER).json() == []
        assert api.get("/api/imports", headers=WEB_HEADER).json() == []
        # Recurso alheio = 404 (não revela que existe), mesmo sabendo o id.
        assert api.delete(f"/api/trades/{trade_id}", headers=WEB_HEADER).status == 404  # noqa: PLR2004
        assert api.delete(f"/api/imports/{import_id}", headers=WEB_HEADER).status == 404  # noqa: PLR2004

        page = other.new_page()
        page.goto("/carteira")
        main = page.locator("main")
        expect(main).to_be_visible()
        expect(main.get_by_text("ITSA4")).to_have_count(0)
        expect(main.get_by_text("HGLG11")).to_have_count(0)
    finally:
        other.close()

    # E a primeira pessoa continua com tudo.
    still = person.context.request.get("/api/trades", headers=WEB_HEADER).json()
    assert [t["id"] for t in still] == [t["id"] for t in mine]


def test_hide_values_on_main_screens(person: Person) -> None:
    person.import_fixture()
    page = person.page
    page.goto("/carteira")
    main = page.locator("main")
    expect(main).to_contain_text(MONEY)  # antes: os valores aparecem

    page.get_by_role("button", name="Ocultar valores").first.click()
    expect(page.get_by_text("Mostrar valores").first).to_be_visible()

    for screen in SCREENS:
        page.goto(screen)
        # Espera os dados chegarem: no esqueleto de carregamento não há valor nenhum.
        page.wait_for_load_state("networkidle")
        main = page.locator("main")
        if screen in WITH_MARKER:
            expect(main, f"sem o marcador de oculto em {screen}").to_contain_text(HIDDEN)
        # A escolha vale depois de recarregar e em todas as telas.
        expect(main, f"valor em reais à vista em {screen}").not_to_contain_text(MONEY)
