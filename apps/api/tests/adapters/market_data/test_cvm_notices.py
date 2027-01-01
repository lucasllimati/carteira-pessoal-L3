"""Comunicados pelos arquivos da CVM (ADR 0060), com empresas e fundos inventados."""

import csv
import io
import zipfile
from datetime import date

import httpx
import pytest

from carteira.adapters.market_data.cvm_notices import (
    CvmNoticeProvider,
    company_notice,
    fund_notice,
    safe_url,
)
from carteira.domain.portfolio.notices import MAX_TITLE, NoticeKind

COMPANY, FUND = "11.222.333/0001-81", "00.000.000/0001-91"
LINK = "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?numProtocolo=1"
FNET = "https://fnet.bmfbovespa.com.br/fnet/publico/downloadDocumento?id=77"
TODAY = date(2027, 1, 10)


def table(rows: list[dict[str, str]]) -> bytes:
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=list(rows[0]), delimiter=";")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode("latin-1")


def packed(member: str, rows: list[dict[str, str]]) -> bytes:
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        archive.writestr(member, table(rows))
    return body.getvalue()


def company(**changes: str) -> dict[str, str]:
    return {
        "CNPJ_Companhia": COMPANY,
        "Data_Referencia": "2026-12-20",
        "Categoria": "Fato Relevante",
        "Tipo": "",
        "Especie": "",
        "Assunto": "Aquisição  de||empresa",
        "Data_Entrega": "2026-12-20",
        "Protocolo_Entrega": "000001IPE201220260100000001-10",
        "Link_Download": LINK,
        **changes,
    }


def fund(**changes: str) -> dict[str, str]:
    return {
        "CNPJ_FUNDO_CLASSE": FUND,
        "DT_COMPTC": "2026-11-30",
        "DT_RECEB": "2026-12-15",
        "TP_DOC": "RELAT GERENCIAL",
        "NM_ARQ": "",
        "ID_DOC": "77",
        "LINK_ARQ": FNET,
        **changes,
    }


def test_a_company_notice_keeps_the_subject_and_the_official_link() -> None:
    notice = company_notice(company())
    assert notice is not None
    assert (notice.kind, notice.title, notice.url) == (
        NoticeKind.RELEVANT,
        "Aquisição de; empresa",
        LINK,
    )
    assert notice.key == "ipe-000001IPE201220260100000001-10"


def test_a_meeting_is_dated_and_vote_maps_are_left_out() -> None:
    row = company(
        Categoria="Assembleia", Tipo="AGE", Especie="Edital de Convocação", Assunto="Mudar o nome"
    )
    notice = company_notice({**row, "Data_Referencia": "2027-02-01"})
    assert notice is not None
    assert notice.event_day == date(2027, 2, 1)
    assert notice.title == "Edital de Convocação (AGE): Mudar o nome"
    assert company_notice({**row, "Especie": "Boletim de voto a distância"}) is None
    assert company_notice({**row, "Tipo": "AGDEB"}) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"Categoria": "Reunião da Administração"},
        {"Data_Entrega": "ontem"},
        {"Link_Download": "https://exemplo.com/x"},
        {"Protocolo_Entrega": "<b>"},
    ],
)
def test_other_papers_and_broken_rows_are_dropped(changes: dict[str, str]) -> None:
    assert company_notice(company(**changes)) is None


def test_a_very_long_subject_is_cut() -> None:
    notice = company_notice(company(Assunto="a" * 900))
    assert notice is not None
    assert len(notice.title) == MAX_TITLE


def test_a_fund_report_says_the_month_and_opens_instead_of_downloading() -> None:
    notice = fund_notice(fund())
    assert notice is not None
    assert (notice.kind, notice.title) == (NoticeKind.REPORT, "Relatório gerencial (11/2026)")
    assert notice.url.endswith("/exibirDocumento?id=77&cvm=true")
    assert fund_notice(fund(TP_DOC="REGUL FDO")) is None


def test_only_official_addresses_over_https() -> None:
    assert safe_url("http://sistemas.cvm.gov.br/docs/a.pdf") == (
        "https://sistemas.cvm.gov.br/docs/a.pdf"
    )
    for bad in ("javascript:alert(1)", "https://web.cvm.gov.br.exemplo.com/", "", None):
        assert safe_url(bad) is None


def provider(files: dict[str, bytes]) -> CvmNoticeProvider:
    def answer(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, content=files[name]) if name in files else httpx.Response(404)

    return CvmNoticeProvider(
        httpx.Client(transport=httpx.MockTransport(answer)), clock=lambda: 1.0, today=lambda: TODAY
    )


def test_notices_by_code_from_last_year_while_the_new_file_does_not_exist() -> None:
    codes = [{"CNPJ_Companhia": COMPANY, "Codigo_Negociacao": "ABCD4", "Mercado": "Bolsa"}]
    funds = [
        {
            "CNPJ_Fundo_Classe": FUND,
            "Codigo_ISIN": "BRFNDOCTF001",
            "Mercado_Negociacao_Bolsa": "S",
            "Data_Referencia": "2026-11-01",
        }
    ]
    found = provider(
        {
            "fca_cia_aberta_2026.zip": packed("fca_cia_aberta_valor_mobiliario_2026.csv", codes),
            "inf_mensal_fii_2026.zip": packed("inf_mensal_fii_geral_2026.csv", funds),
            "ipe_cia_aberta_2026.zip": packed(
                "ipe_cia_aberta_2026.csv",
                [
                    company(),
                    company(Data_Entrega="2026-01-02", Protocolo_Entrega="velho"),
                    company(CNPJ_Companhia="99.999.999/0001-00", Protocolo_Entrega="outra"),
                ],
            ),
            "eventual_fi_2026.csv": table([fund()]),
        }
    ).notices()
    assert {code: len(items) for code, items in found.items()} == {"ABCD": 1, "FNDO": 1}


def test_source_down_gives_nothing() -> None:
    assert provider({}).notices() == {}
