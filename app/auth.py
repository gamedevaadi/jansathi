"""Password hashing and server-side session helpers for citizen accounts.

Security notes:
- Passwords are hashed with Argon2id (argon2-cffi); plaintext passwords are never stored.
- Session cookies contain a random 256-bit token. Only its SHA-256 digest is stored in
  PostgreSQL, so a database read cannot be replayed as a login.
- No credential material is ever logged.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .db_models import AuthSession, User

logger = logging.getLogger(__name__)

SESSION_COOKIE_NAME = "jansathi_session"
SESSION_TTL = timedelta(days=30)
SESSION_TTL_SECONDS = int(SESSION_TTL.total_seconds())

_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

# A valid hash used to equalise response time when an email is not registered.
_DUMMY_HASH = _hasher.hash("jansathi-timing-equaliser-not-a-real-password")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    """Emails are matched case-insensitively."""
    return email.strip().lower()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def _verify_password(password_hash: str, password: str) -> tuple[bool, bool]:
    """Return (is_valid, needs_rehash); never raises on malformed hashes."""
    try:
        _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False
    except Exception:  # pragma: no cover - defensive
        return False, False
    try:
        return True, _hasher.check_needs_rehash(password_hash)
    except Exception:  # pragma: no cover - defensive
        return True, False


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_user(session: Session, *, name: str, email: str, password: str) -> User:
    """Create and flush a new user. Raises IntegrityError on duplicate email."""
    now = utcnow()
    user = User(
        name=name,
        email=normalize_email(email),
        password_hash=hash_password(password),
        created_at=now,
        updated_at=now,
        last_login_at=now,
    )
    session.add(user)
    session.flush()
    return user


def authenticate_user(session: Session, *, email: str, password: str) -> User | None:
    """Return the matching user for valid credentials, else None.

    Runs an Argon2 verification even for unknown emails so timing does not reveal
    whether an account exists. Rehashes the password when Argon2 parameters change.
    """
    normalized = normalize_email(email)
    user = session.scalar(select(User).where(User.email == normalized))
    if user is None:
        _verify_password(_DUMMY_HASH, password)
        return None

    valid, needs_rehash = _verify_password(user.password_hash, password)
    if not valid:
        return None

    now = utcnow()
    user.last_login_at = now
    user.updated_at = now
    if needs_rehash:
        user.password_hash = hash_password(password)
    return user


def create_session(session: Session, user_id: str) -> str:
    """Create a session row and return the raw cookie token (never stored as-is)."""
    now = utcnow()
    # Opportunistic cleanup of expired sessions keeps the table small.
    session.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    token = secrets.token_urlsafe(32)
    session.add(
        AuthSession(
            token_hash=hash_session_token(token),
            user_id=user_id,
            created_at=now,
            expires_at=now + SESSION_TTL,
        )
    )
    session.flush()
    return token


def get_user_for_token(session: Session, token: str | None) -> User | None:
    """Resolve a valid, unexpired session cookie to its user."""
    if not token or len(token) > 512:
        return None
    token_hash = hash_session_token(token)
    now = utcnow()
    stmt = (
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(AuthSession.token_hash == token_hash, AuthSession.expires_at > now)
    )
    return session.scalar(stmt)


def revoke_session(session: Session, token: str | None) -> None:
    """Delete the session matching this cookie token (idempotent)."""
    if not token or len(token) > 512:
        return
    session.execute(delete(AuthSession).where(AuthSession.token_hash == hash_session_token(token)))
