"""Informes dos FIIs na CVM (transporte simulado; CSVs sintéticos no formato da CVM)."""

import io
import zipfile
from datetime import date
from decimal import Decimal

import httpx
import pytest

from carteira.adapters.market_data.cvm_reports import CvmReportProvider
from carteira.domain.portfolio.fund_report import FundReport, Vacancy

PAPER, BRICK = "11.111.111/0001-11", "22.222.222/0001-22"
GERAL = [
    "CNPJ_Fundo_Classe;Data_Referencia;Codigo_ISIN;Mercado_Negociacao_Bolsa",
    f"{PAPER};2026-11-01;BRABCDCTF001;S",
    f"{BRICK};2026-11-01;BRWXYZCTF002;S",
]
COMPLEMENTO = [
    "CNPJ_Fundo_Classe;Data_Referencia;Versao;Total_Numero_Cotistas;Patrimonio_Liquido;"
    "Valor_Patrimonial_Cotas",
    f"{PAPER};2026-10-01;1;900;1000;9.10",
    f"{PAPER};2026-11-01;2;1000;2000.555;9.294155",
    f"{PAPER};2026-11-01;1;999;1999;9.99",  # reentregue: vale a versão 2
    f"{BRICK};2026-10-01;1;50;5000;100.5",
    f"{BRICK};9999-12-31;1;52;5002;77",  # data impossível
    f"{BRICK};2026-11-01;1;51;5001;1.05E-08",  # cota sem sentido: fica o mês anterior
]
IMOVEL = [
    "CNPJ_Fundo_Classe;Data_Referencia;Versao;Classe;Area;Percentual_Vacancia",
    f"{BRICK};2026-06-30;1;Imóveis para renda acabados;100;1",
    f"{BRICK};2026-09-30;1;Imóveis para renda acabados;300;0.1",
    f"{BRICK};2026-09-30;1;Imóveis para renda acabados;100;0",
    f"{BRICK};2026-09-30;1;Imóveis para venda acabados;900;1",
]


def zipped(files: dict[str, list[str]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, lines in files.items():
            archive.writestr(name, "\n".join(lines).encode("latin-1"))
    return buffer.getvalue()


def of_year(lines: list[str], year: int) -> list[str]:
    return [line.replace(";2026-", f";{year}-") for line in lines]


def monthly(year: int = 2026) -> bytes:
    return zipped(
        {
            f"inf_mensal_fii_geral_{year}.csv": of_year(GERAL, year),
            f"inf_mensal_fii_complemento_{year}.csv": of_year(COMPLEMENTO, year),
        }
    )


def quarterly(lines: list[str], year: int = 2026) -> bytes:
    return zipped({f"inf_trimestral_fii_imovel_{year}.csv": of_year(lines, year)})


def provider(answers: dict[str, bytes]) -> tuple[CvmReportProvider, list[str]]:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        name = request.url.path.rsplit("/", 1)[-1]
        found = answers.get(name)
        return httpx.Response(404) if found is None else httpx.Response(200, content=found)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return CvmReportProvider(client, year=lambda: 2026), seen


def test_latest_report_of_each_fund_with_the_vacancy_weighted_by_area() -> None:
    cvm, seen = provider(
        {
            "inf_mensal_fii_2026.zip": monthly(),
            "inf_trimestral_fii_2026.zip": quarterly(IMOVEL),
        }
    )

    assert cvm.reports() == {
        "ABCD": FundReport(date(2026, 11, 1), Decimal("9.294155"), Decimal("2000.555"), 1000),
        "WXYZ": FundReport(
            date(2026, 10, 1),
            Decimal("100.5"),
            Decimal(5000),
            50,
            Vacancy(date(2026, 9, 30), Decimal("7.50"), 2),  # 30 de 400 m²
            Vacancy(date(2026, 6, 30), Decimal("100.00"), 1),
        ),
    }
    cvm.reports()
    assert len(seen) == 2  # os dois arquivos, uma vez por dia
    assert not any("ABCD" in url or "WXYZ" in url for url in seen)


def test_the_vacancy_before_needs_the_quarter_right_before() -> None:
    skipped = [line.replace("2026-06-30", "2026-03-31") for line in IMOVEL]
    cvm, _ = provider(
        {
            "inf_mensal_fii_2026.zip": monthly(),
            "inf_trimestral_fii_2026.zip": quarterly(skipped),
        }
    )

    assert cvm.reports()["WXYZ"].vacancy is not None
    assert cvm.reports()["WXYZ"].vacancy_before is None


def test_last_year_when_this_years_files_are_missing() -> None:
    cvm, _ = provider(
        {
            "inf_mensal_fii_2025.zip": monthly(2025),
            "inf_trimestral_fii_2025.zip": quarterly(IMOVEL, 2025),
        }
    )

    assert cvm.reports()["WXYZ"].vacancy is not None


@pytest.mark.parametrize("vacancy", ["", "1.5", "-0.1", "NaN", "abc"])
def test_a_building_without_a_valid_vacancy_hides_the_average(vacancy: str) -> None:
    lines = [*IMOVEL, f"{BRICK};2026-09-30;1;Imóveis para renda acabados;10;{vacancy}"]
    cvm, _ = provider(
        {"inf_mensal_fii_2026.zip": monthly(), "inf_trimestral_fii_2026.zip": quarterly(lines)}
    )

    assert cvm.reports()["WXYZ"].vacancy is None


def test_the_book_value_survives_without_the_quarterly_file() -> None:
    cvm, _ = provider({"inf_mensal_fii_2026.zip": monthly()})

    assert cvm.reports()["WXYZ"].book_value == Decimal("100.5")


def test_a_broken_quarterly_keeps_yesterdays_index_instead_of_losing_the_vacancy() -> None:
    now = [1000.0]
    answers = {
        "inf_mensal_fii_2026.zip": monthly(),
        "inf_trimestral_fii_2026.zip": quarterly(IMOVEL),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=answers[request.url.path.rsplit("/", 1)[-1]])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    cvm = CvmReportProvider(client, clock=lambda: now[0], year=lambda: 2026)
    assert cvm.reports()["WXYZ"].vacancy is not None

    answers["inf_trimestral_fii_2026.zip"] = b"PK estragado"
    now[0] += 86_401
    assert cvm.reports()["WXYZ"].vacancy is not None


def test_no_file_at_all_is_empty_and_never_raises() -> None:
    cvm, _ = provider({})

    assert cvm.reports() == {}


def test_history_joins_the_years_in_order_and_skips_a_missing_one() -> None:
    cvm, seen = provider(
        {
            "inf_mensal_fii_2026.zip": monthly(),
            "inf_mensal_fii_2024.zip": monthly(2024),
        }
    )

    found = cvm.histories()

    assert [(m.reference, m.book_value, m.holders) for m in found["ABCD"]] == [
        (date(2024, 10, 1), Decimal("9.10"), 900),
        (date(2024, 11, 1), Decimal("9.294155"), 1000),
        (date(2026, 10, 1), Decimal("9.10"), 900),
        (date(2026, 11, 1), Decimal("9.294155"), 1000),  # a reentrega, versão 2
    ]
    asked = len(seen)
    cvm.histories()
    assert len(seen) == asked  # uma vez por dia
    assert not any("ABCD" in url for url in seen)


def test_history_is_empty_when_the_regulator_is_down() -> None:
    cvm, _ = provider({})

    assert cvm.histories() == {}
