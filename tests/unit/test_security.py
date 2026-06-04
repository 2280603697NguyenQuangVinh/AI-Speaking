"""Tests for app.core.security — JWT and password hashing utilities.

The security module transitively imports db_models → db, which tries to
connect to PostgreSQL at import time.  We stub out the heavy DB modules
before importing security so the pure crypto functions can be tested
without a running database.
"""
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock
from datetime import timedelta

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# Stub out the DB layer so security.py can be imported without psycopg2
_fake_db = ModuleType("app.core.db")
_fake_db.Base = MagicMock()  # type: ignore[attr-defined]
_fake_db.get_session = MagicMock()  # type: ignore[attr-defined]
sys.modules.setdefault("app.core.db", _fake_db)

from app.core.security import (  # noqa: E402
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------

def test_get_password_hash_returns_bcrypt_string() -> None:
    hashed = get_password_hash("mypassword")
    assert hashed.startswith("$2b$")


def test_verify_password_correct() -> None:
    hashed = get_password_hash("secret123")
    assert verify_password("secret123", hashed)


def test_verify_password_wrong() -> None:
    hashed = get_password_hash("secret123")
    assert not verify_password("wrongpassword", hashed)


def test_hash_is_unique() -> None:
    h1 = get_password_hash("same")
    h2 = get_password_hash("same")
    assert h1 != h2  # bcrypt salts differ


# ---------------------------------------------------------------------------
# JWT token creation and decoding
# ---------------------------------------------------------------------------

def test_create_and_decode_token() -> None:
    data = {"sub": "user@example.com", "role": "admin"}
    token = create_access_token(data)
    payload = decode_access_token(token)
    assert payload["sub"] == "user@example.com"
    assert payload["role"] == "admin"
    assert "exp" in payload


def test_create_token_with_custom_expiry() -> None:
    token = create_access_token(
        {"sub": "u1"},
        expires_delta=timedelta(hours=2),
    )
    payload = decode_access_token(token)
    assert payload["sub"] == "u1"


def test_decode_invalid_token_raises() -> None:
    with pytest.raises(ValueError, match="Invalid token"):
        decode_access_token("not.a.valid.jwt.token")


def test_decode_tampered_token_raises() -> None:
    token = create_access_token({"sub": "u1"})
    tampered = token[:-5] + "XXXXX"
    with pytest.raises(ValueError, match="Invalid token"):
        decode_access_token(tampered)


def test_token_does_not_mutate_input() -> None:
    data = {"sub": "user1"}
    original = data.copy()
    create_access_token(data)
    assert data == original
