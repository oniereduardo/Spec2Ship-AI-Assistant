"""Papelera de tareas y artefactos: borrado lógico con restauración y vaciado automático tras 30 días."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.config import ORCH_ROOT
from .repository import session, now, row, rows
from app.core.events import publish
from app.modules.artifacts.service import NAME_RE, _dir, _split, _title_from

RETENTION_DAYS = 30


def _trash_dir() -> Path:
    return ORCH_ROOT / "artifacts" / ".trash"


def _days_left(deleted_at: str, days: int = RETENTION_DAYS) -> int:
    try:
        dt = datetime.fromisoformat(deleted_at)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - dt).total_seconds() / 86400
        return max(0, int(days - age + 0.9999))
    except ValueError:
        return days


def _parse_trash_file(f: Path) -> dict | None:
    parts = f.name.split("__", 2)
    if len(parts) != 3:
        return None
    project_id, _stamp, orig_name = parts
    try:
        st = f.stat()
        text = f.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    meta, body = _split(text)
    deleted_at = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds")
    return {
        "trash_name": f.name,
        "project_id": project_id,
        "name": orig_name,
        "title": str(meta.get("title") or _title_from(body, Path(orig_name).stem)),
        "type": str(meta.get("type") or "documento"),
        "deleted_at": deleted_at,
        "days_left": _days_left(deleted_at),
        "size": st.st_size,
    }


def purge_expired(days: int = RETENTION_DAYS) -> dict:
    """Elimina definitivamente tareas y artefactos en papelera con más de `days` días."""
    cutoff_dt = datetime.now(timezone.utc) - timedelta(days=days)
    cutoff_iso = cutoff_dt.isoformat(timespec="seconds")
    cutoff_ts = cutoff_dt.timestamp()
    with session() as conn:
        tasks_purged = conn.execute(
            "DELETE FROM tasks WHERE deleted_at IS NOT NULL AND deleted_at < ?", (cutoff_iso,)
        ).rowcount
    arts_purged = 0
    td = _trash_dir()
    if td.is_dir():
        for f in list(td.iterdir()):
            if f.is_file():
                try:
                    if f.stat().st_mtime < cutoff_ts:
                        f.unlink(missing_ok=True)
                        arts_purged += 1
                except OSError:
                    pass
    return {"tasks": tasks_purged, "artifacts": arts_purged}


class RestoreIn(BaseModel):
    kind: Literal["task", "artifact"]
    id: Optional[int] = None
    trash_name: Optional[str] = None


def list_trash():
    purge_expired()
    with session() as conn:
        # Tareas raíz borradas o subtareas cuyo padre sigue activo (si padre e hijas se borraron juntos, se restauran juntas).
        deleted_tasks = rows(conn.execute(
            """SELECT t.id, t.project_id, t.parent_id, t.code, t.title, t.status, t.priority, t.deleted_at,
                      (SELECT COUNT(*) FROM tasks s WHERE s.parent_id=t.id AND s.deleted_at IS NOT NULL) subtask_count
               FROM tasks t
               LEFT JOIN tasks p ON p.id=t.parent_id
               WHERE t.deleted_at IS NOT NULL AND (t.parent_id IS NULL OR p.deleted_at IS NULL)
               ORDER BY t.deleted_at DESC, t.id DESC"""
        ))
    for t in deleted_tasks:
        t["days_left"] = _days_left(t["deleted_at"])
    artifacts = []
    td = _trash_dir()
    if td.is_dir():
        for f in td.glob("*.md"):
            info = _parse_trash_file(f)
            if info:
                artifacts.append(info)
    artifacts.sort(key=lambda a: a["deleted_at"], reverse=True)
    return {"retention_days": RETENTION_DAYS, "tasks": deleted_tasks, "artifacts": artifacts}


def restore_item(body: RestoreIn):
    if body.kind == "task":
        if body.id is None:
            raise HTTPException(400, "Falta el id de la tarea")
        ts = now()
        with session() as conn:
            t = row(conn.execute("SELECT * FROM tasks WHERE id=? AND deleted_at IS NOT NULL", (body.id,)).fetchone())
            if not t:
                raise HTTPException(404, "La tarea no está en la papelera")
            if t["parent_id"]:
                parent = conn.execute("SELECT deleted_at FROM tasks WHERE id=?", (t["parent_id"],)).fetchone()
                if parent and parent["deleted_at"] is not None:
                    raise HTTPException(409, "Restaura primero la tarea principal")
            if t["code"] and conn.execute(
                "SELECT 1 FROM tasks WHERE project_id=? AND code=? AND deleted_at IS NULL",
                (t["project_id"], t["code"]),
            ).fetchone():
                raise HTTPException(409, f"Ya existe una tarea activa con el código {t['code']}")
            conn.execute("UPDATE tasks SET deleted_at=NULL, updated_at=? WHERE id=?", (ts, body.id))
            conn.execute(
                "UPDATE tasks SET deleted_at=NULL, updated_at=? WHERE parent_id=? AND deleted_at=?",
                (ts, body.id, t["deleted_at"]),
            )
            restored = row(conn.execute("SELECT * FROM tasks WHERE id=?", (body.id,)).fetchone())
        publish("task.restored", restored)
        publish("trash.updated", {"kind": "task", "id": body.id})
        return {"restored": "task", "task": restored}

    # Artefacto desde artifacts/.trash
    name = (body.trash_name or "").strip()
    if not name or "/" in name or "\\" in name or ".." in name:
        raise HTTPException(400, "Nombre de archivo no válido")
    src = _trash_dir() / name
    if not src.is_file():
        raise HTTPException(404, "El artefacto no está en la papelera")
    parts = name.split("__", 2)
    if len(parts) != 3 or not NAME_RE.match(parts[2]):
        raise HTTPException(400, "Archivo de papelera no reconocible")
    project_id, _stamp, orig_name = parts
    dest_dir = _dir(project_id, create=True)
    dest = dest_dir / orig_name
    if dest.exists():
        stem, i = dest.stem, 2
        while (dest_dir / f"{stem}-{i}.md").exists():
            i += 1
        dest = dest_dir / f"{stem}-{i}.md"
    src.rename(dest)
    publish("artifact.restored", {"project_id": project_id, "name": dest.name})
    publish("trash.updated", {"kind": "artifact", "name": dest.name})
    return {"restored": "artifact", "project_id": project_id, "name": dest.name}


def purge_task(task_id: int):
    with session() as conn:
        t = row(conn.execute("SELECT id, project_id FROM tasks WHERE id=? AND deleted_at IS NOT NULL", (task_id,)).fetchone())
        if not t:
            raise HTTPException(404, "La tarea no está en la papelera")
        conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    publish("trash.updated", {"kind": "task", "purged": task_id})
    return {"purged": task_id}


def purge_artifact(trash_name: str):
    if "/" in trash_name or "\\" in trash_name or ".." in trash_name:
        raise HTTPException(400, "Nombre no válido")
    src = _trash_dir() / trash_name
    if not src.is_file():
        raise HTTPException(404, "El artefacto no está en la papelera")
    src.unlink()
    publish("trash.updated", {"kind": "artifact", "purged": trash_name})
    return {"purged": trash_name}


def empty_trash():
    with session() as conn:
        tasks_n = conn.execute("DELETE FROM tasks WHERE deleted_at IS NOT NULL").rowcount
    arts_n = 0
    td = _trash_dir()
    if td.is_dir():
        for f in list(td.iterdir()):
            if f.is_file():
                f.unlink(missing_ok=True)
                arts_n += 1
    publish("trash.emptied", {"tasks": tasks_n, "artifacts": arts_n})
    return {"tasks": tasks_n, "artifacts": arts_n}
