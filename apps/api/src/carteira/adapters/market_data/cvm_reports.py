"""Valor patrimonial, cotistas e vacância dos FIIs pelos informes da CVM (ADR 0012).

- `inf_mensal_fii_<ano>.zip` → `complemento`: valor patrimonial da cota, patrimônio e cotistas
  do mês mais recente. O rendimento do mês **não** é usado: vários fundos o entregam zerado ou
  negativo.
- `inf_trimestral_fii_<ano>.zip` → `imovel`: área e vacância de cada imóvel do trimestre mais
  recente, só os prontos para renda. Se ele não existir, o resto continua valendo.
- Sem o arquivo do ano (janeiro), o do ano anterior. Qualquer outra falha mantém o índice de
  ontem. Reentrega: vale a maior `Versao`. Data fora do ano do arquivo não vale.
- `histories`: o valor patrimonial de cada mês, dos últimos `HISTORY_YEARS` anos e do atual, só
  quando alguém abre o histórico; os arquivos inteiros, de todos os fundos.
- Download, proteções e índice de um dia: `cvm_files.py`. Nada da carteira sai.
"""

import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import httpx

from carteira.adapters.market_data.b3_http import no_cookie_client
from carteira.adapters.market_data.cvm_files import (
    CvmError,
    CvmFiles,
    CvmMissingError,
    DailyIndex,
    cnpj_of,
    monthly_path,
    whole_number,
)
from carteira.domain.portfolio.fund_report import (
    Building,
    FundReport,
    MonthlyBook,
    Vacancy,
    weighted_vacancy,
)

_READY_TO_RENT = "Imóveis para renda acabados"
_MAX_DIGITS = 40
HISTORY_YEARS = 5  # anos fechados do histórico, além do atual
_LIMIT = Decimal(10) ** 15
_MIN_BOOK_VALUE = Decimal("0.000001")
_QUARTER_DAYS = 95  # mais que isso, falta um trimestre no meio


def _number(raw: str | None) -> Decimal | None:
    text = (raw or "").strip()
    if not text or len(text) > _MAX_DIGITS:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() and 0 <= value < _LIMIT else None


def _day(raw: str | None) -> date | None:
    try:
        return date.fromisoformat(raw or "")
    except ValueError:
        return None


class CvmReportProvider:
    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        year: Callable[[], int] = lambda: datetime.now(UTC).year,
    ) -> None:
        self._client = no_cookie_client(client)
        self._clock = clock
        self._year = year
        self._index = DailyIndex("reports", self._build, clock)
        self._history = DailyIndex("history", self._build_history, clock)

    def reports(self) -> Mapping[str, FundReport]:
        return self._index.current()

    def histories(self) -> Mapping[str, Sequence[MonthlyBook]]:
        return self._history.current()

    def _build_history(self) -> dict[str, list[MonthlyBook]]:
        files = CvmFiles(self._client, self._clock)
        this_year = self._year()
        codes = files.fii_codes(this_year) or files.fii_codes(this_year - 1)
        wanted = set(codes.values())
        books: dict[str, list[MonthlyBook]] = {}
        for year in range(this_year - HISTORY_YEARS, this_year + 1):
            try:
                found = _books(files, year, wanted)
            except CvmMissingError:
                continue
            for cnpj, months in found.items():
                books.setdefault(cnpj, []).extend(months)
        return {code: books[cnpj] for code, cnpj in codes.items() if cnpj in books}

    def _build(self) -> dict[str, FundReport]:
        files = CvmFiles(self._client, self._clock)
        for year in (self._year(), self._year() - 1):
            codes = files.fii_codes(year)
            if codes:
                break
        else:
            raise CvmError("informe mensal")
        wanted = set(codes.values())
        vacancies = self._vacancies(files, wanted)
        monthly = _monthly(files, year, wanted, vacancies)
        return {code: monthly[cnpj] for code, cnpj in codes.items() if cnpj in monthly}

    def _vacancies(self, files: CvmFiles, wanted: set[str]) -> dict[str, list[Vacancy]]:
        for year in (self._year(), self._year() - 1):
            try:
                return _quarterly(files, year, wanted)
            except CvmMissingError:
                continue
        return {}


