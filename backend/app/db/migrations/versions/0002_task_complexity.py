"""Complejidad de las tareas (S2S-107) y demás columnas aditivas que falten.

Revision ID: 0002_task_complexity
Revises: 0001_initial_enterprise
Create Date: 2026-12-08
"""
from __future__ import annotations

from alembic import op

from app.db.upgrade import add_missing_columns

revision = "0002_task_complexity"
down_revision = "0001_initial_enterprise"
branch_labels = None
depends_on = None


def upgrade() -> None:
    add_missing_columns(op.get_bind())


def downgrade() -> None:
    op.drop_column("tasks", "complexity")
