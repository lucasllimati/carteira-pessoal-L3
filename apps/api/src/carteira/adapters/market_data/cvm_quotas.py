"""Cota diária dos fundos pelo informe diário da CVM (ideia K5; ADR 0012 e 0020).

- `FI/DOC/INF_DIARIO/DADOS/inf_diario_fi_<aaaamm>.zip` → CSV do mês, uns 10 MB zipados e 45 MB
  abertos, lido em streaming. Baixado **inteiro**: o CNPJ e as cotas da pessoa não saem.
- Vale a cota mais recente de cada CNPJ. No começo do mês, ou sem o arquivo do mês ainda, o mês
  anterior completa os fundos que não informaram.
- Fundo com subclasses tem uma cota para cada: vale a linha da classe (sem subclasse). Só com
  subclasses, e mais de uma, não dá para saber qual é a da pessoa: fica sem cota.
- Proteções e índice de um dia: `cvm_files.py`.
"""

import time
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import httpx

from carteira.adapters.market_data.b3_http import no_cookie_client
from carteira.adapters.market_data.cvm_files import (
    CvmFiles,
    CvmMissingError,
    DailyIndex,
    cnpj_of,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.portfolio.fund_quota import FundQuota

MAX_QUOTA = Decimal(1_000_000_000_000)
_MAX_TEXT = 40
_EARLY_DAYS = 10  # até este dia, muitos fundos ainda não informaram o mês


def _quota(row: Mapping[str, str], today: date) -> FundQuota | None:
    text = row.get("VL_QUOTA") or ""
    if len(text) > _MAX_TEXT:
        return None
    try:
        day, value = date.fromisoformat(row.get("DT_COMPTC") or ""), Decimal(text)
    except (ValueError, InvalidOperation):
        return None
    if day > today or not value.is_finite() or not 0 < value < MAX_QUOTA:
        return None
    return FundQuota(day, value)


def latest_quotas(rows: Iterable[Mapping[str, str]], today: date) -> dict[str, FundQuota]:
    """CNPJ → a cota mais recente, sem adivinhar a subclasse."""
    found: dict[str, dict[str, FundQuota]] = {}
    for row in rows:
        cnpj, quota = cnpj_of(row.get("CNPJ_FUNDO_CLASSE")), _quota(row, today)
        if not cnpj or quota is None:
            continue
        classes = found.setdefault(cnpj, {})
        name = (row.get("ID_SUBCLASSE") or "").strip()
        if name not in classes or quota.base_date >= classes[name].base_date:
            classes[name] = quota
    return {
        cnpj: classes[""] if "" in classes else next(iter(classes.values()))
        for cnpj, classes in found.items()
        if "" in classes or len(classes) == 1
    }


class CvmQuotaProvider:
    """Porta `FundQuotaProvider`."""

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
        self._index = DailyIndex("fund quotas", self._build, clock)

    def quotas(self) -> Mapping[str, FundQuota]:
        return self._index.current()

    def _build(self) -> dict[str, FundQuota]:
        files, today = CvmFiles(self._client, self._clock), self._today()
        month = YearMonth.from_date(today)
        try:
            current = self._month(files, month, today)
        except CvmMissingError:
            current = {}
        if current and today.day > _EARLY_DAYS:
            return current
        try:
            return self._month(files, month.shift(-1), today) | current
        except CvmMissingError:
            return current

    @staticmethod
    def _month(files: CvmFiles, month: YearMonth, today: date) -> dict[str, FundQuota]:
        name = f"inf_diario_fi_{month.year}{month.month:02d}"
        path = f"FI/DOC/INF_DIARIO/DADOS/{name}.zip"
        return latest_quotas(files.rows(path, f"{name}.csv"), today)
