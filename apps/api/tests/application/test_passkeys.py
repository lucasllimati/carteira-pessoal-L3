"""Casos de uso das passkeys sem banco: repositório em memória e autenticador de mentira.

Os testes de rota (`tests/api/test_passkeys.py`) cobrem o mesmo com o PostgreSQL; estes
rodam sem Docker e travam a lógica de desafio, contador e credencial alheia.
"""

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from carteira.adapters.persistence.models import PasskeyRow
from carteira.adapters.persistence.passkeys import TakenChallenge
from carteira.application import passkeys as cases
from soft_passkey import ORIGIN, RP_ID, SoftKey

NOW = datetime(2026, 12, 9, 13, 0, tzinfo=UTC)
RP = cases.RelyingParty(rp_id=RP_ID, name="Carteira", origins=[ORIGIN])
ANA = uuid.UUID(int=1)
BIA = uuid.UUID(int=2)


@dataclass
class _Challenge:
    purpose: str
    user_id: uuid.UUID | None
    challenge: bytes
    expires_at: datetime


@dataclass
class FakeRepo:
    rows: list[PasskeyRow] = field(default_factory=list)
    challenges: dict[str, _Challenge] = field(default_factory=dict)

    def list_for(self, user_id: uuid.UUID) -> Sequence[PasskeyRow]:
        return [r for r in self.rows if r.user_id == user_id]

    def count_for(self, user_id: uuid.UUID) -> int:
        return len(self.list_for(user_id))

    def get(self, user_id: uuid.UUID, passkey_id: uuid.UUID) -> PasskeyRow | None:
        return next((r for r in self.list_for(user_id) if r.id == passkey_id), None)

    def by_credential_id(self, credential_id: bytes) -> PasskeyRow | None:
        return next((r for r in self.rows if r.credential_id == credential_id), None)

    def add(self, user_id: uuid.UUID, **values: Any) -> PasskeyRow | None:
        if self.by_credential_id(values["credential_id"]) is not None:
            return None
        row = PasskeyRow(id=uuid.uuid4(), user_id=user_id, last_used_at=None, **values)
        self.rows.append(row)
        return row

    def rename(self, user_id: uuid.UUID, passkey_id: uuid.UUID, name: str) -> bool:
        row = self.get(user_id, passkey_id)
        if row is not None:
            row.name = name
        return row is not None

    def remove(self, user_id: uuid.UUID, passkey_id: uuid.UUID) -> bool:
        row = self.get(user_id, passkey_id)
        if row is not None:
            self.rows.remove(row)
        return row is not None

    def record_use(
        self, passkey_id: uuid.UUID, *, seen: int, new_count: int, backed_up: bool, at: datetime
    ) -> bool:
        row = next(r for r in self.rows if r.id == passkey_id)
        if row.sign_count != seen:
            return False
        row.sign_count, row.backed_up, row.last_used_at = new_count, backed_up, at
        return True

    def add_challenge(self, token_hash: str, **values: Any) -> None:
        self.challenges[token_hash] = _Challenge(**values)

    def take_challenge(self, token_hash: str, *, purpose: str, now: datetime) -> Any:
        found = self.challenges.pop(token_hash, None)
        if found is None or found.purpose != purpose or found.expires_at <= now:
            return None
        return TakenChallenge(found.challenge, found.user_id)

    def remove_expired_challenges(self, now: datetime) -> int:
        return 0


class FakeSessions:
    def __init__(self) -> None:
        self.opened: list[uuid.UUID] = []

    def remove_expired(self, now: datetime) -> int:
        return 0

    def add(self, user_id: uuid.UUID, token_hash: str, expires_at: datetime) -> None:
        self.opened.append(user_id)


class FakeAudit:
    def __init__(self) -> None:
        self.events: list[tuple[uuid.UUID, str]] = []

    def record(self, user_id: uuid.UUID, action: str, detail: str) -> None:
        self.events.append((user_id, action))


def _options(json_text: str) -> dict[str, Any]:

    return {"publicKey": json.loads(json_text)}


