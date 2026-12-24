"""Initial Neon PostgreSQL schema: schemes and life_events.

Revision ID: 20261224_0001
Revises:
Create Date: 2026-12-24

Non-destructive: this migration only creates new tables and indexes.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "schemes",
        sa.Column("id", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("short_name", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("level", sa.String(length=60), nullable=True),
        sa.Column("ministry", sa.String(length=255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("official_url", sa.Text(), nullable=True),
        sa.Column("benefits", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("eligibility", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("documents_required", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("application_process", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("life_events", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("form_fields_needed", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("deadlines", sa.Text(), nullable=True),
        sa.Column("status_check", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("if_rejected", sa.Text(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_schemes_category", "schemes", ["category"], unique=False)
    op.create_index(
        "ix_schemes_life_events_gin",
        "schemes",
        ["life_events"],
        unique=False,
        postgresql_using="gin",
    )

    op.create_table(
        "life_events",
        sa.Column("id", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("icon", sa.String(length=32), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("life_events")
    op.drop_index("ix_schemes_life_events_gin", table_name="schemes")
    op.drop_index("ix_schemes_category", table_name="schemes")
    op.drop_table("schemes")
