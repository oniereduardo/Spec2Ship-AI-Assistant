"""Servicio de notificaciones locales persistentes (tareas completadas, relevos, tests y avisos web)."""
from __future__ import annotations

from typing import Any, Optional

from app.db import get_conn, now, row, rows
from app.core.events import publish

MAX_STORED = 200


def create(
    title: str,
    body: str = "",
    *,
    kind: str = "info",
    agent: str = "",
    project_id: str = "",
    task_id: Optional[int] = None,
    link: str = "",
    level: str = "info",
    conn=None,
) -> dict[str, Any]:
    ts = now()
    params = (
        kind[:40],
        title.strip()[:240],
        (body or "").strip()[:1000],
        (agent or "").strip()[:80],
        (project_id or "").strip()[:80],
        task_id,
        (link or "").strip()[:200],
        level if level in ("info", "success", "warn", "error") else "info",
        ts,
    )

    def _insert(c):
        cur = c.execute(
            "INSERT INTO notifications(kind,title,body,agent,project_id,task_id,link,level,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            params,
        )
        nid = cur.lastrowid
        c.execute(
            "DELETE FROM notifications WHERE id NOT IN (SELECT id FROM notifications ORDER BY id DESC LIMIT ?)",
            (MAX_STORED,),
        )
        return row(c.execute("SELECT * FROM notifications WHERE id=?", (nid,)).fetchone())

    if conn is not None:
        item = _insert(conn)
    else:
        with get_conn() as c:
            item = _insert(c)
    if item:
        publish("notification.created", item)
    return item or {}


def list_all(*, limit: int = 60, unread_only: bool = False) -> dict[str, Any]:
    limit = max(1, min(limit, MAX_STORED))
    where = "WHERE read_at IS NULL" if unread_only else ""
    with get_conn() as conn:
        items = rows(conn.execute(f"SELECT * FROM notifications {where} ORDER BY id DESC LIMIT ?", (limit,)))
        unread = conn.execute("SELECT COUNT(*) FROM notifications WHERE read_at IS NULL").fetchone()[0]
    return {"notifications": items, "unread": unread}


def mark_read(nid: int) -> dict[str, Any] | None:
    ts = now()
    with get_conn() as conn:
        cur = conn.execute("UPDATE notifications SET read_at=COALESCE(read_at, ?) WHERE id=?", (ts, nid))
        if not cur.rowcount:
            return None
        item = row(conn.execute("SELECT * FROM notifications WHERE id=?", (nid,)).fetchone())
    publish("notification.updated", {"id": nid, "read": True})
    return item


def mark_all_read() -> int:
    ts = now()
    with get_conn() as conn:
        n = conn.execute("UPDATE notifications SET read_at=? WHERE read_at IS NULL", (ts,)).rowcount
    if n:
        publish("notification.updated", {"all_read": True, "count": n})
    return n


def delete_one(nid: int) -> bool:
    with get_conn() as conn:
        n = conn.execute("DELETE FROM notifications WHERE id=?", (nid,)).rowcount
    if n:
        publish("notification.deleted", {"id": nid})
    return bool(n)


def clear_all() -> int:
    with get_conn() as conn:
        n = conn.execute("DELETE FROM notifications").rowcount
    if n:
        publish("notification.deleted", {"all": True, "count": n})
    return n
