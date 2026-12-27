"""O que a Administração mostra do funcionamento da API (ADR 0050): só na memória do processo.

Guarda **modelos** de rota (`/trades/{trade_id}`), nunca o endereço pedido, a consulta, a
pessoa, o IP nem a mensagem de um erro: só o tipo dele. Das fontes externas, só o servidor.
Fechar o app zera tudo. Com vários processos, cada um tem os seus números.
"""

from collections import Counter, OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic

UNKNOWN_ROUTE = "(endereço que não existe)"
_SAMPLES = 200  # tempos guardados por rota, para o percentil
_MAX_ROUTES = 1000
_MAX_SOURCES = 100
_MAX_ERRORS = 50
_HOURS = 24
_SERVER_ERROR = 500
_CLIENT_ERROR = 400


@dataclass(slots=True)
class RouteStats:
    method: str
    route: str
    count: int = 0
    refused: int = 0  # 4xx
    failed: int = 0  # 5xx
    slowest_ms: float = 0
    last_at: datetime | None = None
    samples: deque[float] = field(default_factory=lambda: deque(maxlen=_SAMPLES))

    def percentile(self, share: float) -> float:
        ordered = sorted(self.samples)
        return ordered[min(int(len(ordered) * share), len(ordered) - 1)] if ordered else 0


@dataclass(frozen=True, slots=True)
class ErrorEvent:
    at: datetime
    method: str
    route: str
    status: int
    kind: str | None  # o tipo da exceção, nunca a mensagem


@dataclass(slots=True)
class SourceStats:
    host: str
    ok: int = 0
    failed: int = 0
    total_ms: float = 0
    last_ok_at: datetime | None = None
    last_failure_at: datetime | None = None
    last_failure: str | None = None  # o status ou o tipo do erro


@dataclass(frozen=True, slots=True)
class HourCount:
    start: datetime
    count: int
    failed: int


@dataclass(slots=True)
class JobStats:
    name: str
    every_seconds: float
    running: bool = False
    last_started_at: datetime | None = None
    last_finished_at: datetime | None = None
    failed_with: str | None = None


@dataclass(frozen=True, slots=True)
class Snapshot:
    started_at: datetime
    routes: list[RouteStats]
    errors: list[ErrorEvent]  # do mais novo ao mais antigo
    hours: list[HourCount]  # as últimas 24, da mais antiga à atual
    sources: list[SourceStats]
    jobs: list[JobStats]


class Telemetry:
    def __init__(self, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._now = now
        self._lock = Lock()
        self._started_at = now()
        self._routes: OrderedDict[tuple[str, str], RouteStats] = OrderedDict()
        self._errors: deque[ErrorEvent] = deque(maxlen=_MAX_ERRORS)
        self._hours: Counter[datetime] = Counter()
        self._failed_hours: Counter[datetime] = Counter()
        self._sources: OrderedDict[str, SourceStats] = OrderedDict()
        self._jobs: dict[str, JobStats] = {}

    def request(
        self, method: str, route: str, status: int, elapsed_ms: float, kind: str | None = None
    ) -> None:
        now = self._now()
        hour = now.replace(minute=0, second=0, microsecond=0)
        with self._lock:
            stats = self._routes.setdefault((method, route), RouteStats(method, route))
            self._routes.move_to_end((method, route))
            if len(self._routes) > _MAX_ROUTES:
                self._routes.popitem(last=False)
            stats.count += 1
            stats.last_at = now
            stats.slowest_ms = max(stats.slowest_ms, elapsed_ms)
            stats.samples.append(elapsed_ms)
            self._hours[hour] += 1
            if status >= _SERVER_ERROR:
                stats.failed += 1
                self._failed_hours[hour] += 1
                self._errors.appendleft(ErrorEvent(now, method, route, status, kind))
            elif status >= _CLIENT_ERROR:
                stats.refused += 1
            oldest = hour - timedelta(hours=_HOURS - 1)
            for counter in (self._hours, self._failed_hours):
                for old in [h for h in counter if h < oldest]:
                    del counter[old]

    def source(self, host: str, elapsed_ms: float, failure: str | None) -> None:
        now = self._now()
        with self._lock:
            stats = self._sources.setdefault(host, SourceStats(host))
            self._sources.move_to_end(host)
            if len(self._sources) > _MAX_SOURCES:
                self._sources.popitem(last=False)
            stats.total_ms += elapsed_ms
            if failure is None:
                stats.ok += 1
                stats.last_ok_at = now
            else:
                stats.failed += 1
                stats.last_failure_at = now
                stats.last_failure = failure

    def job_known(self, name: str, every_seconds: float) -> None:
        with self._lock:
            self._jobs[name] = JobStats(name, every_seconds)

    def run_job(self, name: str, job: Callable[[], object]) -> None:
        """Roda a tarefa anotando começo, fim e o tipo da falha, que sobe para quem chamou."""
        with self._lock:
            stats = self._jobs.setdefault(name, JobStats(name, 0))
            stats.running = True
            stats.last_started_at = self._now()
        failed_with: str | None = None
        try:
            job()
        except Exception as exc:
            failed_with = type(exc).__name__
            raise
        finally:
            with self._lock:
                stats.running = False
                stats.last_finished_at = self._now()
                stats.failed_with = failed_with

    def snapshot(self) -> Snapshot:
        hour = self._now().replace(minute=0, second=0, microsecond=0)
        with self._lock:
            return Snapshot(
                started_at=self._started_at,
                routes=[replace(r, samples=r.samples.copy()) for r in self._routes.values()],
                errors=list(self._errors),
                hours=[
                    HourCount(start, self._hours[start], self._failed_hours[start])
                    for start in (hour - timedelta(hours=n) for n in reversed(range(_HOURS)))
                ],
                sources=[replace(s) for s in self._sources.values()],
                jobs=[replace(j) for j in self._jobs.values()],
            )


TELEMETRY = Telemetry()


def elapsed_ms(since: float) -> float:
    return (monotonic() - since) * 1000
