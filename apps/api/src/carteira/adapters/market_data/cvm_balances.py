"""Lucro e patrimônio por ação das empresas pelos balanços da CVM (ADR 0012).

- `fca_cia_aberta_<ano>.zip` (formulário cadastral): código na bolsa → CNPJ.
- `itr_cia_aberta_<ano>.zip` (trimestres) e `dfp_cia_aberta_<ano>.zip` (exercício): lucro (DRE),
  patrimônio (BPP) e quantidade de ações. Balanço consolidado; o individual só para quem não
  entrega o consolidado mais recente ou não separa nele o lucro dos sócios.
  Reentrega: vale a maior `VERSAO`.
- Do ano atual e do anterior; até maio, um ano a mais, porque o balanço do ano que acabou ainda
  não saiu. Arquivo que não existe é pulado; outra falha mantém o índice de ontem.
- Contas em `domain/portfolio/company_report.py`; download, proteções e índice de um dia em
  `cvm_files.py`. Arquivos inteiros: nada da carteira sai.
"""

import re
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext

import httpx

from carteira.adapters.market_data.b3_http import no_cookie_client
from carteira.adapters.market_data.cvm_files import (
    CvmError,
    CvmFiles,
    CvmMissingError,
    DailyIndex,
    cnpj_of,
    whole_number,
)
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.portfolio.company_report import CompanyReport, CompanyYear, share_scale

MAX_BALANCE_BYTES = 200_000_000
_LAST_MONTH_WITHOUT_ANNUAL = 5
_NEAR = (Decimal("0.8"), Decimal("1.25"))
_LIMIT = Decimal(10) ** 15
_MAX_DIGITS = 40
_MAX_YEAR_DAYS = 370
_HISTORY_YEARS = 5
_TICKER = re.compile(r"([A-Z][A-Z0-9]{3})(?:[3-8]|11)")
# No formulário do BTG, o código da unit vem "000000" (conferido em 26/12/2026).
_MISSING_CODES = {"BPAC": "30306294000145"}
_PROFIT = re.compile(
    r"lucro(?: ou |/)preju[ií]zo (?:l[ií]quido )?(?:consolidado )?do per[ií]odo", re.I
)
_OWNERS = re.compile(r"atribu[ií]do a(?:os)? s[oó]cios da empresa controladora", re.I)
_EQUITY = re.compile(r"patrim[oô]nio l[ií]quido(?: consolidado)?", re.I)
_MINORITY = re.compile(r"n[aã]o controladores", re.I)
_PER_SHARE = "3.99"


@dataclass(slots=True)
class _Statement:
    """Um balanço de uma empresa: os valores já em reais."""

    version: int
    # (é deste ano?, início, fim) → lucro
    total: dict[tuple[bool, date, date], Decimal] = field(default_factory=dict)
    owners: dict[tuple[bool, date, date], Decimal] = field(default_factory=dict)
    per_share: dict[date, list[Decimal]] = field(default_factory=dict)  # início → declarados
    equity: Decimal | None = None
    minority: Decimal = Decimal(0)

    def profit(self, period: tuple[bool, date, date]) -> Decimal | None:
        """A parte dos sócios. Zerada com lucro no total, a empresa não preencheu: só vale o
        total se não houver minoritários."""
        owners, total = self.owners.get(period), self.total.get(period)
        if owners:
            return owners
        return total if self.minority == 0 else None

    def longest(self, *, current: bool) -> tuple[bool, date, date] | None:
        """O período acumulado no exercício (o balanço traz também o do trimestre sozinho)."""
        periods = [p for p in self.total if p[0] is current]
        return min(periods, key=lambda p: p[1], default=None)


@dataclass(frozen=True, slots=True)
class _Source:
    """Um arquivo da CVM e as empresas que interessam nele."""

    files: CvmFiles
    kind: str  # itr ou dfp
    year: int
    wanted: set[str]

    def rows(
        self, part: str, keep: Callable[[str], bool] | None = None
    ) -> Iterator[dict[str, str]]:
        path = f"CIA_ABERTA/DOC/{self.kind.upper()}/DADOS/{self.kind}_cia_aberta_{self.year}.zip"
        member = f"{self.kind}_cia_aberta_{part}_{self.year}.csv"
        try:
            yield from self.files.rows(path, member, keep=keep, limit=MAX_BALANCE_BYTES)
        except CvmMissingError:
            return


