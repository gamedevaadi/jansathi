"""Database engine and session management for Neon PostgreSQL.

The connection string is read exclusively from the ``DATABASE_URL`` environment
variable (loaded from the git-ignored ``.env`` file). It is never logged,
returned by any API, or bundled into frontend code.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Declarative base shared by all ORM models."""


def get_database_url() -> str:
    """Return the PostgreSQL connection string from the environment (or '')."""
    return get_settings().database_url


def normalize_database_url(raw: str) -> URL:
    """Convert a Neon/PostgreSQL URL into a SQLAlchemy psycopg3 URL.

    - Forces the psycopg 3 driver (``postgresql+psycopg``).
    - Requires TLS (``sslmode=require``) unless a stricter mode is supplied.
    """
    try:
        url = make_url(raw)
    except Exception:
        # Never surface the raw value: it contains credentials.
        raise ValueError("DATABASE_URL is not a valid PostgreSQL connection string.") from None

    if url.get_backend_name() != "postgresql":
        raise ValueError("DATABASE_URL must be a PostgreSQL connection string.")

    query = dict(url.query)
    query.setdefault("sslmode", "require")
    return url.set(drivername="postgresql+psycopg", query=query)


def _connect_args() -> dict:
    return {
        "connect_timeout": 10,
        "application_name": "jansathi-ai",
        # Neon's pooled endpoint (PgBouncer) runs in transaction pooling mode,
        # which does not support server-side prepared statements.
        "prepare_threshold": None,
    }


@lru_cache(maxsize=1)
def get_engine() -> Engine | None:
    """Create (once) and return the SQLAlchemy engine, or None if unconfigured."""
    raw = get_database_url()
    if not raw:
        return None
    url = normalize_database_url(raw)
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=5,
        pool_timeout=10,
        connect_args=_connect_args(),
    )


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session] | None:
    engine = get_engine()
    if engine is None:
        return None
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Provide a transactional scope around a series of operations."""
    factory = get_session_factory()
    if factory is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ping_database() -> bool:
    """Run a lightweight ``SELECT 1`` connectivity check. Never raises."""
    try:
        engine = get_engine()
        if engine is None:
            return False
        with engine.connect() as connection:
            return connection.execute(text("SELECT 1")).scalar_one() == 1
    except Exception as exc:  # pragma: no cover - depends on network state
        # Only the exception class is logged: driver errors can echo connection details.
        logger.warning("Database connectivity check failed (%s).", type(exc).__name__)
        return False


def database_status() -> dict[str, bool]:
    """Safe, credential-free database status for health reporting."""
    configured = bool(get_database_url())
    return {
        "configured": configured,
        "connected": ping_database() if configured else False,
    }


def dispose_engine() -> None:
    """Dispose pooled connections and clear cached engine/session factory."""
    try:
        engine = get_engine()
        if engine is not None:
            engine.dispose()
    except Exception:  # pragma: no cover - best-effort shutdown
        pass
    get_session_factory.cache_clear()
    get_engine.cache_clear()
