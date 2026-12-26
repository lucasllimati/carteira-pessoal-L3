"""Balanços das empresas na CVM (transporte simulado; CSVs sintéticos no formato da CVM)."""

import io
import zipfile
from datetime import date
from decimal import Decimal

import httpx

from carteira.adapters.market_data.cvm_balances import CvmBalanceProvider

CNPJ = "11.111.111/0001-11"
FCA = "CNPJ_Companhia;Codigo_Negociacao;Mercado"
CAPITAL = "CNPJ_CIA;DT_REFER;VERSAO;QT_ACAO_TOTAL_CAP_INTEGR;QT_ACAO_TOTAL_TESOURO"
EQUITY = "CNPJ_CIA;DT_REFER;VERSAO;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA"
PROFIT = (
    "CNPJ_CIA;DT_REFER;VERSAO;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;DT_INI_EXERC;DT_FIM_EXERC;"
    "CD_CONTA;DS_CONTA;VL_CONTA"
)
TOTAL = "3.11;Lucro/Prejuízo Consolidado do Período"
OWNERS = "3.11.01;Atribuído a Sócios da Empresa Controladora"
PER_SHARE = "3.99.01.01;ON"
NOW, BEFORE = "ÚLTIMO", "PENÚLTIMO"
Q3, YEAR = "2026-09-30", "2025-12-31"
NINE, SAME_NINE = "2026-01-01;2026-09-30", "2025-01-01;2025-09-30"
WHOLE = "2025-01-01;2025-12-31"


def equity(name: str, value: str, *, day: str = Q3, version: int = 1, order: str = NOW) -> str:
    return f"{CNPJ};{day};{version};REAL;MIL;{order};{name};{value}"


def profit(
    account: str, value: str, period: str, *, day: str = Q3, version: int = 1, order: str = NOW
) -> str:
    return f"{CNPJ};{day};{version};REAL;MIL;{order};{period};{account};{value}"


QUARTER = {
    "composicao_capital": [CAPITAL, f"{CNPJ};{Q3};1;1010;10"],
    "BPP_con": [
        EQUITY,
        equity("2.03;Patrimônio Líquido Consolidado", "11000"),
        equity("2.03.09;Participação dos Acionistas Não Controladores", "1000"),
        equity("2.03;Patrimônio Líquido Consolidado", "77777", order=BEFORE),
    ],
    "DRE_con": [
        PROFIT,
        profit(TOTAL, "3300", NINE),
        profit(OWNERS, "3000", NINE),
        profit(OWNERS, "900", "2026-07-01;2026-09-30"),  # só o trimestre: não é o acumulado
        profit(PER_SHARE, "3.05", NINE),
        profit(TOTAL, "2200", SAME_NINE, order=BEFORE),
        profit(OWNERS, "2000", SAME_NINE, order=BEFORE),
    ],
}
ANNUAL = {
    "composicao_capital": [CAPITAL, f"{CNPJ};{YEAR};1;1010;10"],
    "BPP_con": [EQUITY, equity("2.03;Patrimônio Líquido Consolidado", "9000", day=YEAR)],
    "DRE_con": [
        PROFIT,
        profit(TOTAL, "4400", WHOLE, day=YEAR),
        profit(OWNERS, "4000", WHOLE, day=YEAR),
        profit(PER_SHARE, "4.00", WHOLE, day=YEAR),
    ],
}