type _Statements = dict[str, dict[date, _Statement]]  # CNPJ → fim do período → balanço


class CvmBalanceProvider:
    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._client = no_cookie_client(client)
        self._clock = clock
        self._today = today
        self._index = DailyIndex("balances", self._build, clock)
        self._history = DailyIndex("balance history", self._build_history, clock)

    def reports(self) -> Mapping[str, CompanyReport]:
        return self._index.current()

    def histories(self) -> Mapping[str, tuple[CompanyYear, ...]]:
        """Os últimos cinco exercícios; baixados só quando alguém abre um balanço."""
        return self._history.current()

    def _build_history(self) -> dict[str, tuple[CompanyYear, ...]]:
        today = self._today()
        codes = company_codes(CvmFiles(self._client, self._clock), today.year) or company_codes(
            CvmFiles(self._client, self._clock), today.year - 1
        )
        if not codes:
            raise CvmError("formulário cadastral")
        wanted = set(codes.values())
        books: dict[str, _Statements] = {"con": {}, "ind": {}}
        # Até maio, o balanço do ano que acabou pode não ter saído: um arquivo a mais atrás.
        for year in range(today.year - 1, today.year - _HISTORY_YEARS - 2, -1):
            # Um por vez, com prazo próprio: o arquivo sai da memória antes do próximo.
            source = _Source(CvmFiles(self._client, self._clock), "dfp", year, wanted)
            for scope, statements in books.items():
                _read_equity(source, scope, statements)
                _read_profits(source, scope, statements)
        found = {
            code: _years(books["con"].get(cnpj, {}), books["ind"].get(cnpj, {}))
            for code, cnpj in codes.items()
        }
        return {code: years for code, years in found.items() if years}

    def _build(self) -> dict[str, CompanyReport]:
        files = CvmFiles(self._client, self._clock)
        today = self._today()
        codes = company_codes(files, today.year) or company_codes(files, today.year - 1)
        if not codes:
            raise CvmError("formulário cadastral")
        wanted = set(codes.values())
        early = today.month <= _LAST_MONTH_WITHOUT_ANNUAL
        sources = [("itr", today.year), ("dfp", today.year), ("dfp", today.year - 1)]
        if early:
            sources += [("itr", today.year - 1), ("dfp", today.year - 2)]
        shares: dict[tuple[str, date], tuple[int, Decimal]] = {}
        books: dict[str, _Statements] = {"con": {}, "ind": {}}
        for kind, year in sources:
            source = _Source(files, kind, year, wanted)
            _read_shares(source, shares)
            for scope, statements in books.items():
                _read_equity(source, scope, statements)
                _read_profits(source, scope, statements)
        found: dict[str, CompanyReport] = {}
        for code, cnpj in codes.items():
            report = _report(books["con"].get(cnpj, {}), books["ind"].get(cnpj, {}), cnpj, shares)
            if report is not None:
                found[code] = report
        return found


def company_codes(files: CvmFiles, year: int) -> dict[str, str]:
    """Código de 4 letras → CNPJ; o que aparece em duas empresas fica de fora."""
    owners: dict[str, set[str]] = {code: {cnpj} for code, cnpj in _MISSING_CODES.items()}
    member = f"fca_cia_aberta_valor_mobiliario_{year}.csv"
    try:
        for row in files.rows(f"CIA_ABERTA/DOC/FCA/DADOS/fca_cia_aberta_{year}.zip", member):
            found = _TICKER.fullmatch((row.get("Codigo_Negociacao") or "").strip().upper())
            cnpj = cnpj_of(row.get("CNPJ_Companhia"))
            if found and cnpj and row.get("Mercado") == "Bolsa":
                owners.setdefault(found.group(1), set()).add(cnpj)
    except CvmMissingError:
        return {}
    return {code: next(iter(cnpjs)) for code, cnpjs in owners.items() if len(cnpjs) == 1}


