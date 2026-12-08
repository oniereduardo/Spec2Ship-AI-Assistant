"""S2S-108: reservas de archivos para que varios agentes trabajen a la vez sin pisarse.

Una tarea en implementación (`in_progress` o `testing`) reserva sus archivos: los de su plan (sección 2 y alcance
técnico), los que ya tiene vinculados (`files`, relevos y `orch files claim`) y los de sus commits. Un agente no modifica
un archivo reservado por la tarea de otro agente: lo comprueba con `orch files check` (GLOBAL_MULTI_AGENT_COORDINATION_
STANDARD, core-rules/06). La reserva se libera sola cuando la tarea sale de implementación.
"""
from __future__ import annotations

import fnmatch
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Iterable, Optional

from pydantic import BaseModel, Field

from app.core.events import publish
from app.modules.projects.service import get_project_or_404

from .repository import row, rows, session

ACTIVE = ("in_progress", "testing")
_TOKEN = re.compile(r"`([A-Za-z0-9_.\-/*]+)`")
_SECTION2 = re.compile(r"##\s*2\.\s*Alcance[^\n]*\n(.*?)(?=\n##\s*\d+\.|\Z)", re.S | re.I)


class FilesCheckIn(BaseModel):
    project_id: str
    agent: str = ""
    files: list[str] = Field(default_factory=list, max_length=2000)


class FilesClaimIn(BaseModel):
    files: list[str] = Field(..., min_length=1, max_length=500)
    agent: str = ""


def normalize(path: str, root: str = "") -> str:
    """Ruta relativa a la raíz del proyecto, con `/` (en Windows también)."""
    p = (path or "").strip().strip("`").replace("\\", "/")
    if root:
        r = root.replace("\\", "/").rstrip("/") + "/"
        if p.startswith(r):
            p = p[len(r):]
    while p.startswith("./"):
        p = p[2:]
    return p


def _path_like(tok: str) -> bool:
    if tok.startswith(("/", "~", "http")) or ".." in tok:
        return False
    return "/" in tok or bool(re.search(r"\.[A-Za-z]{1,5}$", tok) and not re.fullmatch(r"[\d.]+", tok))


def _plan_paths(plan: str) -> list[str]:
    m = _SECTION2.search(plan or "")
    return [tok for tok in _TOKEN.findall(m.group(1))] if m else []


def task_paths(conn, t: dict, root: str = "", with_commits: bool = True) -> list[str]:
    """Archivos que reserva una tarea (aunque no esté en implementación: sirve para avisar en `claim`)."""
    found: list[str] = list(t.get("files") or [])
    found += [s.get("path", "") for s in (t.get("technical_scope") or []) if isinstance(s, dict)]
    found += _plan_paths(t.get("plan") or "")
    for lg in rows(conn.execute("SELECT data FROM task_logs WHERE task_id=? AND kind IN ('handoff','status','note')",
                                (t["id"],))):
        data = lg.get("data") or {}
        if isinstance(data, dict):
            found += [f for f in (data.get("files") or []) if isinstance(f, str)]
    if with_commits and t.get("code"):
        found += _commit_files(t["id"])
    out = list(dict.fromkeys(p for p in (normalize(p, root) for p in found if p) if p and _path_like(p)))
    return _resolve_bare_names(out, root)


_REPO_FILES: dict[str, tuple[float, dict[str, list[str]]]] = {}


def _repo_files_by_name(root: str) -> dict[str, list[str]]:
    """Archivos versionados del repositorio por nombre (`git ls-files`), en caché 30 s. Vacío si no es un repo git."""
    hit = _REPO_FILES.get(root)
    if hit and time.monotonic() - hit[0] < 30:
        return hit[1]
    by_name: dict[str, list[str]] = {}
    try:
        res = subprocess.run(["git", "-C", root, "ls-files", "--full-name"], capture_output=True, text=True, timeout=10)
        top = subprocess.run(["git", "-C", root, "rev-parse", "--show-prefix"], capture_output=True, text=True, timeout=10)
        prefix = top.stdout.strip() if top.returncode == 0 else ""
        if res.returncode == 0:
            for f in res.stdout.splitlines():
                if prefix and not f.startswith(prefix):
                    continue  # el proyecto es una subcarpeta del repositorio: solo sus archivos
                rel = f[len(prefix):]
                by_name.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
    except (OSError, subprocess.SubprocessError):
        pass
    _REPO_FILES[root] = (time.monotonic(), by_name)
    return by_name


