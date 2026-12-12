"""Fluxos de ponta a ponta: entrar, importar, ver a carteira e o DARF do mês.

Os números saem do CSV sintético `carteira-e2e.csv` (ver o README desta pasta): compra de
1.500 ITSA4 a R$ 10,00 e 10 HGLG11 a R$ 160,00 em 03/11/2026 e venda de 1.000 ITSA4 a
R$ 35,00 em 17/11/2026, sem custos. Vendas de ações de R$ 35.000,00 passam do limite de
isenção, então o lucro de R$ 25.000,00 gera DARF no mês.
"""

from __future__ import annotations

import re

from playwright.sync_api import Page, expect

from conftest import FIXTURE, PASSWORD, Person


def _money(text: str) -> re.Pattern[str]:
    """`R$ 1.234,56` com qualquer espaço depois do R$ (o `Intl` usa o não separável)."""
    return re.compile(re.escape(text).replace(r"\ ", r"\s"))


def _login(page: Page, email: str, password: str) -> None:
    page.goto("/")
    expect(page.get_by_role("heading", name="Entrar na sua carteira")).to_be_visible()
    page.get_by_label("E-mail").fill(email)
    page.get_by_label("Senha", exact=True).fill(password)
    page.get_by_role("button", name="Entrar", exact=True).click()


def test_login_with_wrong_password_shows_error(chrome_page: Page, account: str) -> None:
    _login(chrome_page, account, "senha errada de demonstracao")

    expect(chrome_page.get_by_role("alert")).to_be_visible()
    expect(chrome_page.get_by_role("heading", name="Entrar na sua carteira")).to_be_visible()


def test_login_opens_the_app(chrome_page: Page, account: str) -> None:
    _login(chrome_page, account, PASSWORD)

    expect(chrome_page.get_by_role("heading", name="Entrar na sua carteira")).to_be_hidden()
    expect(chrome_page.get_by_role("link", name="Compras e vendas").first).to_be_visible()


def test_import_the_synthetic_csv_once(person: Person) -> None:
    page = person.page
    page.goto("/importar")
    # A tela tem também o campo das notas de corretagem (PDF): o da planilha aceita CSV.
    sheet = page.locator("input[type=file][accept*='.csv']")
    sheet.set_input_files(FIXTURE)

    expect(page.get_by_text("3 item(ns) novo(s) salvos")).to_be_visible()

    # Idempotente: o mesmo arquivo de novo não duplica nada.
    sheet.set_input_files(FIXTURE)
    expect(page.get_by_text("Este arquivo já tinha sido importado.")).to_be_visible()


def test_portfolio_shows_the_imported_positions(person: Person) -> None:
    person.import_fixture()
    page = person.page
    page.goto("/carteira")

    main = page.locator("main")
    # A lista do celular fica escondida no computador: vale o que está à vista.
    expect(main.get_by_text("ITSA4").filter(visible=True).first).to_be_visible()
    expect(main.get_by_text("HGLG11").filter(visible=True).first).to_be_visible()
    # Sobram 500 ITSA4 pelo preço médio de R$ 10,00 (R$ 5.000,00 aplicados).
    expect(main).to_contain_text(_money("R$ 5.000,00"))
    expect(main).to_contain_text(_money("R$ 1.600,00"))


def test_monthly_tax_shows_the_darf(person: Person) -> None:
    person.import_fixture()
    page = person.page
    page.goto("/imposto")

    months = page.locator("section", has=page.get_by_role("heading", name="Meses com venda"))
    months.get_by_role("group", name="Ano").get_by_role("button", name="2026").click()
    expect(months).to_contain_text(_money("R$ 35.000,00"))  # vendas de ações no ano
    expect(months).to_contain_text("novembro", ignore_case=True)
    expect(months).to_contain_text(_money("R$ 3.748,25"))  # DARF do ano