def _amount(raw: str | None, scale: str | None = None) -> Decimal | None:
    text = (raw or "").strip()
    if not text or len(text) > _MAX_DIGITS:
        return None
    try:
        value = Decimal(text) * (1000 if scale == "MIL" else 1)
    except InvalidOperation:
        return None
    return value if value.is_finite() and abs(value) < _LIMIT else None


def _day(raw: str | None) -> date | None:
    try:
        return date.fromisoformat(raw or "")
    except ValueError:
        return None


def _statement(
    row: Mapping[str, str], wanted: set[str], statements: _Statements
) -> _Statement | None:
    """O balanço da linha; `None` se não for de uma empresa pedida ou for de versão antiga."""
    cnpj, reference = cnpj_of(row.get("CNPJ_CIA")), _day(row.get("DT_REFER"))
    if cnpj not in wanted or reference is None or row.get("MOEDA") != "REAL":
        return None
    version = whole_number(row.get("VERSAO")) or 0
    known = statements.setdefault(cnpj, {})
    current = known.get(reference)
    if current is None or version > current.version:
        current = known[reference] = _Statement(version)
    return current if version == current.version else None


def _read_equity(source: _Source, scope: str, statements: _Statements) -> None:
    def keep(line: str) -> bool:
        return "nio L" in line or "Controladores" in line

    for row in source.rows(f"BPP_{scope}", keep):
        if not (row.get("ORDEM_EXERC") or "").startswith("Ú"):
            continue
        name = row.get("DS_CONTA") or ""
        minority = _MINORITY.search(name) is not None
        value = _amount(row.get("VL_CONTA"), row.get("ESCALA_MOEDA"))
        if value is None or not (minority or _EQUITY.fullmatch(name.strip())):
            continue
        statement = _statement(row, source.wanted, statements)
        if statement is None:
            continue
        if minority:
            statement.minority = value
        else:
            statement.equity = value


def _read_profits(source: _Source, scope: str, statements: _Statements) -> None:
    def keep(line: str) -> bool:
        return "Lucro" in line or "Atribu" in line or f";{_PER_SHARE}" in line

    for row in source.rows(f"DRE_{scope}", keep):
        start, end = _day(row.get("DT_INI_EXERC")), _day(row.get("DT_FIM_EXERC"))
        if start is None or end is None or not 0 < (end - start).days <= _MAX_YEAR_DAYS:
            continue
        name, account = (row.get("DS_CONTA") or "").strip(), row.get("CD_CONTA") or ""
        period = ((row.get("ORDEM_EXERC") or "").startswith("Ú"), start, end)
        if account.startswith(_PER_SHARE):
            declared = _amount(row.get("VL_CONTA"))
            statement = (
                _statement(row, source.wanted, statements) if declared and period[0] else None
            )
            if statement is not None and declared is not None:
                statement.per_share.setdefault(start, []).append(declared)
            continue
        owners = _OWNERS.fullmatch(name) is not None
        value = _amount(row.get("VL_CONTA"), row.get("ESCALA_MOEDA"))
        if value is None or not (owners or _PROFIT.fullmatch(name)):
            continue
        statement = _statement(row, source.wanted, statements)
        if statement is None:
            continue
        # Bancos repetem as linhas numa conta anterior, zeradas: vale a que tem valor.
        target = statement.owners if owners else statement.total
        if value or period not in target:
            target[period] = value


def _read_shares(source: _Source, shares: dict[tuple[str, date], tuple[int, Decimal]]) -> None:
    """Ações emitidas menos as em tesouraria, como a empresa declarou (unidades ou milhares)."""
    for row in source.rows("composicao_capital"):
        cnpj, reference = cnpj_of(row.get("CNPJ_CIA")), _day(row.get("DT_REFER"))
        issued = _amount(row.get("QT_ACAO_TOTAL_CAP_INTEGR"))
        if cnpj not in source.wanted or reference is None or issued is None:
            continue
        kept = _amount(row.get("QT_ACAO_TOTAL_TESOURO")) or Decimal(0)
        version = whole_number(row.get("VERSAO")) or 0
        key = (cnpj, reference)
        if key not in shares or version >= shares[key][0]:
            shares[key] = (version, issued - kept)