def _resolve_bare_names(paths: list[str], root: str) -> list[str]:
    """Un nombre suelto sin carpeta (`router.py`) no es una ruta: se descarta si ya hay una ruta reservada que acaba en
    él, se queda si existe en la raíz del proyecto (`README.md`) y, si en el repositorio hay un único archivo con ese
    nombre, se cambia por su ruta. Si hay varios o ninguno, se descarta: no se sabe a cuál se refiere (S2S-111)."""
    full = [p for p in paths if "/" in p]
    out: list[str] = []
    for p in paths:
        if "/" in p or any(ch in p for ch in "*?["):
            out.append(p)
            continue
        if any(f.endswith("/" + p) for f in full):
            continue
        if not root:
            out.append(p)
            continue
        if (Path(root) / p).is_file():
            out.append(p)
            continue
        matches = _repo_files_by_name(root).get(p, [])
        if len(matches) == 1:
            out.append(matches[0])
    return list(dict.fromkeys(out))


def _commit_files(task_id: int) -> list[str]:
    from .service import list_task_commits
    try:
        return list(list_task_commits(task_id, limit=50).get("files") or [])
    except Exception:  # noqa: BLE001 — sin git o sin repo: solo cuentan las demás fuentes
        return []


def matches(path: str, lock: str) -> bool:
    """`path` está cubierto por la reserva `lock` (archivo igual, carpeta que lo contiene o patrón glob)."""
    if path == lock:
        return True
    if any(c in lock for c in "*?["):
        return fnmatch.fnmatch(path, lock)
    base = lock.rstrip("/")
    return path.startswith(base + "/") or lock.startswith(path.rstrip("/") + "/")


def locks(conn, project_id: str, root: str = "", exclude_agent: str = "", exclude_task: Optional[int] = None) -> list[dict]:
    out: list[dict] = []
    for t in rows(conn.execute(
            "SELECT * FROM tasks WHERE project_id=? AND parent_id IS NULL AND deleted_at IS NULL AND status IN (?,?) "
            "ORDER BY id", (project_id, *ACTIVE))):
        if (exclude_agent and t["agent"] == exclude_agent) or t["id"] == exclude_task:
            continue
        for p in task_paths(conn, t, root):
            out.append({"path": p, "task_id": t["id"], "code": t["code"], "title": t["title"], "agent": t["agent"],
                        "status": t["status"]})
    return out


def conflicts(paths: Iterable[str], held: list[dict]) -> list[dict]:
    out = []
    for p in paths:
        for lk in held:
            if matches(p, lk["path"]):
                out.append({"path": p, "lock": lk["path"], **{k: lk[k] for k in ("task_id", "code", "title", "agent", "status")}})
    return out


def describe(found: list[dict]) -> list[str]:
    by_task: dict[Any, list[str]] = {}
    for c in found:
        by_task.setdefault((c["code"] or f"#{c['task_id']}", c["agent"] or "sin agente", c["status"]), []).append(c["path"])
    return [f"{', '.join(sorted(set(ps)))} reservado por {ref} ({agent}, {status})" for (ref, agent, status), ps in by_task.items()]


# ---------------------------------------------------------------- endpoints
def list_file_locks(project_id: str, exclude_agent: str = ""):
    with session() as conn:
        p = get_project_or_404(conn, project_id)
        return {"project_id": project_id, "locks": locks(conn, project_id, p["path"], exclude_agent=exclude_agent)}


def check_files(body: FilesCheckIn):
    """Conflictos de `files` con las reservas de tareas en implementación de **otros** agentes (CA-05)."""
    with session() as conn:
        p = get_project_or_404(conn, body.project_id)
        wanted = [normalize(f, p["path"]) for f in body.files if f.strip()]
        found = conflicts(wanted, locks(conn, body.project_id, p["path"], exclude_agent=body.agent))
    return {"ok": not found, "conflicts": found, "messages": describe(found)}


def claim_files(task_id: int, body: FilesClaimIn):
    """Reserva archivos para una tarea (se suman a `files`). Avisa si otro agente ya los reserva."""
    from .service import _patch, get_task_or_404
    with session() as conn:
        t = get_task_or_404(conn, task_id)
        p = get_project_or_404(conn, t["project_id"])
        new = [normalize(f, p["path"]) for f in body.files if f.strip()]
        found = conflicts(new, locks(conn, t["project_id"], p["path"], exclude_agent=t["agent"], exclude_task=task_id))
        t = _patch(conn, task_id, {"files": list(dict.fromkeys([*(t.get("files") or []), *new]))},
                   note=f"Archivos reservados: {', '.join(new)}", agent=body.agent or t["agent"])
    publish("task.updated", t)
    return {**t, "warnings": describe(found)} if found else t


def claim_warnings(conn, t: dict, agent: str) -> list[str]:
    """Al empezar una tarea: archivos de su plan que ya reserva la tarea de otro agente."""
    p = row(conn.execute("SELECT path FROM projects WHERE id=?", (t["project_id"],)).fetchone()) or {}
    root = p.get("path", "")
    mine = task_paths(conn, t, root, with_commits=False)
    return describe(conflicts(mine, locks(conn, t["project_id"], root, exclude_agent=agent, exclude_task=t["id"])))
