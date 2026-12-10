"""Tests for password hashing, JWT authentication, and secret hygiene."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.conftest import auth_headers, register_user

from rtworkspace.models import User
from rtworkspace.security import create_access_token, hash_password, verify_password


def test_password_hashing_uses_scrypt_and_random_salt() -> None:
    """Passwords are salted and hashed with scrypt, never stored in plaintext."""
    pw = "CorrectHorseBattery99!"
    h1 = hash_password(pw)
    h2 = hash_password(pw)
    assert h1 != h2
    assert h1.startswith("scrypt$")
    assert pw not in h1
    assert verify_password(pw, h1) is True
    assert verify_password("WrongPassword", h1) is False
    assert verify_password(pw, "invalid-format") is False
    assert verify_password(pw, "bcrypt$aa$bb") is False


def test_register_and_login_never_expose_password(
    client: TestClient, db_session: Session
) -> None:
    """Registering stores only a hash and API responses never include password or hash."""
    secret_pw = "MySuperSecretPass123!"
    reg_data = register_user(client, "alice@example.com", "alice", password=secret_pw)

    assert "password" not in reg_data["user"]
    assert "password_hash" not in reg_data["user"]
    assert secret_pw not in str(reg_data)

    db_user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert db_user is not None
    assert db_user.password_hash != secret_pw
    assert secret_pw not in db_user.password_hash

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": secret_pw},
    )
    assert login_resp.status_code == 200
    assert "password_hash" not in login_resp.json()["user"]


def test_duplicate_email_returns_409(client: TestClient) -> None:
    """Registering with an existing email returns 409 Conflict."""
    register_user(client, "dup@example.com", "user1")
    resp = client.post(
        "/api/auth/register",
        json={"email": "DUP@example.com", "username": "user2", "password": "Password123!"},
    )
    assert resp.status_code == 409


@pytest.mark.parametrize(
    ("token_kind", "expected_status"),
    [
        pytest.param("missing", 401, id="missing_token"),
        pytest.param("expired", 401, id="expired_token"),
        pytest.param("tampered", 401, id="tampered_token"),
        pytest.param("unknown_user", 401, id="unknown_user_token"),
    ],
)
def test_auth_me_rejects_invalid_tokens(
    client: TestClient, token_kind: str, expected_status: int
) -> None:
    """Unauthenticated, expired, tampered, and unknown-user tokens are rejected with 401."""
    reg = register_user(client, "bob@example.com", "bob")
    valid_token = reg["access_token"]

    if token_kind == "missing":
        resp = client.get("/api/auth/me")
    elif token_kind == "expired":
        expired = create_access_token(reg["user"]["id"], expires_delta=timedelta(seconds=-5))
        resp = client.get("/api/auth/me", headers=auth_headers(expired))
    elif token_kind == "tampered":
        tampered = valid_token[:-4] + "XXXX"
        resp = client.get("/api/auth/me", headers=auth_headers(tampered))
    else:
        ghost = create_access_token(999999)
        resp = client.get("/api/auth/me", headers=auth_headers(ghost))

    assert resp.status_code == expected_status
