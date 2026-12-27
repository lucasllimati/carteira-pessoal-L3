"""Cota diária da CVM: a mais recente, subclasses e o mês anterior. Nada sai para a rede."""

import io
import zipfile
from datetime import date
from decimal import Decimal

import httpx

from carteira.adapters.market_data.cvm_quotas import CvmQuotaProvider, latest_quotas
from carteira.domain.portfolio.fund_quota import FundQuota, fund_value

HEADER = (
    "TP_FUNDO_CLASSE;CNPJ_FUNDO_CLASSE;ID_SUBCLASSE;DT_COMPTC;VL_TOTAL;VL_QUOTA;"
    "VL_PATRIM_LIQ;CAPTC_DIA;RESG_DIA;NR_COTST"
)
ONE, TWO = "00.000.000/0001-91", "11.222.333/0001-81"


def line(cnpj: str, day: str, quota: str, subclass: str = "") -> str:
    return f"CLASSES - FIF;{cnpj};{subclass};{day};1;{quota};1;0;0;1"


def archive(month: str, *lines: str) -> bytes:
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as file:
        file.writestr(f"inf_diario_fi_{month}.csv", "\n".join([HEADER, *lines]))
    return body.getvalue()


def provider(files: dict[str, bytes], today: date) -> tuple[CvmQuotaProvider, list[str]]:
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("_", 1)[-1].removesuffix(".zip")
        asked.append(name)
        return httpx.Response(200, content=files[name]) if name in files else httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(answer))
    return CvmQuotaProvider(client, clock=lambda: 1.0, today=lambda: today), asked


def test_latest_quota_of_the_month_wins_and_the_file_is_read_once() -> None:
    files = {
        "202612": archive("202612", line(ONE, "2026-12-02", "2.5"), line(ONE, "2026-12-01", "2"))
    }
    source, asked = provider(files, date(2026, 12, 27))

    assert source.quotas() == {"00000000000191": FundQuota(date(2026, 12, 2), Decimal("2.5"))}
    source.quotas()
    assert asked == ["202612"]


def test_early_in_the_month_the_previous_file_completes() -> None:
    files = {
        "202612": archive("202612", line(ONE, "2026-12-30", "3"), line(TWO, "2026-12-30", "7")),
        "202701": archive("202701", line(ONE, "2027-01-04", "4")),
    }
    source, _ = provider(files, date(2027, 1, 5))
    found = source.quotas()
    assert (found["00000000000191"].value, found["11222333000181"].value) == (4, 7)

    source, _ = provider({"202612": files["202612"]}, date(2027, 1, 2))
    assert source.quotas()["00000000000191"].value == 3


def test_subclasses_are_never_guessed() -> None:
    def rows(*items: tuple[str, str]) -> list[dict[str, str]]:
        return [
            {
                "CNPJ_FUNDO_CLASSE": ONE,
                "ID_SUBCLASSE": name,
                "DT_COMPTC": "2026-12-01",
                "VL_QUOTA": quota,
            }
            for name, quota in items
        ]

    today = date(2026, 12, 27)
    assert latest_quotas(rows(("A", "1"), ("B", "2")), today) == {}
    assert latest_quotas(rows(("A", "1")), today)["00000000000191"].value == 1
    assert latest_quotas(rows(("A", "1"), ("", "9")), today)["00000000000191"].value == 9


def test_bad_values_are_dropped() -> None:
    today = date(2026, 12, 27)
    for quota, day in (
        ("0", "2026-12-01"),
        ("NaN", "2026-12-01"),
        ("x", "2026-12-01"),
        ("1", "2027-01-01"),
        ("1", "ontem"),
        ("-1", "2026-12-01"),
    ):
        row = {"CNPJ_FUNDO_CLASSE": ONE, "DT_COMPTC": day, "VL_QUOTA": quota}
        assert latest_quotas([row], today) == {}


def test_value_is_quota_times_held_in_cents() -> None:
    assert fund_value(Decimal("45.6859154"), Decimal("10.5")).amount == Decimal("479.70")
