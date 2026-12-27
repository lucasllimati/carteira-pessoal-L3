"""Troca da chave mestra (`admin rotate-master-key`): DEKs e campos cifrados de novo, numa
transação, idempotente; os HMACs ficam com a chave dos HMACs. Dados sintéticos."""

import base64
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine, LargeBinary, select
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.key_rotation import SEALED_COLUMNS
from carteira.adapters.persistence.models import (
    Base,
    FinanceAccountRow,
    FinanceAttachmentRow,
    FinanceCategoryRow,
    FinanceForecastRow,
    FinanceRecurringRow,
    FinanceRuleRow,
    FinanceTransactionRow,
    FinanceWarrantyRow,
    PhoneNoticeRow,
    UserRow,
    UserTotpRow,
)
from carteira.adapters.persistence.repositories import AuditRepository, UserRepository
from carteira.adapters.persistence.trash import TrashRepository, load
from carteira.admin import check_hash_key, main, rotate_keys
from carteira.application.finance.attachments import CONTENT
from carteira.application.finance.context import DESCRIPTION, LAST4, NOTE, PATTERN, Finance
from carteira.application.finance.forecasts import NAME
from carteira.application.finance.recurring import DESCRIPTION as RECURRING
from carteira.application.finance.transactions import delete_transaction
from carteira.application.finance.warranties import CONTENT as WARRANTY_FILE
from carteira.application.finance.warranties import NAME as WARRANTY_NAME
from carteira.application.key_rotation import KeyRotationError
from carteira.application.phone_notices import DETAIL
from carteira.core.config import Settings
from carteira.core.crypto import DecryptionError, FieldCipher, Keys, new_wrapped_data_key

RECEIPT = b"\x89PNG\r\n\x1a\n\xff\x00"  # binário que não é UTF-8
OLD = base64.b64encode(b"o" * 32).decode()
NEW = base64.b64encode(b"n" * 32).decode()
THIRD = base64.b64encode(b"t" * 32).decode()


def _settings(master: str, *, hash_key: str = OLD) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]  # parâmetro do pydantic-settings
        app_master_key=SecretStr(master),
        app_hash_key=SecretStr(hash_key),
    )


def _finance(session: Session, user_id: uuid.UUID, master: str) -> Finance:
    users = UserRepository(session)
    return Finance(
        FinanceRepository(session),
        users,
        AuditRepository(session),
        Keys(master=master, hashing=OLD),
        user_id,
    )


def _person(factory: sessionmaker[Session], email: str) -> uuid.UUID:
    """Pessoa com todos os campos cifrados preenchidos, pela chave antiga."""
    with factory.begin() as session:
        user = UserRepository(session).add(email, "hash-qualquer")
        assert user is not None
        fin = _finance(session, user.id, OLD)
        cipher = FieldCipher.for_user(
            OLD,
            UserRepository(session).ensure_data_key(
                user.id, new_wrapped_data_key(OLD, owner=str(user.id))
            ),
            owner=str(user.id),
        )
        session.add(
            UserTotpRow(
                user_id=user.id,
                secret=cipher.encrypt("JBSWY3DPEHPK3PXP", context=f"user_totp.secret:{user.id}"),
            )
        )
        account = FinanceAccountRow(
            user_id=user.id,
            name="Conta",
            institution="banco",
            kind="checking",
            currency="BRL",
            opening_date=date(2026, 1, 1),
            number_last4=fin.seal(LAST4, "1234"),
        )
        category = FinanceCategoryRow(user_id=user.id, kind="expense", name="Casa")
        session.add_all([account, category])
        session.flush()
        txs = [
            FinanceTransactionRow(
                user_id=user.id,
                account_id=account.id,
                posted_on=date(2026, 2, i + 1),
                amount=Decimal("-10.00"),
                description=fin.seal(DESCRIPTION, f"PIX Fulano {i}"),
                note=fin.seal(NOTE, "obs") if i == 0 else None,
                origin="manual",
                dedupe_key=f"k{i}",
            )
            for i in range(3)
        ]
        session.add_all(txs)
        session.flush()
        session.add(
            FinanceAttachmentRow(
                user_id=user.id,
                transaction_id=txs[0].id,
                kind="png",
                size_bytes=len(RECEIPT),
                content=fin.seal_bytes(CONTENT, RECEIPT),
            )
        )
        session.add(
            FinanceForecastRow(
                user_id=user.id,
                category_id=category.id,
                name=fin.seal(NAME, "escola"),
                amount=Decimal("100.00"),
                start_month=date(2026, 3, 1),
            )
        )
        session.add(
            FinanceRuleRow(
                user_id=user.id, pattern=fin.seal(PATTERN, "mercado"), category_id=category.id
            )
        )
        session.add(
            FinanceRecurringRow(
                user_id=user.id,
                account_id=account.id,
                description=fin.seal(RECURRING, "Aluguel apto 12"),
                amount=Decimal("-1500.00"),
                day_of_month=5,
                every_months=1,
                start_month=date(2026, 3, 1),
            )
        )
        session.add(
            FinanceWarrantyRow(
                user_id=user.id,
                name=fin.seal(WARRANTY_NAME, "Geladeira"),
                bought_on=date(2026, 1, 1),
                ends_on=date(2027, 1, 1),
                kind="png",
                size_bytes=len(RECEIPT),
                content=fin.seal_bytes(WARRANTY_FILE, RECEIPT),
            )
        )
        # Chave primária composta (pessoa e aviso): cada linha é da sua pessoa.
        session.add(
            PhoneNoticeRow(
                user_id=user.id,
                key="aviso",
                title="Hora de cobrar",
                url="/financas",
                sent_at=datetime(2026, 12, 1, tzinfo=UTC),
                detail=fin.seal(DETAIL, "Bia te deve"),
            )
        )
        return user.id


