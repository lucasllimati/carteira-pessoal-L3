"""Central da Administração: a versão pela pasta do git e o teste das fontes."""

from pathlib import Path

import httpx

from carteira.adapters.watched_http import WatchedTransport
from carteira.application.server_monitor import SOURCES, check_sources, revision
from carteira.core.telemetry import Telemetry

OLD, NEW = "a" * 40, "b" * 40


def _log(folder: Path, text: str) -> Path:
    log = folder / ".git" / "logs" / "HEAD"
    log.parent.mkdir(parents=True)
    log.write_text(text, encoding="utf-8")
    inside = folder / "apps" / "api"
    inside.mkdir(parents=True)
    return inside


def test_the_revision_has_the_commit_and_the_time_without_the_person(tmp_path: Path) -> None:
    line = f"{OLD} {NEW} Ana Silva <ana@example.com> 1798459200 -0300\tpull: Fast-forward\n"
    found = revision(_log(tmp_path, line))
    assert found is not None
    assert (found.commit, int(found.updated_at.timestamp())) == ("b" * 8, 1798459200)
    assert "ana" not in repr(found).lower()


def test_without_a_readable_history_there_is_no_revision(tmp_path: Path) -> None:
    assert revision(_log(tmp_path, "outra coisa\n")) is None


def test_each_source_is_asked_once_and_one_down_does_not_hide_the_others() -> None:
    seen = Telemetry()

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.bcb.gov.br":
            raise httpx.ConnectError("fora do ar")
        return httpx.Response(302)

    def client() -> httpx.Client:
        return httpx.Client(transport=WatchedTransport(httpx.MockTransport(answer), telemetry=seen))

    check_sources(client)
    found = {s.host: (s.ok, s.failed) for s in seen.snapshot().sources}
    assert len(found) == len(SOURCES)
    assert found.pop("api.bcb.gov.br") == (0, 1)
    assert set(found.values()) == {(1, 0)}
