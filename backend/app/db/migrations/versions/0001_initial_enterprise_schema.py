"""Initial PostgreSQL 16 enterprise-ready schema (S2S-059).

Revision ID: 0001_initial_enterprise
Revises: None
Create Date: 2026-12-06
"""
from __future__ import annotations

from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

from app.db.models import Base

revision = "0001_initial_enterprise"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    bind.execute(
        sa.text(
            "INSERT INTO users(id, name, email, created_at, updated_at) "
            "VALUES (:id, :name, :email, :ts, :ts) ON CONFLICT (id) DO NOTHING"
        ),
        {"id": "default", "name": "Usuario local", "email": "", "ts": ts},
    )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)