def _plain(factory: sessionmaker[Session], user_id: uuid.UUID, master: str) -> dict[str, object]:
    with factory.begin() as session:
        fin = _finance(session, user_id, master)
        wrapped = session.scalar(select(UserRow.data_key).where(UserRow.id == user_id))
        assert wrapped is not None
        cipher = FieldCipher.for_user(master, wrapped, owner=str(user_id))
        totp = session.scalar(select(UserTotpRow.secret).where(UserTotpRow.user_id == user_id))
        assert totp is not None
        txs = session.scalars(
            select(FinanceTransactionRow)
            .where(FinanceTransactionRow.user_id == user_id)
            .order_by(FinanceTransactionRow.posted_on)
        ).all()
        account = session.scalars(
            select(FinanceAccountRow).where(FinanceAccountRow.user_id == user_id)
        ).one()
        forecast = session.scalars(
            select(FinanceForecastRow).where(FinanceForecastRow.user_id == user_id)
        ).one()
        rule = session.scalars(
            select(FinanceRuleRow).where(FinanceRuleRow.user_id == user_id)
        ).one()
        recurring = session.scalars(
            select(FinanceRecurringRow).where(FinanceRecurringRow.user_id == user_id)
        ).one()
        assert account.number_last4 is not None
        receipt = session.scalar(
            select(FinanceAttachmentRow.content).where(FinanceAttachmentRow.user_id == user_id)
        )
        assert receipt is not None
        warranty = session.scalars(
            select(FinanceWarrantyRow).where(FinanceWarrantyRow.user_id == user_id)
        ).one()
        assert warranty.content is not None
        notice = session.scalar(
            select(PhoneNoticeRow.detail).where(PhoneNoticeRow.user_id == user_id)
        )
        assert notice is not None
        return {
            "notice": fin.open(DETAIL, notice),
            "warranty": fin.open(WARRANTY_NAME, warranty.name),
            "warranty_file": fin.open_bytes(WARRANTY_FILE, warranty.content),
            "receipt": fin.open_bytes(CONTENT, receipt),
            "totp": cipher.decrypt(totp, context=f"user_totp.secret:{user_id}"),
            "descriptions": [fin.open(DESCRIPTION, tx.description) for tx in txs],
            "notes": [fin.open(NOTE, tx.note) if tx.note else None for tx in txs],
            "last4": fin.open(LAST4, account.number_last4),
            "forecast": fin.open(NAME, forecast.name),
            "rule": fin.open(PATTERN, rule.pattern),
            "recurring": fin.open(RECURRING, recurring.description),
        }


