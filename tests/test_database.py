from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import DATA_PATH
from app.database import get_database_url, ping_database, session_scope
from app.db_models import LifeEvent, Scheme
from app.main import app
from app.schemes_store import LIFE_EVENTS, clear_scheme_cache, list_life_events, load_schemes

requires_database = pytest.mark.skipif(
    not get_database_url(), reason="DATABASE_URL is not configured"
)


@requires_database
def test_database_connectivity_select_one():
    assert ping_database() is True


@requires_database
def test_database_tables_seeded_and_serving_catalogue():
    import json

    with DATA_PATH.open("r", encoding="utf-8") as f:
        seed_ids = {s["id"] for s in json.load(f)}

    with session_scope() as session:
        scheme_count = session.scalar(select(func.count()).select_from(Scheme)) or 0
        event_count = session.scalar(select(func.count()).select_from(LifeEvent)) or 0

    assert scheme_count >= len(seed_ids)
    assert event_count >= len(LIFE_EVENTS)

    clear_scheme_cache()
    schemes = load_schemes()
    assert seed_ids.issubset({s["id"] for s in schemes})
    assert all(isinstance(s, dict) and "eligibility" in s for s in schemes)

    events = list_life_events()
    assert any(e["id"] == "starting_college" and e["scheme_count"] >= 1 for e in events)


@requires_database
def test_health_endpoint_reports_database_connected():
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["database_configured"] is True
    assert data["database_connected"] is True
    # The connection string must never be exposed by the API.
    assert "postgresql://" not in resp.text
    assert "DATABASE_URL" not in resp.text