def zipped(kind: str, year: int, parts: dict[str, list[str]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for part, lines in parts.items():
            name = f"{kind}_cia_aberta_{part}_{year}.csv"
            archive.writestr(name, "\n".join(lines).encode("latin-1"))
    return buffer.getvalue()


def provider(
    quarter: dict[str, list[str]] | None,
    annual: dict[str, list[str]] | None = ANNUAL,
    *,
    today: date = date(2026, 12, 26),
    codes: tuple[str, ...] = (f"{CNPJ};ZZZZ3;Bolsa", f"{CNPJ};ZZZZ4;Bolsa"),
) -> tuple[CvmBalanceProvider, list[str]]:
    answers = {"fca_cia_aberta_2026.zip": zipped("fca", 2026, {"valor_mobiliario": [FCA, *codes]})}
    if quarter is not None:
        answers["itr_cia_aberta_2026.zip"] = zipped("itr", 2026, quarter)
    if annual is not None:
        answers["dfp_cia_aberta_2025.zip"] = zipped("dfp", 2025, annual)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        seen.append(name)
        found = answers.get(name)
        return httpx.Response(404) if found is None else httpx.Response(200, content=found)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return CvmBalanceProvider(client, today=lambda: today), seen


def test_twelve_months_of_the_owners_share_in_reais_per_share() -> None:
    cvm, seen = provider(QUARTER)

    report = cvm.reports()["ZZZZ"]

    # Mil ações em milhares: 1.000.000. Lucro: 4000 + 3000 - 2000; patrimônio sem minoritários.
    assert report.reference == date(2026, 9, 30)
    assert report.profit == Decimal(5)
    assert report.book_value == Decimal(10)
    assert not any("ZZZZ" in name for name in seen)


def test_without_the_annual_balance_only_the_equity_is_known() -> None:
    cvm, _ = provider(QUARTER, None)

    report = cvm.reports()["ZZZZ"]

    assert (report.book_value, report.profit) == (Decimal(10), None)


def test_only_the_annual_balance_is_twelve_months_by_itself() -> None:
    cvm, _ = provider(None)

    report = cvm.reports()["ZZZZ"]

    assert (report.reference, report.profit) == (date(2025, 12, 31), Decimal(4))


def test_a_newer_version_replaces_the_whole_balance() -> None:
    again = [
        profit(TOTAL, "6000", NINE, version=2),
        profit(OWNERS, "6000", NINE, version=2),
        profit(PER_SHARE, "6.00", NINE, version=2),
        profit(OWNERS, "2000", SAME_NINE, version=2, order=BEFORE),
        profit(TOTAL, "2000", SAME_NINE, version=2, order=BEFORE),
        profit(OWNERS, "1", NINE),  # linha velha depois da nova
    ]
    worth = equity("2.03;Patrimônio Líquido Consolidado", "20000", version=2)
    cvm, _ = provider(
        {
            "composicao_capital": [*QUARTER["composicao_capital"], f"{CNPJ};{Q3};2;1000;0"],
            "BPP_con": [*QUARTER["BPP_con"], worth],
            "DRE_con": [*QUARTER["DRE_con"], *again],
        }
    )

    report = cvm.reports()["ZZZZ"]

    assert (report.book_value, report.profit) == (Decimal(20), Decimal(8))


def test_no_number_when_the_declared_profit_per_share_does_not_match() -> None:
    wrong = [line.replace(";3.05", ";55") for line in QUARTER["DRE_con"]]
    other = [line.replace(";4.00", ";77") for line in ANNUAL["DRE_con"]]

    cvm, _ = provider({**QUARTER, "DRE_con": wrong}, {**ANNUAL, "DRE_con": other})

    assert cvm.reports() == {}


def test_the_unit_can_come_from_an_older_balance_with_a_similar_share_count() -> None:
    silent = [line for line in QUARTER["DRE_con"] if ";3.99" not in line]
    cvm, _ = provider({**QUARTER, "DRE_con": silent})
    assert cvm.reports()["ZZZZ"].profit == Decimal(5)

    # Agora em unidades (1.000.000), e nada confirma: a unidade antiga não serve.
    units = [CAPITAL, f"{CNPJ};{Q3};1;1010000;10000"]
    cvm, _ = provider({**QUARTER, "DRE_con": silent, "composicao_capital": units})
    assert cvm.reports() == {}


def test_the_company_alone_answers_when_the_owners_share_is_blank() -> None:
    blank = [
        line.replace(f"{OWNERS};3000", f"{OWNERS};0").replace(f"{OWNERS};900", f"{OWNERS};0")
        for line in QUARTER["DRE_con"]
    ]
    alone = {
        "BPP_ind": [EQUITY, equity("2.03;Patrimônio Líquido", "10000")],
        "DRE_ind": [
            PROFIT,
            profit("3.11;Lucro/Prejuízo do Período", "3000", NINE),
            profit("3.11;Lucro/Prejuízo do Período", "2000", SAME_NINE, order=BEFORE),
        ],
    }
    cvm, _ = provider({**QUARTER, **alone, "DRE_con": blank})

    report = cvm.reports()["ZZZZ"]

    assert (report.book_value, report.profit) == (Decimal(10), None)


def test_a_code_in_two_companies_is_left_out() -> None:
    cvm, _ = provider(
        QUARTER,
        codes=(f"{CNPJ};ZZZZ3;Bolsa", "22.222.222/0001-22;ZZZZ4;Bolsa", f"{CNPJ};YYYY3;Bolsa"),
    )

    assert set(cvm.reports()) == {"YYYY"}


def test_until_may_the_year_before_is_read_too() -> None:
    _, late = built(date(2026, 12, 26))
    _, early = built(date(2026, 2, 10))

    assert "itr_cia_aberta_2025.zip" not in late
    assert {"itr_cia_aberta_2025.zip", "dfp_cia_aberta_2024.zip"} <= set(early)


def built(today: date) -> tuple[CvmBalanceProvider, list[str]]:
    cvm, seen = provider(QUARTER, today=today)
    cvm.reports()
    return cvm, seen


def test_five_years_of_the_whole_company_skip_the_minority_and_short_periods() -> None:
    old = "2024-01-01;2024-12-31"
    earlier = {
        "BPP_con": [
            EQUITY,
            equity("2.03;Patrimônio Líquido Consolidado", "8000", day="2024-12-31"),
        ],
        "DRE_con": [
            PROFIT,
            profit(TOTAL, "-500", old, day="2024-12-31"),
            profit(OWNERS, "-400", old, day="2024-12-31"),
        ],
    }
    answers = {
        "fca_cia_aberta_2026.zip": zipped(
            "fca", 2026, {"valor_mobiliario": [FCA, f"{CNPJ};ZZZZ3;Bolsa"]}
        ),
        "dfp_cia_aberta_2025.zip": zipped("dfp", 2025, ANNUAL),
        "dfp_cia_aberta_2024.zip": zipped("dfp", 2024, earlier),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        found = answers.get(request.url.path.rsplit("/", 1)[-1])
        return httpx.Response(404) if found is None else httpx.Response(200, content=found)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    cvm = CvmBalanceProvider(client, today=lambda: date(2026, 12, 26))

    assert [(y.year, y.equity, y.profit) for y in cvm.histories()["ZZZZ"]] == [
        (2024, Decimal(8_000_000), Decimal(-400_000)),
        (2025, Decimal(9_000_000), Decimal(4_000_000)),
    ]
