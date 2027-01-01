"""Gestora e administrador dos FIIs pelos dados abertos da CVM (transporte simulado, sem
rede; arquivos sintéticos no formato da CVM: ZIP com CSV em Latin-1 e ponto e vírgula)."""

import io
import zipfile

import httpx
import pytest

from carteira.adapters.market_data.cvm_funds import CvmFundProvider, pretty_name
from carteira.domain.portfolio.profile import FundInfo

GERAL_HEADER = (
    "Tipo_Fundo_Classe;CNPJ_Fundo_Classe;Data_Referencia;Versao;Data_Entrega;Nome_Fundo_Classe;"
    "Data_Funcionamento;Publico_Alvo;Codigo_ISIN;Quantidade_Cotas_Emitidas;Fundo_Exclusivo;"
    "Cotistas_Vinculo_Familiar;Mandato;Segmento_Atuacao;Tipo_Gestao;Prazo_Duracao;"
    "Data_Prazo_Duracao;Encerramento_Exercicio_Social;Mercado_Negociacao_Bolsa;"
    "Mercado_Negociacao_MBO;Mercado_Negociacao_MB;Entidade_Administradora_BVMF;"
    "Entidade_Administradora_CETIP;Nome_Administrador;CNPJ_Administrador"
)
FUNDO_HEADER = (
    "ID_Registro_Fundo;CNPJ_Fundo;Codigo_CVM;Data_Registro;Data_Constituicao;Tipo_Fundo;"
    "Denominacao_Social;Data_Cancelamento;Situacao;Data_Inicio_Situacao;"
    "Data_Adaptacao_RCVM175;Data_Inicio_Exercicio_Social;Data_Fim_Exercicio_Social;"
    "Patrimonio_Liquido;Data_Patrimonio_Liquido;Diretor;CNPJ_Administrador;Administrador;"
    "Tipo_Pessoa_Gestor;CPF_CNPJ_Gestor;Gestor"
)


def geral_row(cnpj: str, isin: str, day: str = "2026-10-01", exchange: str = "") -> str:
    cells = [""] * 25
    cells[0], cells[1], cells[2], cells[8] = "Classe", cnpj, day, isin
    cells[18] = exchange
    return ";".join(cells)


def fundo_row(
    cnpj: str,
    admin: str,
    manager: str,
    situation: str = "Em Funcionamento Normal",
    name: str = "",
) -> str:
    cells = [""] * 21
    cells[1], cells[5], cells[8], cells[17], cells[20] = cnpj, "FII", situation, admin, manager
    cells[6] = name
    return ";".join(cells)