def _years(
    whole: Mapping[date, _Statement], alone: Mapping[date, _Statement]
) -> tuple[CompanyYear, ...]:
    """Cada exercício de 12 meses, pelo consolidado e, sem ele, pelo individual."""
    found: dict[int, CompanyYear] = {}
    for reference in sorted({*whole, *alone}):
        for statement in (whole.get(reference), alone.get(reference)):
            period = statement.longest(current=True) if statement else None
            if statement is None or period is None:
                continue
            if (period[2] - period[1]).days < _MAX_YEAR_DAYS - 10:
                continue
            profit = statement.profit(period)
            equity = statement.equity
            if profit is None or equity is None:
                continue
            found[reference.year] = CompanyYear(reference.year, equity - statement.minority, profit)
            break
    return tuple(found[year] for year in sorted(found))[-_HISTORY_YEARS:]


type _Shares = Mapping[tuple[str, date], tuple[int, Decimal]]


def _report(
    whole: Mapping[date, _Statement],
    alone: Mapping[date, _Statement],
    cnpj: str,
    shares: _Shares,
) -> CompanyReport | None:
    """Pelo consolidado; pelo individual quando ele é o mais novo ou o outro não diz o lucro dos
    sócios (o da empresa sozinha já traz a parte dela nas controladas)."""
    reference = max((*whole, *alone), default=None)
    if reference is None or (cnpj, reference) not in shares:
        return None
    count = shares[cnpj, reference][1]
    scale = _scale((whole, alone), cnpj, count, shares)
    if scale is None:
        return None
    for statements in (whole, alone):
        latest = statements.get(reference)
        period = latest.longest(current=True) if latest else None
        current = latest.profit(period) if latest and period else None
        if latest is None or period is None or current is None or latest.equity is None:
            continue
        twelve = _twelve_months(statements, latest, period, current)
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            total = count * scale
            return CompanyReport(
                reference=reference,
                book_value=(latest.equity - latest.minority) / total,
                profit=None if twelve is None else twelve / total,
            )
    return None


def _scale(
    scopes: tuple[Mapping[date, _Statement], ...], cnpj: str, count: Decimal, shares: _Shares
) -> Decimal | None:
    """Pelo balanço mais novo que traz um lucro por ação que confere. Num mais antigo, a
    quantidade precisa ser parecida com a de agora: senão a empresa pode ter mudado a unidade."""
    for reference in sorted({day for scope in scopes for day in scope}, reverse=True):
        known = shares.get((cnpj, reference))
        if known is None or known[1] <= 0 or not _NEAR[0] <= count / known[1] <= _NEAR[1]:
            continue
        for scope in scopes:
            statement = scope.get(reference)
            period = statement.longest(current=True) if statement else None
            profit = statement.profit(period) if statement and period else None
            if statement is None or period is None or profit is None:
                continue
            scale = share_scale(profit, known[1], statement.per_share.get(period[1], []))
            if scale is not None:
                return scale
    return None


def _twelve_months(
    statements: Mapping[date, _Statement],
    latest: _Statement,
    period: tuple[bool, date, date],
    current: Decimal,
) -> Decimal | None:
    """`None` quando falta o exercício anterior ou o mesmo período dele."""
    _, start, end = period
    if (end - start).days >= _MAX_YEAR_DAYS - 10:
        return current
    annual = statements.get(start - timedelta(days=1))
    before = latest.longest(current=False)
    if annual is None or before is None or abs((start - before[1]).days - 365) > 1:
        return None
    if abs((before[2] - before[1]).days - (end - start).days) > 1:
        return None
    whole_year = annual.longest(current=True)
    same_months = latest.profit(before)
    if whole_year is None or same_months is None:
        return None
    if (whole_year[2] - whole_year[1]).days < _MAX_YEAR_DAYS - 10:
        return None
    last = annual.profit(whole_year)
    return None if last is None else last + current - same_months