def _monthly(
    files: CvmFiles, year: int, wanted: set[str], vacancies: Mapping[str, list[Vacancy]]
) -> dict[str, FundReport]:
    found: dict[str, FundReport] = {}
    for cnpj, months in _books(files, year, wanted).items():
        now, before = [*vacancies.get(cnpj, []), None, None][:2]
        last = months[-1]
        found[cnpj] = FundReport(
            reference=last.reference,
            book_value=last.book_value,
            net_worth=last.net_worth,
            holders=last.holders,
            vacancy=now,
            vacancy_before=before,
        )
    return found


def _books(files: CvmFiles, year: int, wanted: set[str]) -> dict[str, list[MonthlyBook]]:
    """Os meses do ano de cada fundo, em ordem; num mês reentregue, a maior `Versao`."""
    best: dict[str, dict[date, tuple[int, MonthlyBook]]] = {}
    for row in files.rows(monthly_path(year), f"inf_mensal_fii_complemento_{year}.csv"):
        cnpj = cnpj_of(row.get("CNPJ_Fundo_Classe"))
        day, value = _day(row.get("Data_Referencia")), _number(row.get("Valor_Patrimonial_Cotas"))
        if (
            cnpj not in wanted
            or day is None
            or day.year != year
            or value is None
            or value < _MIN_BOOK_VALUE
        ):
            continue
        version = whole_number(row.get("Versao")) or 0
        months = best.setdefault(cnpj, {})
        if day in months and version < months[day][0]:
            continue
        months[day] = (
            version,
            MonthlyBook(
                reference=day,
                book_value=value,
                net_worth=_number(row.get("Patrimonio_Liquido")),
                holders=whole_number(row.get("Total_Numero_Cotistas")),
            ),
        )
    return {cnpj: [months[day][1] for day in sorted(months)] for cnpj, months in best.items()}


def _quarterly(files: CvmFiles, year: int, wanted: set[str]) -> dict[str, list[Vacancy]]:
    """As vacâncias do ano de cada fundo, por trimestre; num reentregue, a maior `Versao`."""
    path = f"FII/DOC/INF_TRIMESTRAL/DADOS/inf_trimestral_fii_{year}.zip"
    latest: dict[str, dict[date, tuple[int, list[Building]]]] = {}
    for row in files.rows(path, f"inf_trimestral_fii_imovel_{year}.csv"):
        cnpj, day = cnpj_of(row.get("CNPJ_Fundo_Classe")), _day(row.get("Data_Referencia"))
        if (
            cnpj not in wanted
            or day is None
            or day.year != year
            or row.get("Classe") != _READY_TO_RENT
        ):
            continue
        version = whole_number(row.get("Versao")) or 0
        quarters = latest.setdefault(cnpj, {})
        if day not in quarters or version > quarters[day][0]:
            quarters[day] = (version, [])
        elif version < quarters[day][0]:
            continue
        vacancy = _number(row.get("Percentual_Vacancia"))
        quarters[day][1].append(
            Building(
                area=_number(row.get("Area")) or Decimal(0),
                vacancy=vacancy if vacancy is not None and vacancy <= 1 else None,
            )
        )
    return {cnpj: _recent(quarters) for cnpj, quarters in latest.items()}


def _recent(quarters: Mapping[date, tuple[int, list[Building]]]) -> list[Vacancy]:
    """A do trimestre mais novo e a do anterior a ele. Sem a mais nova, nenhuma: a antiga
    pareceria a de agora."""
    days = sorted(quarters, reverse=True)[:2]
    found = [weighted_vacancy(day, quarters[day][1]) for day in days]
    if not found or found[0] is None:
        return []
    near = len(found) > 1 and (days[0] - days[1]).days <= _QUARTER_DAYS
    return [found[0], *([found[1]] if near and found[1] is not None else [])]