EXPECTED = {
    "notice": "Bia te deve",
    "warranty": "Geladeira",
    "warranty_file": RECEIPT,
    "receipt": b"\x89PNG\r\n\x1a\n\xff\x00",
    "totp": "JBSWY3DPEHPK3PXP",
    "descriptions": ["PIX Fulano 0", "PIX Fulano 1", "PIX Fulano 2"],
    "notes": ["obs", None, None],
    "last4": "1234",
    "forecast": "escola",
    "rule": "mercado",
    "recurring": "Aluguel apto 12",
}


def test_every_binary_column_is_rotated() -> None:
    """Toda coluna binária é um campo cifrado com a chave da pessoa (menos a DEK e as das
    passkeys, que não são segredo):
    coluna cifrada nova sem entrar em SEALED_COLUMNS ficaria presa à chave antiga."""
    binary = {
        f"{table.name}.{column.name}"
        for table in Base.metadata.tables.values()
        for column in table.columns
        if isinstance(column.type, LargeBinary)
    }

    # Binárias que não são segredo nem cifradas: a DEK (já embrulhada) e as passkeys
    # (chave pública, id da credencial e o desafio aleatório; ADR 0022).
    plain = {
        "users.data_key",
        "passkeys.credential_id",
        "passkeys.public_key",
        "passkey_challenges.challenge",
    }
    assert binary - plain == {column.name for column in SEALED_COLUMNS}


@pytest.mark.integration
def test_rotation_reencrypts_everything_and_is_idempotent(
    session_factory: sessionmaker[Session],
) -> None:
    ana = _person(session_factory, "ana@example.com")
    bia = _person(session_factory, "bia@example.com")
    with session_factory.begin() as session:
        UserRepository(session).add("cris@example.com", "hash")  # sem DEK: nada a fazer
        before = session.scalars(select(FinanceTransactionRow.description)).all()

    result = rotate_keys(session_factory, _settings(OLD), NEW, force=True)

    assert (result.rotated, result.already) == (2, 0)
    assert result.values == 2 * (
        1 + 1 + 3 + 1 + 1 + 1 + 1 + 1 + 2 + 1
    )  # totp, last4, 3 desc, nota, previsão, regra, comprovante, recorrente, garantia (2), aviso
    for person in (ana, bia):
        assert _plain(session_factory, person, NEW) == EXPECTED
        with pytest.raises(DecryptionError):
            _plain(session_factory, person, OLD)
    with session_factory.begin() as session:
        after = session.scalars(select(FinanceTransactionRow.description)).all()
    assert not set(before) & set(after)  # DEK nova: todo valor foi cifrado de novo

    again = rotate_keys(session_factory, _settings(OLD), NEW, force=True)

    assert (again.rotated, again.already, again.values) == (0, 2, 0)
    assert _plain(session_factory, ana, NEW) == EXPECTED


@pytest.mark.integration
def test_a_value_that_does_not_open_rolls_everything_back(
    session_factory: sessionmaker[Session],
) -> None:
    ana = _person(session_factory, "ana@example.com")
    bia = _person(session_factory, "bia@example.com")
    with session_factory.begin() as session:
        # Uma pessoa com a DEK embrulhada por uma terceira chave (nem a antiga nem a nova).
        session.execute(
            UserRow.__table__.update()
            .where(UserRow.id == bia)
            .values(data_key=new_wrapped_data_key(THIRD, owner=str(bia)))
        )

    with pytest.raises(KeyRotationError, match="Nada foi alterado"):
        rotate_keys(session_factory, _settings(OLD), NEW, force=True)

    assert _plain(session_factory, ana, OLD) == EXPECTED


@pytest.mark.integration
def test_rotation_refuses_without_the_hash_key_or_with_the_same_key(
    session_factory: sessionmaker[Session],
) -> None:
    ana = _person(session_factory, "ana@example.com")

    with pytest.raises(KeyRotationError, match="APP_HASH_KEY"):
        rotate_keys(session_factory, _settings(OLD, hash_key=""), NEW, force=True)
    with pytest.raises(KeyRotationError, match="igual"):
        rotate_keys(session_factory, _settings(OLD), OLD, force=True)
    with pytest.raises(KeyRotationError, match="32 bytes"):
        rotate_keys(session_factory, _settings(OLD), "curta", force=True)

    assert _plain(session_factory, ana, OLD) == EXPECTED


