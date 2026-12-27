"""Bonificações da CVM (ADR 0048), com arquivos sintéticos no formato dela e sem rede."""

import csv
import io
import zipfile
from datetime import date
from decimal import Decimal

import httpx

from carteira.adapters.market_data.cvm_bonuses import CvmBonusProvider

CNPJ = "11.222.333/0001-81"
LINK = "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?numProtocolo=1"


def packed(name: str, rows: list[dict[str, str]]) -> bytes:
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=list(rows[0]), delimiter=";", lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        archive.writestr(name, text.getvalue().encode("latin-1"))
    return body.getvalue()


def increase(**changes: str) -> dict[str, str]:
    return {
        "CNPJ_Companhia": CNPJ,
        "Versao": "2",
        "Data_Deliberacao": "2022-03-10",
        "Data_Emissao": "2022-03-10",
        "Subscricao_Capital_Anterior": "10.00000000",
        "Fator_Cotacao": "R$ por Unidade",
        "Preco_Emissao": "4.12816527",
        "Criterio_Determinacao_Preco_Emissao": "Capitalização de reservas",
        "Forma_Integralizacao": "Bonificação de ações",
        **changes,
    }


def filing(**changes: str) -> dict[str, str]:
    return {
        "CNPJ_Companhia": CNPJ,
        "Categoria": "Fato Relevante",
        "Assunto": "Bonificação  em ações",
        "Data_Entrega": "2025-12-18",
        "Link_Download": LINK,
        **changes,
    }


def provider(
    increases: list[dict[str, str]], filings: list[dict[str, str]], *, broken: str = ""
) -> CvmBonusProvider:
    codes = [{"CNPJ_Companhia": CNPJ, "Codigo_Negociacao": "ABCD4", "Mercado": "Bolsa"}]
    files = {
        "fca_cia_aberta_2025.zip": packed("fca_cia_aberta_valor_mobiliario_2025.csv", codes),
        "fre_cia_aberta_2022.zip": packed(
            "fre_cia_aberta_capital_social_aumento_2022.csv", increases
        ),
        "ipe_cia_aberta_2025.zip": packed("ipe_cia_aberta_2025.csv", filings),
    }

    def answer(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        if name == broken:
            return httpx.Response(500)
        return httpx.Response(200, content=files[name]) if name in files else httpx.Response(404)

    return CvmBonusProvider(
        httpx.Client(transport=httpx.MockTransport(answer)), clock=lambda: 1.0, year=lambda: 2025
    )


def test_price_and_filing_by_the_code_on_the_exchange() -> None:
    found = provider([increase()], [filing()]).bonuses()["ABCD"]
    [price] = found.prices
    assert (price.day, price.percentage, price.price) == (
        date(2022, 3, 10),
        Decimal(10),
        Decimal("4.12816527"),
    )
    [notice] = found.filings
    assert (notice.day, notice.title, notice.url) == (
        date(2025, 12, 18),
        "Bonificação em ações",
        LINK,
    )


def test_only_the_latest_version_of_bonuses_per_share_counts() -> None:
    rows = [
        increase(Versao="1", Preco_Emissao="9"),
        increase(),
        increase(Preco_Emissao="0"),
        increase(Preco_Emissao="NaN"),
        increase(Fator_Cotacao="R$ por Lote de Mil"),
        increase(Forma_Integralizacao="Em dinheiro", Preco_Emissao="7"),
    ]
    assert [p.price for p in provider(rows, [filing()]).bonuses()["ABCD"].prices] == [
        Decimal("4.12816527")
    ]


def test_filings_of_the_leftovers_or_from_elsewhere_are_dropped() -> None:
    rows = [
        filing(Assunto="Leilão das frações da bonificação"),
        filing(Categoria="Assembleia"),
        filing(Link_Download="https://exemplo.com/bonificacao"),
        filing(Link_Download="javascript:alert(1)"),
        filing(Data_Entrega="ontem"),
    ]
    assert provider([increase()], rows).bonuses()["ABCD"].filings == ()


def test_a_failure_says_nothing_instead_of_half_an_answer() -> None:
    down = provider([increase()], [filing()], broken="ipe_cia_aberta_2025.zip")
    assert down.bonuses() == {}
