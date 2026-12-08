"""S2S-108 · CA-06: hook `pre-commit` de git opcional, para todos los proyectos a la vez (ajuste global `git_guard`).

Antes de cada commit ejecuta `orch files check --staged`: si el agente que hace el commit (ORCH_AGENT) va a commitear un
archivo reservado por la tarea en implementación de otro agente, el commit se bloquea con el motivo. Sin ORCH_AGENT
(un commit tuyo) o con el backend parado, solo avisa: nunca te impide trabajar.

Solo se instala si lo activas (Ajustes → «Proteger archivos reservados en los commits»): entonces se instala en todos
los proyectos registrados que son repositorios git y en los que registres después. Nunca sobrescribe un hook
`pre-commit` que no sea suyo (esos proyectos se listan con la línea que hay que añadirles).
"""
from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel

from app.modules.integrations.repo_service import _git

from .repository import session

MARK = "spec2ship-git-guard"
# El CLI real (Python). `ORCH_ROOT/bin/orch` puede ser un lanzador bash (instalación con el código en app/).
ORCH_CLI = Path(__file__).resolve().parents[4] / "bin" / "orch"
CONFLICT_EXIT = 3  # `orch files check --staged` sale con 3 solo si hay archivos reservados por otro agente


class GitGuardIn(BaseModel):
    enabled: bool


def _hook_file(repo: str) -> Path:
    rel = _git(repo, "rev-parse", "--git-path", "hooks").strip()
    if not rel:
        raise HTTPException(409, f"{repo} no es un repositorio git")
    hooks = Path(rel) if Path(rel).is_absolute() else Path(repo) / rel
    return hooks / "pre-commit"


def script() -> str:
    """El proyecto se detecta por la carpeta del repositorio (como el resto de `orch`), así un repositorio con varios
    proyectos registrados dentro comparte un único hook. Solo bloquea si `orch` confirma un conflicto (salida 3). Cualquier otro fallo (sin Python, sin backend, error del
    CLI) deja pasar el commit: la protección nunca te impide trabajar."""
    py = Path(sys.executable).as_posix()
    orch = ORCH_CLI.as_posix()
    return f"""#!/bin/sh
# {MARK} (Spec2Ship · S2S-108): no commitear archivos reservados por la tarea en implementación de otro agente.
# Lo instala y lo quita Spec2Ship (Ajustes → «Proteger archivos reservados en los commits»).
[ -f "{orch}" ] && [ -x "{py}" ] || exit 0
"{py}" "{orch}" files check --staged
[ $? -eq {CONFLICT_EXIT} ] && exit 1
exit 0
"""


def _status(p: dict) -> dict | None:
    """Estado del hook en un proyecto; None si su carpeta no es un repositorio git."""
    try:
        f = _hook_file(p["path"])
    except HTTPException:
        return None
    text = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
    return {"id": p["id"], "name": p["name"], "hook": str(f), "enabled": MARK in text,
            "foreign_hook": bool(text) and MARK not in text}


def _apply(p: dict, enabled: bool) -> dict | None:
    st = _status(p)
    if st is None or st["foreign_hook"]:
        return st  # un hook pre-commit ajeno nunca se toca
    f = Path(st["hook"])
    current = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
    if enabled and current != script():  # nuevo o versión anterior del hook
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(script(), encoding="utf-8", newline="\n")
        f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    elif not enabled and st["enabled"]:
        os.remove(f)
    return _status(p)


def _projects() -> list[dict]:
    from .repository import rows
    with session() as conn:
        return rows(conn.execute("SELECT id, name, path FROM projects ORDER BY name"))


def _summary(enabled: bool, found: list) -> dict:
    found = [s for s in found if s]
    line = (f'"{Path(sys.executable).as_posix()}" "{ORCH_CLI.as_posix()}" files check --staged; '
            f'[ $? -eq {CONFLICT_EXIT} ] && exit 1')
    return {"enabled": enabled, "projects": found, "foreign_hooks": [s["name"] for s in found if s["foreign_hook"]],
            "manual_line": line}


def get_git_guard():
    """Protección de commits para todos los proyectos (un solo ajuste global, `git_guard`)."""
    from app.core import settings
    return _summary(bool(settings.load().get("git_guard", False)), [_status(p) for p in _projects()])


def set_git_guard(body: GitGuardIn):
    """Activa o desactiva el hook en todos los proyectos registrados que son repositorios git. Los que ya tienen un hook
    pre-commit propio no se tocan: se devuelven en `foreign_hooks` con la línea que hay que añadirles."""
    from app.core import settings
    settings.update({"git_guard": body.enabled})
    return _summary(body.enabled, [_apply(p, body.enabled) for p in _projects()])


def ensure_for_project(p: dict) -> None:
    """Proyecto nuevo con la protección activada: instala su hook (nunca impide registrarlo)."""
    from app.core import settings
    if settings.load().get("git_guard"):
        try:
            _apply(p, True)
        except OSError:
            pass


def refresh_on_startup() -> None:
    """Al arrancar: reescribe los hooks instalados con la versión actual. Si venías de activarlo proyecto a proyecto
    (antes de que fuera un ajuste global) y no hay ajuste guardado, la protección queda activada para todos."""
    import json

    from app.core import settings
    from app.core.settings import CONFIG_FILE
    try:
        raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8")) if CONFIG_FILE.exists() else {}
    except (OSError, ValueError):
        raw = {}
    projects = _projects()
    installed = [p for p in projects if (_status(p) or {}).get("enabled")]
    if "git_guard" not in raw and installed:
        settings.update({"git_guard": True})
    enabled = bool(settings.load().get("git_guard"))
    for p in (projects if enabled else installed):
        try:
            _apply(p, True)
        except OSError:
            pass

