"""Idempotent, non-destructive seeding of the Neon PostgreSQL catalogue.

Usage:
    python -m app.seed

- Reads the bundled seed data from ``data/schemes.json`` and ``LIFE_EVENTS``.
- Upserts rows by primary key; existing rows not present in the seed data are
  never deleted or modified.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .config import DATA_PATH
from .database import session_scope
from .db_models import LifeEvent, Scheme

logger = logging.getLogger(__name__)

# Columns mirrored from the scheme payload for querying/maintenance.
SCHEME_COLUMNS: tuple[str, ...] = (
    "id",
    "name",
    "short_name",
    "category",
    "level",
    "ministry",
    "summary",
    "official_url",
    "benefits",
    "eligibility",
    "documents_required",
    "application_process",
    "tags",
    "life_events",
    "form_fields_needed",
    "deadlines",
    "status_check",
    "if_rejected",
)

_LIST_COLUMNS = {"benefits", "documents_required", "application_process", "tags", "life_events", "form_fields_needed"}
_DICT_COLUMNS = {"eligibility"}


def read_seed_schemes() -> list[dict[str, Any]]:
    with DATA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _scheme_row(scheme: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for column in SCHEME_COLUMNS:
        value = scheme.get(column)
        if column in _LIST_COLUMNS:
            value = value if isinstance(value, list) else []
        elif column in _DICT_COLUMNS:
            value = value if isinstance(value, dict) else {}
        row[column] = value
    row["payload"] = scheme
    return row


def upsert_schemes(session: Session, schemes: list[dict[str, Any]]) -> int:
    if not schemes:
        return 0
    rows = [_scheme_row(s) for s in schemes]
    stmt = pg_insert(Scheme).values(rows)
    update_set = {column: getattr(stmt.excluded, column) for column in (*SCHEME_COLUMNS, "payload")}
    update_set["updated_at"] = func.now()
    stmt = stmt.on_conflict_do_update(index_elements=[Scheme.id], set_=update_set)
    session.execute(stmt)
    return len(rows)


def upsert_life_events(session: Session, events: list[dict[str, str]]) -> int:
    if not events:
        return 0
    rows = [
        {
            "id": ev["id"],
            "title": ev["title"],
            "icon": ev.get("icon", ""),
            "description": ev.get("description", ""),
            "sort_order": index,
        }
        for index, ev in enumerate(events)
    ]
    stmt = pg_insert(LifeEvent).values(rows)
    update_set = {
        column: getattr(stmt.excluded, column)
        for column in ("title", "icon", "description", "sort_order")
    }
    update_set["updated_at"] = func.now()
    stmt = stmt.on_conflict_do_update(index_elements=[LifeEvent.id], set_=update_set)
    session.execute(stmt)
    return len(rows)


def seed_database() -> dict[str, int]:
    """Upsert the bundled catalogue and life events. Never deletes rows."""
    from .schemes_store import LIFE_EVENTS  # local import avoids a module cycle

    schemes = read_seed_schemes()
    with session_scope() as session:
        scheme_count = upsert_schemes(session, schemes)
        event_count = upsert_life_events(session, LIFE_EVENTS)
    return {"schemes": scheme_count, "life_events": event_count}


def seed_if_empty() -> dict[str, int] | None:
    """Seed only tables that currently contain zero rows. Returns counts seeded, or None."""
    from .schemes_store import LIFE_EVENTS  # local import avoids a module cycle

    seeded = {"schemes": 0, "life_events": 0}
    with session_scope() as session:
        scheme_rows = session.scalar(select(func.count()).select_from(Scheme)) or 0
        event_rows = session.scalar(select(func.count()).select_from(LifeEvent)) or 0
        if scheme_rows == 0:
            seeded["schemes"] = upsert_schemes(session, read_seed_schemes())
        if event_rows == 0:
            seeded["life_events"] = upsert_life_events(session, LIFE_EVENTS)
    if seeded["schemes"] == 0 and seeded["life_events"] == 0:
        return None
    return seeded


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        counts = seed_database()
    except Exception as exc:
        raise SystemExit(
            f"Seeding failed ({type(exc).__name__}). Check DATABASE_URL and run 'alembic upgrade head' first."
        ) from None
    print(f"Seeded Neon database: {counts['schemes']} schemes, {counts['life_events']} life events upserted.")


if __name__ == "__main__":
    main()