def register(repo: Any, key: SoftKey, user_id: uuid.UUID = ANA) -> PasskeyRow:
    ceremony = cases.start_registration(repo, RP, user_id=user_id, email="a@example.com", now=NOW)
    return cases.finish_registration(
        repo,
        RP,
        user_id=user_id,
        token=ceremony.token,
        credential=key.create(_options(ceremony.options_json)),
        name="Celular",
        now=NOW,
    )


def login(repo: Any, sessions: Any, audit: Any, key: SoftKey, **kwargs: Any) -> cases.LoginResult:
    ceremony = cases.start_login(repo, RP, now=NOW)
    return cases.finish_login(
        repo,
        sessions,
        audit,
        RP,
        token=ceremony.token,
        credential=key.get(_options(ceremony.options_json), **kwargs),
        now=NOW,
    )


def test_register_then_log_in_opens_a_session_for_the_owner() -> None:
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    key = SoftKey()

    row = register(repo, key)
    result = login(repo, sessions, audit, key)

    assert row.user_id == ANA
    assert result.user_id == ANA
    assert sessions.opened == [ANA]
    assert (ANA, "passkey.login") in audit.events
    assert repo.rows[0].sign_count == 1


def test_the_challenge_is_single_use() -> None:
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    key = SoftKey()
    register(repo, key)
    ceremony = cases.start_login(repo, RP, now=NOW)
    options = _options(ceremony.options_json)
    cases.finish_login(
        repo, sessions, audit, RP, token=ceremony.token, credential=key.get(options), now=NOW
    )

    with pytest.raises(cases.InvalidPasskeyError):
        cases.finish_login(
            repo, sessions, audit, RP, token=ceremony.token, credential=key.get(options), now=NOW
        )


def test_an_expired_challenge_is_refused() -> None:
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    key = SoftKey()
    register(repo, key)
    ceremony = cases.start_login(repo, RP, now=NOW)
    late = NOW + cases.CHALLENGE_TTL + timedelta(seconds=1)

    with pytest.raises(cases.InvalidPasskeyError):
        cases.finish_login(
            repo,
            sessions,
            audit,
            RP,
            token=ceremony.token,
            credential=key.get(_options(ceremony.options_json)),
            now=late,
        )


def test_a_login_challenge_cannot_register_and_vice_versa() -> None:
    repo = FakeRepo()
    ceremony = cases.start_login(repo, RP, now=NOW)

    with pytest.raises(cases.InvalidPasskeyError):
        cases.finish_registration(
            repo,
            RP,
            user_id=ANA,
            token=ceremony.token,
            credential=SoftKey().create(_user()),
            name="x",
            now=NOW,
        )


def _user() -> dict[str, Any]:
    return {"publicKey": {"challenge": "AA", "user": {"id": "AA"}}}


def test_a_registration_challenge_of_someone_else_is_refused() -> None:
    repo = FakeRepo()
    ceremony = cases.start_registration(repo, RP, user_id=ANA, email="a@example.com", now=NOW)

    with pytest.raises(cases.InvalidPasskeyError):
        cases.finish_registration(
            repo,
            RP,
            user_id=BIA,
            token=ceremony.token,
            credential=SoftKey().create(_options(ceremony.options_json)),
            name="Celular",
            now=NOW,
        )
    assert repo.rows == []


def test_the_same_credential_cannot_belong_to_two_people() -> None:
    repo = FakeRepo()
    key = SoftKey()
    register(repo, key, ANA)

    with pytest.raises(cases.InvalidPasskeyError):
        register(repo, key, BIA)
    assert [r.user_id for r in repo.rows] == [ANA]


def test_a_user_handle_of_someone_else_is_refused_and_audited() -> None:
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    key = SoftKey()
    register(repo, key, ANA)

    with pytest.raises(cases.InvalidPasskeyError):
        login(repo, sessions, audit, key, user_handle=BIA.bytes)
    assert sessions.opened == []
    assert (ANA, "passkey.refused") in audit.events


def test_a_sign_count_that_does_not_grow_is_refused_and_audited() -> None:
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    key = SoftKey()
    register(repo, key)
    login(repo, sessions, audit, key)

    with pytest.raises(cases.InvalidPasskeyError):
        login(repo, sessions, audit, key, count=1)
    assert (ANA, "passkey.cloned") in audit.events
    assert sessions.opened == [ANA]


