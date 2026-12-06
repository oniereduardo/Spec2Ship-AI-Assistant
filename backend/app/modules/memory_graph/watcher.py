"""Watcher ligero de git HEAD para auto-sincronizar PROJECT_MAP y Grafo de Memoria tras cada commit."""
from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import Any

from app.core.events import publish
from app.modules.memory_graph import ingest, repository, sync as graph_sync

log = logging.getLogger(__name__)

_SEEN_HEADS: dict[str, str] = {}
_TASK: asyncio.Task[None] | None = None


def _resolve_git_dir(repo_path: Path) -> Path | None:
    dot_git = repo_path / ".git"
    if dot_git.is_dir():
        return dot_git
    if dot_git.is_file():
        try:
            raw = dot_git.read_text(encoding="utf-8", errors="ignore").strip()
            if raw.lower().startswith("gitdir:"):
                target = Path(raw.split(":", 1)[1].strip())
                return target if target.is_absolute() else (repo_path / target).resolve()
        except OSError:
            return None
    return None


def read_git_head(repo_path: Path) -> tuple[str | None, str]:
    """Lee (sha, branch) directamente desde .git/HEAD sin lanzar subprocesos."""
    git_dir = _resolve_git_dir(Path(repo_path))
    if not git_dir:
        return None, ""
    head_file = git_dir / "HEAD"
    if not head_file.is_file():
        return None, ""
    try:
        head_raw = head_file.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return None, ""
    if not head_raw:
        return None, ""
    if not head_raw.startswith("ref:"):
        return head_raw, ""

    ref = head_raw.split(":", 1)[1].strip()
    branch = ref.split("/")[-1] if "/" in ref else ref
    ref_file = git_dir / ref
    if ref_file.is_file():
        try:
            sha = ref_file.read_text(encoding="utf-8", errors="ignore").strip()
            if sha:
                return sha, branch
        except OSError:
            pass
    # Fallback a packed-refs si la rama fue empaquetada por git gc.
    packed = git_dir / "packed-refs"
    if packed.is_file():
        try:
            for line in packed.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or line.startswith("^"):
                    continue
                parts = line.split()
                if len(parts) >= 2 and parts[1] == ref:
                    return parts[0], branch
        except OSError:
            pass
    return None, branch


def _sync_project_after_commit(proj: dict[str, Any], branch: str) -> dict[str, Any]:
    """Actualiza PROJECT_MAP.md, módulos del grafo y contratos AST para un proyecto."""
    from app.modules.actions.handlers_service import regenerate_project_map
    from app.shared.schemas import ProjectMapIn

    pid = proj["id"]
    out: dict[str, Any] = {"project_id": pid, "branch": branch}

    try:
        m = regenerate_project_map(ProjectMapIn(project_id=pid, write_to_repo=False))
        out["map_lines"] = m.get("lines", 0)
    except Exception as exc:  # noqa: BLE001
        log.warning("git-watcher: fallo regenerando PROJECT_MAP de %s: %s", pid, exc)

    try:
        with repository.session() as conn:
            summary = graph_sync.sync(conn, [proj])
        out["synced"] = summary.get(pid, {})
        publish("graph.synced", summary)
    except Exception as exc:  # noqa: BLE001
        log.warning("git-watcher: fallo sincronizando grafo de %s: %s", pid, exc)

    try:
        ing = ingest.ingest_contracts(ingest.IngestIn(project_id=pid, scan_repo=True, branch=branch))
        out["contracts_detected"] = ing.get("contracts_detected", 0)
    except Exception as exc:  # noqa: BLE001
        log.warning("git-watcher: fallo ingestando contratos de %s: %s", pid, exc)

    return out


def poll_once(
    seen_heads: dict[str, str] | None = None,
    *,
    sync_on_change: bool = True,
) -> list[dict[str, Any]]:
    """Escanea HEAD de todos los proyectos registrados. Si cambia respecto a seen_heads, resincroniza."""
    state = _SEEN_HEADS if seen_heads is None else seen_heads
    with repository.session() as conn:
        projects = repository.rows(conn.execute("SELECT * FROM projects"))

    events_out: list[dict[str, Any]] = []
    for proj in projects:
        pid = proj["id"]
        path = Path(proj["path"])
        if not path.is_dir():
            continue
        sha, branch = read_git_head(path)
        if not sha:
            continue
        prev = state.get(pid)
        state[pid] = sha
        if prev is None or prev == sha:
            continue
        info: dict[str, Any] = {"project_id": pid, "old_sha": prev, "new_sha": sha, "branch": branch}
        if sync_on_change:
            info.update(_sync_project_after_commit(proj, branch))
        events_out.append(info)
    return events_out


async def _loop(interval_s: float) -> None:
    # Línea base inicial sin disparar resincronización masiva al arrancar.
    try:
        await asyncio.to_thread(poll_once, _SEEN_HEADS, sync_on_change=False)
    except Exception as exc:  # noqa: BLE001
        log.debug("git-watcher baseline error: %s", exc)

    while True:
        await asyncio.sleep(interval_s)
        try:
            changed = await asyncio.to_thread(poll_once, _SEEN_HEADS, sync_on_change=True)
            if changed:
                log.info("git-watcher: sincronizados %d proyectos tras commit", len(changed))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("git-watcher tick error: %s", exc)


def start() -> None:
    """Inicia el watcher periódico en segundo plano (desactivado en pytest o con ORCH_GIT_WATCH_INTERVAL=0)."""
    global _TASK
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    raw = os.environ.get("ORCH_GIT_WATCH_INTERVAL", "15").strip()
    try:
        interval_s = float(raw)
    except ValueError:
        interval_s = 15.0
    if interval_s <= 0:
        return
    if _TASK is not None and not _TASK.done():
        return
    _TASK = asyncio.create_task(_loop(max(3.0, interval_s)), name="git-head-watcher")


async def stop() -> None:
    """Detiene el watcher limpiamente al cerrar FastAPI."""
    global _TASK
    if _TASK is None:
        return
    _TASK.cancel()
    try:
        await _TASK
    except asyncio.CancelledError:
        pass
    _TASK = None
