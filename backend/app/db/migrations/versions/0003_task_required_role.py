"""Rol requerido de las tareas (S2S-108) y demás columnas aditivas que falten.

Revision ID: 0003_task_required_role
Revises: 0002_task_complexity
Create Date: 2026-12-08
"""
from __future__ import annotations

from alembic import op

from app.db.upgrade import add_missing_columns

revision = "0003_task_required_role"
down_revision = "0002_task_complexity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    add_missing_columns(op.get_bind())


def downgrade() -> None:
    op.drop_column("tasks", "required_role")