def test_a_counter_that_stays_at_zero_is_accepted() -> None:
    """Passkeys sincronizadas (Apple, Google) mandam sempre 0: não é sinal de cópia."""
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    key = SoftKey()
    register(repo, key)

    login(repo, sessions, audit, key, count=0)
    login(repo, sessions, audit, key, count=0)

    assert sessions.opened == [ANA, ANA]


def test_user_verification_and_origin_are_required() -> None:
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    key = SoftKey()
    register(repo, key)

    with pytest.raises(cases.InvalidPasskeyError):
        login(repo, sessions, audit, key, verified=False)
    with pytest.raises(cases.InvalidPasskeyError):
        login(repo, sessions, audit, key, origin="https://outro-site.example")
    assert sessions.opened == []


def test_unknown_credential_and_garbage_are_refused() -> None:
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()

    with pytest.raises(cases.InvalidPasskeyError):
        login(repo, sessions, audit, SoftKey())
    ceremony = cases.start_login(repo, RP, now=NOW)
    with pytest.raises(cases.InvalidPasskeyError):
        cases.finish_login(
            repo, sessions, audit, RP, token=ceremony.token, credential={"id": 1}, now=NOW
        )


def test_registration_options_exclude_what_is_already_registered() -> None:
    repo = FakeRepo()
    key = SoftKey()
    register(repo, key)

    ceremony = cases.start_registration(repo, RP, user_id=ANA, email="a@example.com", now=NOW)
    options = _options(ceremony.options_json)["publicKey"]

    assert len(options["excludeCredentials"]) == 1
    assert options["authenticatorSelection"]["userVerification"] == "required"
    assert options["user"]["id"] != ""


def test_limit_of_passkeys() -> None:
    repo = FakeRepo()
    for _ in range(cases.MAX_PASSKEYS):
        register(repo, SoftKey())

    with pytest.raises(cases.PasskeyLimitError):
        cases.start_registration(repo, RP, user_id=ANA, email="a@example.com", now=NOW)


@pytest.mark.parametrize("name", ["", "   ", "x" * 61, "cartão 1234 5678 9012"])
def test_bad_names_are_refused(name: str) -> None:
    with pytest.raises(cases.InvalidPasskeyNameError):
        cases.clean_name(name)


def test_rename_and_remove_only_the_own() -> None:
    repo = FakeRepo()
    row = register(repo, SoftKey(), ANA)

    with pytest.raises(cases.PasskeyNotFoundError):
        cases.rename(repo, BIA, row.id, "Meu")
    with pytest.raises(cases.PasskeyNotFoundError):
        cases.remove(repo, BIA, row.id)
    cases.rename(repo, ANA, row.id, " Notebook ")
    assert row.name == "Notebook"
    assert cases.remove(repo, ANA, row.id) == "Notebook"
    assert repo.rows == []


def test_a_login_without_user_handle_is_refused() -> None:
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    key = SoftKey()
    register(repo, key)
    ceremony = cases.start_login(repo, RP, now=NOW)
    credential = key.get(_options(ceremony.options_json))
    credential["response"]["userHandle"] = None

    with pytest.raises(cases.InvalidPasskeyError):
        cases.finish_login(
            repo, sessions, audit, RP, token=ceremony.token, credential=credential, now=NOW
        )
    assert sessions.opened == []


def test_a_forged_signature_does_not_write_to_the_owner_activity() -> None:
    """Quem só sabe o id da credencial não grava eventos na atividade da dona."""
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    key = SoftKey()
    register(repo, key)
    impostor = SoftKey()
    impostor.credential_id = key.credential_id
    impostor.user_handle = key.user_handle

    with pytest.raises(cases.InvalidPasskeyError):
        login(repo, sessions, audit, impostor, user_handle=BIA.bytes)
    assert audit.events == []


def test_an_oversized_credential_id_is_refused() -> None:
    repo, sessions, audit = FakeRepo(), FakeSessions(), FakeAudit()
    big = SoftKey()
    big.credential_id = bytes(cases.MAX_CREDENTIAL_ID + 1)

    with pytest.raises(cases.InvalidPasskeyError):
        register(repo, big)
    with pytest.raises(cases.InvalidPasskeyError):
        login(repo, sessions, audit, big)
    assert repo.rows == []
