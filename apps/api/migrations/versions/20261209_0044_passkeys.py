"""passkeys (WebAuthn) and their single-use challenges

Revision ID: 0044
Revises: 0041
Create Date: 2026-12-09 10:00:00

- `passkeys`: one WebAuthn credential per row (public key and sign counter only; no
  secret). `credential_id` is unique across all users.
- `passkey_challenges`: single-use challenge of a registration (with the owner) or a
  login (without), keyed by the SHA-256 of the cookie token; 5 minutes. Indexed by
  `expires_at` for the cleanup that runs on each new challenge.

The downgrade drops both tables (registered passkeys are lost; passwords still work).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "passkeys",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("credential_id", sa.LargeBinary(), nullable=False),
        sa.Column("public_key", sa.LargeBinary(), nullable=False),
        sa.Column("sign_count", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("backed_up", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "sign_count >= 0", name=op.f("ck_passkeys__sign_count_not_negative")
        ),
        sa.CheckConstraint(
            "octet_length(credential_id) <= 1023",
            name=op.f("ck_passkeys__credential_id_size"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_passkeys__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_passkeys")),
        sa.UniqueConstraint("credential_id", name=op.f("uq_passkeys__credential_id")),
    )
    op.create_index(op.f("ix_passkeys__user_id"), "passkeys", ["user_id"])
    op.create_table(
        "passkey_challenges",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=8), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("challenge", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "purpose IN ('register', 'login')",
            name=op.f("ck_passkey_challenges__purpose_valid"),
        ),
        sa.CheckConstraint(
            "(purpose = 'login') = (user_id IS NULL)",
            name=op.f("ck_passkey_challenges__owner_matches_purpose"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_passkey_challenges__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_passkey_challenges")),
    )
    op.create_index(
        op.f("ix_passkey_challenges__user_id"), "passkey_challenges", ["user_id"]
    )
    op.create_index(
        op.f("ix_passkey_challenges__expires_at"), "passkey_challenges", ["expires_at"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_passkey_challenges__expires_at"), table_name="passkey_challenges")
    op.drop_index(op.f("ix_passkey_challenges__user_id"), table_name="passkey_challenges")
    op.drop_table("passkey_challenges")
    op.drop_index(op.f("ix_passkeys__user_id"), table_name="passkeys")
    op.drop_table("passkeys")
