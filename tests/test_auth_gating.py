from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.auth_routes import safe_next_path
from app.main import app


PROTECTED_GET_PATHS = [
    "/api/languages",
    "/api/life-events",
    "/api/schemes",
    "/api/schemes/pm-kisan",
]

PROTECTED_POST_PATHS = [
    ("/api/chat", {"message": "hello", "language": "en"}),
    ("/api/eligibility", {"scheme_id": "pm-kisan", "profile": {}}),
    ("/api/quiz", {"profile": {}}),
    ("/api/form-assist", {"scheme_id": "pm-kisan"}),
]


def test_index_redirects_anonymous_visitors_to_login():
    client = TestClient(app)
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login?next=/"


def test_protected_api_rejects_anonymous_requests():
    client = TestClient(app)

    for path in PROTECTED_GET_PATHS:
        resp = client.get(path)
        assert resp.status_code == 401, path
        assert resp.json()["detail"] == "Please log in to continue."

    for path, body in PROTECTED_POST_PATHS:
        resp = client.post(path, json=body)
        assert resp.status_code == 401, path

    resp = client.post("/api/documents/analyze", data={"language": "en", "raw_text": "hi"})
    assert resp.status_code == 401

    # A forged or expired session cookie must not unlock anything either
    # (401 with a working database, 503 when the account database is down).
    client.cookies.set("jansathi_session", "forged-cookie-value")
    assert client.get("/api/schemes").status_code in (401, 503)
    assert client.get("/", follow_redirects=False).status_code == 303


def test_public_endpoints_stay_reachable():
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    anon = client.get("/api/auth/me")
    assert anon.status_code == 200
    assert anon.json() == {"user": None}


def test_login_page_has_no_guest_mode():
    client = TestClient(app)
    resp = client.get("/login")
    assert resp.status_code == 200
    assert "auth.js" in resp.text
    assert "Continue as guest" not in resp.text
    assert "guest" not in resp.text.lower()


@pytest.mark.usefixtures("authenticated_app")
def test_signed_in_users_skip_the_login_page():
    client = TestClient(app)
    root = client.get("/", follow_redirects=False)
    assert root.status_code == 200
    assert "app.js" in root.text

    for path in ("/login", "/signup"):
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 303
        assert resp.headers["location"] == "/"

    # A safe relative "next" target is honoured, unsafe ones fall back to "/".
    resp = client.get("/login?next=/somewhere/inside?tab=2", follow_redirects=False)
    assert resp.headers["location"] == "/somewhere/inside?tab=2"

    for unsafe in ("//evil.example", "https://evil.example", "/\\evil", "/login", "/signup?x=1"):
        resp = client.get("/login", params={"next": unsafe}, follow_redirects=False)
        assert resp.headers["location"] == "/", unsafe


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, "/"),
        ("", "/"),
        ("/", "/"),
        ("/schemes?q=farm", "/schemes?q=farm"),
        ("//evil.example", "/"),
        ("https://evil.example/path", "/"),
        ("/\\evil.example", "/"),
        ("/login", "/"),
        ("/signup", "/"),
        ("/login/extra", "/"),
        ("/login-help", "/login-help"),
        ("/app\r\nSet-Cookie: x=1", "/"),
    ],
)
def test_safe_next_path(raw, expected):
    assert safe_next_path(raw) == expected
