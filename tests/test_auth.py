from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.database import get_database_url, session_scope
from app.db_models import AuthSession, User
from app.main import app

requires_database = pytest.mark.skipif(
    not get_database_url(), reason="DATABASE_URL is not configured"
)


@pytest.fixture
def cleanup_emails():
    emails: list[str] = []
    yield emails
    if emails:
        with session_scope() as session:
            session.execute(delete(User).where(User.email.in_(emails)))


def _unique_email() -> str:
    return f"jansathi-test-{uuid.uuid4().hex[:12]}@example.com"


def test_signup_rejects_invalid_input():
    client = TestClient(app)
    too_short = "pw12345"
    resp = client.post(
        "/api/auth/signup",
        json={"name": "A", "email": "not-an-email", "password": too_short},
    )
    assert resp.status_code == 422
    assert too_short not in resp.text

    resp = client.post(
        "/api/auth/signup",
        json={"name": "Valid Name", "email": "valid@example.com", "password": too_short},
    )
    assert resp.status_code == 422
    # Validation errors must never echo the submitted password.
    assert too_short not in resp.text


def test_auth_pages_served():
    client = TestClient(app)
    for path in ("/login", "/signup"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert "auth.js" in resp.text
        assert "DATABASE_URL" not in resp.text


@requires_database
def test_signup_login_logout_flow(cleanup_emails):
    client = TestClient(app)
    email = _unique_email()
    cleanup_emails.append(email)
    password = "Correct-Horse-Battery-42"

    # Anonymous visitors are not authenticated, but the check is not an error.
    anon = client.get("/api/auth/me")
    assert anon.status_code == 200
    assert anon.json() == {"user": None}

    signup = client.post(
        "/api/auth/signup",
        json={"name": "  Ravi   Kumar ", "email": email.upper(), "password": password},
    )
    assert signup.status_code == 201
    user = signup.json()["user"]
    assert user["name"] == "Ravi Kumar"
    assert user["email"] == email
    assert password not in signup.text

    set_cookie = signup.headers.get("set-cookie", "").lower()
    assert "jansathi_session=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == email

    # Only an Argon2id hash and a hashed session token are stored in the database.
    with session_scope() as session:
        db_user = session.scalar(select(User).where(User.email == email))
        assert db_user is not None
        assert db_user.password_hash.startswith("$argon2id$")
        assert password not in db_user.password_hash
        sessions = session.scalars(select(AuthSession).where(AuthSession.user_id == db_user.id)).all()
        assert len(sessions) == 1
        raw_cookie = signup.cookies.get("jansathi_session")
        assert raw_cookie and sessions[0].token_hash != raw_cookie
        assert len(sessions[0].token_hash) == 64

    logout = client.post("/api/auth/logout")
    assert logout.status_code == 200
    assert logout.json() == {"ok": True}
    after_logout = client.get("/api/auth/me")
    assert after_logout.status_code == 200
    assert after_logout.json() == {"user": None}
    # Logging out again is harmless.
    assert client.post("/api/auth/logout").status_code == 200

    wrong = client.post("/api/auth/login", json={"email": email, "password": "wrong-password"})
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "Invalid email or password."
    assert client.get("/api/auth/me").json() == {"user": None}

    login = client.post("/api/auth/login", json={"email": email.upper(), "password": password})
    assert login.status_code == 200
    assert login.json()["user"]["email"] == email
    assert client.get("/api/auth/me").status_code == 200

    duplicate = client.post(
        "/api/auth/signup",
        json={"name": "Another Person", "email": email, "password": "Another-Password-99"},
    )
    assert duplicate.status_code == 409
    # The failed duplicate signup must not disturb the existing login session.
    assert client.get("/api/auth/me").status_code == 200


@requires_database
def test_invalid_session_cookie_is_treated_as_guest():
    client = TestClient(app)
    client.cookies.set("jansathi_session", "tampered-or-unknown-token")
    resp = client.get("/api/auth/me")
    assert resp.status_code == 200
    assert resp.json() == {"user": None}