def zipped(name: str, lines: list[str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, ("\n".join(lines) + "\n").encode("latin-1"))
    return buffer.getvalue()


GERAL = zipped(
    "inf_mensal_fii_geral_2026.csv",
    [
        GERAL_HEADER,
        geral_row("11.111.111/0001-11", "BRABCDCTF001", "2026-01-01"),
        geral_row("11.111.111/0001-11", "BRABCDCTF001", "2026-10-01"),
        geral_row("22.222.222/0001-22", "BRWXYZCTF002"),
        geral_row("33.333.333/0001-33", "BRQQQQCTF003"),
    ],
)
FUNDOS = zipped(
    "registro_fundo.csv",
    [
        FUNDO_HEADER,
        fundo_row(
            "11111111000111",
            "GENIAL INVESTIMENTOS CORRETORA DE VALORES MOBILIÁRIOS S.A.",
            "PATRIA INVESTIMENTOS LTDA",
        ),
        fundo_row(
            "22222222000122",
            "BTG PACTUAL SERVIÇOS FINANCEIROS S/A DTVM",
            "XP VISTA ASSET MANAGEMENT LTDA.",
        ),
        fundo_row("22222222000122", "ANTIGO ADMINISTRADOR", "ANTIGA GESTORA", "Cancelado"),
    ],
)


def provider(answers: dict[str, httpx.Response]) -> tuple[CvmFundProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        for marker, response in answers.items():
            if marker in request.url.path:
                return response
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return CvmFundProvider(client, year=lambda: 2026), seen


def ok() -> dict[str, httpx.Response]:
    return {
        "inf_mensal_fii_2026.zip": httpx.Response(200, content=GERAL),
        "registro_fundo_classe.zip": httpx.Response(200, content=FUNDOS),
    }


def test_manager_and_administrator_by_the_fii_code() -> None:
    cvm, seen = provider(ok())

    fetched = cvm.funds(["ABCD", "WXYZ", "QQQQ", "NONE"])

    assert fetched.found == {
        "ABCD": FundInfo(
            manager="Patria Investimentos Ltda",
            administrator="Genial Investimentos Corretora de Valores Mobiliários S.A.",
        ),
        "WXYZ": FundInfo(
            manager="XP Vista Asset Management Ltda.",
            administrator="BTG Pactual Serviços Financeiros S/A DTVM",
        ),
    }
    assert fetched.failed == ["NONE", "QQQQ"]
    assert all("cookie" not in r.headers for r in seen)


def test_a_code_without_its_last_digits_still_counts() -> None:
    """O informe do FATN11 traz "BRFATNCTF"; lixo no lugar do código continua de fora."""
    geral = zipped(
        "inf_mensal_fii_geral_2026.csv",
        [
            GERAL_HEADER,
            geral_row("11.111.111/0001-11", "BRABCDCTF"),
            geral_row("22.222.222/0001-22", "BRWXYZCTF0"),
        ],
    )
    cvm, _ = provider({**ok(), "inf_mensal_fii_2026.zip": httpx.Response(200, content=geral)})

    assert set(cvm.funds(["ABCD", "WXYZ"]).found) == {"ABCD"}


def test_etfs_and_fiagros_come_by_the_cnpj_of_the_fixed_list() -> None:
    fundos = zipped(
        "registro_fundo.csv",
        [
            FUNDO_HEADER,
            fundo_row(
                "10.406.511/0001-61",
                "BANCO BNP PARIBAS BRASIL S/A",
                "BLACKROCK BRASIL GESTORA DE INVESTIMENTO LTDA",
                name="FUNDO DE INDICE EXEMPLO",
            ),
        ],
    )
    cvm, _ = provider({**ok(), "registro_fundo_classe.zip": httpx.Response(200, content=fundos)})

    # CNPJ válido (da lista fixa) e a denominação social vão para a ficha do IRPF.
    assert cvm.funds(["BOVA"]).found == {
        "BOVA": FundInfo(
            manager="Blackrock Brasil Gestora de Investimento Ltda",
            administrator="Banco BNP Paribas Brasil S/A",
            cnpj="10406511000161",
            name="Fundo de Indice Exemplo",
        )
    }


def test_the_files_are_downloaded_once_a_day() -> None:
    cvm, seen = provider(ok())

    cvm.funds(["ABCD"])
    cvm.funds(["WXYZ"])

    assert len(seen) == 2


def test_last_year_when_this_years_file_is_missing() -> None:
    answers = {
        "inf_mensal_fii_2025.zip": httpx.Response(
            200, content=GERAL.replace(b"geral_2026", b"geral_2025")
        ),
        "registro_fundo_classe.zip": httpx.Response(200, content=FUNDOS),
    }
    cvm, _ = provider(answers)

    assert set(cvm.funds(["ABCD"]).found) == {"ABCD"}


def test_the_isin_copied_by_another_fund_does_not_steal_the_code() -> None:
    """O TRXF11 saía com o CNPJ de um fundo de 1 cotista que declara o mesmo ISIN."""
    big, small, off = "11.111.111/0001-11", "22.222.222/0001-22", "33.333.333/0001-33"
    listed = [
        geral_row(big, "BRABCDCTF001", "2026-09-01", "S"),
        geral_row(small, "BRABCDCTF001", "2026-11-01", "S"),
        geral_row(off, "BRABCDCTF001", "2026-11-01", "N"),
    ]
    holders = [
        "CNPJ_Fundo_Classe;Total_Numero_Cotistas",
        f"{big};354483",
        f"{small};1",
        f"{off};9999999",
    ]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("inf_mensal_fii_geral_2026.csv", "\n".join([GERAL_HEADER, *listed]))
        archive.writestr("inf_mensal_fii_complemento_2026.csv", "\n".join(holders))
    cvm, _ = provider(
        {**ok(), "inf_mensal_fii_2026.zip": httpx.Response(200, content=buffer.getvalue())}
    )

    assert cvm.funds(["ABCD"]).found["ABCD"].manager == "Patria Investimentos Ltda"


@pytest.mark.parametrize(
    "answers",
    [
        {},
        {"inf_mensal_fii_2026.zip": httpx.Response(200, content=b"nao e zip")},
        {
            "inf_mensal_fii_2026.zip": httpx.Response(200, content=zipped("outro.csv", ["a;b"])),
            "registro_fundo_classe.zip": httpx.Response(200, content=FUNDOS),
        },
        {
            "inf_mensal_fii_2026.zip": httpx.Response(200, content=GERAL),
            "registro_fundo_classe.zip": httpx.Response(
                200, headers={"content-length": "999999999"}, content=b"x"
            ),
        },
    ],
)
def test_broken_or_missing_files_fail_every_code(answers: dict[str, httpx.Response]) -> None:
    cvm, _ = provider(answers)

    fetched = cvm.funds(["ABCD"])

    assert (fetched.found, fetched.failed) == ({}, ["ABCD"])


def test_hostile_names_are_dropped() -> None:
    fundos = zipped(
        "registro_fundo.csv",
        [FUNDO_HEADER, fundo_row("11111111000111", "ADM\x00", "G" * 200)],
    )
    cvm, _ = provider(
        {
            "inf_mensal_fii_2026.zip": httpx.Response(200, content=GERAL),
            "registro_fundo_classe.zip": httpx.Response(200, content=fundos),
        }
    )

    assert cvm.funds(["ABCD"]).found == {"ABCD": FundInfo(manager=None, administrator=None)}


@pytest.mark.parametrize(
    ("raw", "pretty"),
    [
        ("PATRIA INVESTIMENTOS LTDA", "Patria Investimentos Ltda"),
        ("XP VISTA ASSET MANAGEMENT LTDA.", "XP Vista Asset Management Ltda."),
        ("INTRAG DTVM LTDA.", "Intrag DTVM Ltda."),
        ("BANCO DO BRASIL S.A.", "Banco do Brasil S.A."),
    ],
)
def test_names_are_written_in_title_case(raw: str, pretty: str) -> None:
    assert pretty_name(raw) == pretty


def test_a_failure_keeps_the_good_index_and_waits_an_hour() -> None:
    """Falha no dia seguinte não apaga o índice de ontem; nova tentativa só depois de 1 h."""
    clock = Clock()
    answers = ok()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        for marker, response in answers.items():
            if marker in request.url.path:
                return response
        return httpx.Response(404)

    cvm = CvmFundProvider(
        httpx.Client(transport=httpx.MockTransport(handler)), clock=clock, year=lambda: 2026
    )
    assert set(cvm.funds(["ABCD"]).found) == {"ABCD"}
    answers.clear()  # a CVM sai do ar
    clock.now += 86_401

    assert set(cvm.funds(["ABCD"]).found) == {"ABCD"}
    calls = len(seen)
    clock.now += 60
    cvm.funds(["ABCD"])
    assert len(seen) == calls  # dentro da hora de espera, não baixa de novo


@pytest.mark.parametrize(
    "content", [b"PK\x03\x04" + b"\x00" * 40, b"PK\x05\x06" + b"\x00" * 18, b"\x1f\x8b"]
)
def test_any_broken_archive_is_a_failure_not_an_error(content: bytes) -> None:
    """ZIP truncado, vazio ou de outro formato: falha guardada, nunca erro 500."""
    cvm, _ = provider({"inf_mensal_fii_2026.zip": httpx.Response(200, content=content)})

    assert cvm.funds(["ABCD"]).failed == ["ABCD"]


def test_a_slow_download_stops_at_the_total_deadline() -> None:
    clock = Clock()

    def slow(request: httpx.Request) -> httpx.Response:
        clock.now += 121
        return httpx.Response(200, content=GERAL)

    cvm = CvmFundProvider(
        httpx.Client(transport=httpx.MockTransport(slow)), clock=clock, year=lambda: 2026
    )

    assert cvm.funds(["ABCD"]).failed == ["ABCD"]


def test_the_request_uses_a_generic_user_agent() -> None:
    cvm, seen = provider(ok())

    cvm.funds(["ABCD"])

    assert {r.headers["user-agent"] for r in seen} == {"Mozilla/5.0 (compatible)"}


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_an_alphanumeric_fund_cnpj_keeps_its_letters() -> None:
    """IN RFB 2.229/2024: CNPJ com letras casa o informe mensal com o cadastro."""
    geral = zipped(
        "inf_mensal_fii_geral_2026.csv",
        [GERAL_HEADER, geral_row("12.ABC.345/01DE-35", "BRLETRCTF001")],
    )
    fundos = zipped(
        "registro_fundo.csv",
        [FUNDO_HEADER, fundo_row("12.abc.345/01de-35", "ADMINISTRADORA", "GESTORA")],
    )
    cvm, _ = provider(
        {
            **ok(),
            "inf_mensal_fii_2026.zip": httpx.Response(200, content=geral),
            "registro_fundo_classe.zip": httpx.Response(200, content=fundos),
        }
    )

    assert cvm.funds(["LETR"]).found["LETR"].cnpj == "12ABC34501DE35"
