# Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved. Commercial Enterprise License required.
"""Retención avanzada configurable por workspace (S2S-082)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core import settings as app_settings
from app.core.context import current_workspace_id
from app.db import get_conn, rows

DEFAULT_RETENTION_POLICY: dict[str, Any] = {
    "log_retention_days": 90,
    "trash_retention_days": 30,
    "notification_retention_days": 60,
    "backup_keep_count": 14,
}


class RetentionPolicyIn(BaseModel):
    log_retention_days: int = Field(default=90, ge=1, le=3650)
    trash_retention_days: int = Field(default=30, ge=1, le=3650)
    notification_retention_days: int = Field(default=60, ge=1, le=3650)
    backup_keep_count: int = Field(default=14, ge=1, le=365)


class RetentionRunIn(BaseModel):
    workspace_id: str | None = None
    dry_run: bool = True


def get_retention_policy() -> dict[str, Any]:
    cfg = app_settings.load()
    saved = cfg.get("enterprise_retention")
    if isinstance(saved, dict):
        return {**DEFAULT_RETENTION_POLICY, **saved}
    return dict(DEFAULT_RETENTION_POLICY)


def update_retention_policy(body: RetentionPolicyIn) -> dict[str, Any]:
    clean = body.model_dump()
    app_settings.update({"enterprise_retention": clean})
    return clean


def _iso_cutoff(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def run_retention(body: RetentionRunIn) -> dict[str, Any]:
    """Ejecuta (o simula en dry_run) la purga de registros expirados acotada al workspace_id."""
    ws = body.workspace_id or current_workspace_id()
    pol = get_retention_policy()
    log_cutoff = _iso_cutoff(int(pol["log_retention_days"]))
    trash_cutoff = _iso_cutoff(int(pol["trash_retention_days"]))
    notif_cutoff = _iso_cutoff(int(pol["notification_retention_days"]))

    with get_conn() as conn:
        ws_proj_ids = [r["id"] for r in rows(conn.execute("SELECT id FROM projects WHERE workspace_id=?", (ws,)))]

        if ws_proj_ids:
            ph = ",".join("?" * len(ws_proj_ids))
            expired_logs = conn.execute(
                f"SELECT COUNT(*) FROM task_logs WHERE project_id IN ({ph}) AND created_at < ?",
                (*ws_proj_ids, log_cutoff),
            ).fetchone()[0]
            expired_notifs = conn.execute(
                f"SELECT COUNT(*) FROM notifications WHERE project_id IN ({ph}) AND read_at IS NOT NULL AND created_at < ?",
                (*ws_proj_ids, notif_cutoff),
            ).fetchone()[0]
        else:
            expired_logs = 0
            expired_notifs = 0

        expired_trash = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE workspace_id=? AND deleted_at IS NOT NULL AND deleted_at < ?",
            (ws, trash_cutoff),
        ).fetchone()[0]

        if not body.dry_run:
            if ws_proj_ids:
                ph = ",".join("?" * len(ws_proj_ids))
                conn.execute(
                    f"DELETE FROM task_logs WHERE project_id IN ({ph}) AND created_at < ?",
                    (*ws_proj_ids, log_cutoff),
                )
                conn.execute(
                    f"DELETE FROM notifications WHERE project_id IN ({ph}) AND read_at IS NOT NULL AND created_at < ?",
                    (*ws_proj_ids, notif_cutoff),
                )
            conn.execute(
                "DELETE FROM tasks WHERE workspace_id=? AND deleted_at IS NOT NULL AND deleted_at < ?",
                (ws, trash_cutoff),
            )

    return {
        "workspace_id": ws,
        "dry_run": body.dry_run,
        "policy": pol,
        "cutoffs": {
            "logs": log_cutoff,
            "trash": trash_cutoff,
            "notifications": notif_cutoff,
        },
        "affected": {
            "task_logs": int(expired_logs),
            "trashed_tasks": int(expired_trash),
            "read_notifications": int(expired_notifs),
        },
    }


router = APIRouter(prefix="/api/enterprise/retention", tags=["enterprise"])


@router.get("/policy")
def api_get_policy() -> dict[str, Any]:
    return get_retention_policy()


@router.put("/policy")
def api_put_policy(body: RetentionPolicyIn) -> dict[str, Any]:
    return update_retention_policy(body)


@router.post("/run")
def api_run_retention(body: RetentionRunIn) -> dict[str, Any]:
    return run_retention(body)