def test_the_command_needs_an_explicit_yes(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["rotate-master-key"]) == 1
    assert "--yes" in capsys.readouterr().err


def test_hmacs_keep_working_with_the_hash_key_after_rotation() -> None:
    """Depois da troca, a chave dos HMACs é a antiga mestra: o HMAC é o mesmo de antes."""
    before = _settings(OLD, hash_key="").keys
    after = _settings(NEW, hash_key=OLD).keys

    assert before.hashing == after.hashing == OLD
    assert after.master == NEW
    assert NEW not in repr(after)  # as chaves não aparecem no repr
    assert OLD not in repr(after)


@pytest.mark.integration
def test_rotation_refuses_while_other_connections_are_open(
    session_factory: sessionmaker[Session], engine: Engine
) -> None:
    ana = _person(session_factory, "ana@example.com")

    # A API no ar segura conexões no pool.
    with (
        engine.connect(),
        pytest.raises(KeyRotationError, match="pare a API"),
    ):
        rotate_keys(session_factory, _settings(OLD), NEW)

    assert _plain(session_factory, ana, OLD) == EXPECTED


@pytest.mark.integration
def test_the_hash_key_must_be_the_one_that_made_the_hmacs(
    session_factory: sessionmaker[Session],
) -> None:
    ana = _person(session_factory, "ana@example.com")

    # Antes da primeira troca, todo HMAC foi feito com a mestra: outra chave é recusada.
    with pytest.raises(KeyRotationError, match="mesmo valor da APP_MASTER_KEY"):
        rotate_keys(session_factory, _settings(OLD, hash_key=THIRD), NEW, force=True)
    with pytest.raises(KeyRotationError, match="mesmo valor"):
        check_hash_key(session_factory, _settings(OLD, hash_key=THIRD))
    check_hash_key(session_factory, _settings(OLD, hash_key=""))  # sem APP_HASH_KEY: a mestra

    rotate_keys(session_factory, _settings(OLD), NEW, force=True)

    # Depois da troca vale a impressão gravada: a APP_HASH_KEY é a antiga mestra.
    check_hash_key(session_factory, _settings(NEW, hash_key=OLD))
    with pytest.raises(KeyRotationError, match="não é a que gerou"):
        check_hash_key(session_factory, _settings(NEW, hash_key=""))  # linha apagada do .env
    with pytest.raises(KeyRotationError, match="não é a que gerou"):
        rotate_keys(session_factory, _settings(NEW, hash_key=THIRD), OLD, force=True)
    with pytest.raises(KeyRotationError, match="igual à APP_HASH_KEY"):
        rotate_keys(session_factory, _settings(NEW, hash_key=OLD), OLD, force=True)
    # A próxima troca, com tudo certo, continua funcionando.
    rotate_keys(session_factory, _settings(NEW, hash_key=OLD), THIRD, force=True)
    assert _plain(session_factory, ana, THIRD) == EXPECTED


@pytest.mark.integration
def test_rotation_reaches_what_is_in_the_trash(session_factory: sessionmaker[Session]) -> None:
    """A lixeira guarda as linhas em JSON: sem a troca lá dentro, a tela deixaria de abrir."""
    ana = _person(session_factory, "ana@example.com")
    with session_factory.begin() as session:
        row = session.scalars(
            select(FinanceTransactionRow).where(FinanceTransactionRow.note.is_not(None))
        ).one()
        delete_transaction(_finance(session, ana, OLD), row.id)

    result = rotate_keys(session_factory, _settings(OLD), NEW, force=True)

    assert result.values == 12  # os 13 de antes, menos o comprovante (não vai para a lixeira)
    with session_factory.begin() as session:
        fin = _finance(session, ana, NEW)
        [item] = TrashRepository(session).list_for(ana)
        kept = load(item.rows[0])
        assert isinstance(kept, FinanceTransactionRow)
        assert kept.note is not None
        assert fin.open(DESCRIPTION, kept.description) == "PIX Fulano 0"
        assert fin.open(NOTE, kept.note) == "obs"
