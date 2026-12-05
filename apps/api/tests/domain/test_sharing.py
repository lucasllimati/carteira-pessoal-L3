"""Visão da família: como o e-mail de quem vê aparece na auditoria."""

import pytest

from carteira.domain.sharing import mask_email


@pytest.mark.parametrize(
    ("email", "expected"),
    [
        ("ana.maria@example.com", "an***@example.com"),
        ("jo@example.com", "j***@example.com"),
        ("a@example.com", "a***@example.com"),
    ],
)
def test_mask_email_keeps_only_the_start_and_the_domain(email: str, expected: str) -> None:
    assert mask_email(email) == expected


def test_mask_email_without_at_sign_hides_everything() -> None:
    assert mask_email("semarroba") == "***"
