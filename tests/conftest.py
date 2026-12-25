from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.auth_routes import optional_user, require_user
from app.main import app


class FakeUser:
    """Stand-in for an authenticated citizen when no database is configured."""

    id = "test-user-id"
    name = "Test Citizen"
    email = "test.citizen@example.com"
    password_hash = "not-used"
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    updated_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    last_login_at = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def authenticated_app():
    """Override the login dependencies so protected routes can be tested."""
    app.dependency_overrides[require_user] = lambda: FakeUser()
    app.dependency_overrides[optional_user] = lambda: FakeUser()
    try:
        yield
    finally:
        app.dependency_overrides.pop(require_user, None)
        app.dependency_overrides.pop(optional_user, None)
