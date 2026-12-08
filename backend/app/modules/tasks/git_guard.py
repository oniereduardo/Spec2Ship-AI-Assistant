"""S2S-108 · CA-06: hook `pre-commit` de git opcional, para todos los proyectos a la vez (ajuste global `git_guard`).

Antes de cada commit ejecuta `orch files check --staged`: si el agente que hace el commit (ORCH_AGENT) va a commitear un
archivo reservado por la tarea en implementación de otro agente, el commit se bloquea con el motivo. Sin ORCH_AGENT
(un commit tuyo) o con el backend parado, solo avisa: nunca te impide trabajar.

S2S-099: con el mismo interruptor instala también un hook `commit-msg` que ejecuta `orch commit-check`: si el agente
que hace el commit nunca recibió el contexto de la tarea `[CÓDIGO]` del mensaje, se lo entrega y rechaza el commit (el
segundo intento pasa). Un commit de una persona pasa siempre.

Solo se instala si lo activas (Ajustes → «Proteger archivos reservados en los commits»): entonces se instala en todos
los proyectos registrados que son repositorios git y en los que registres después. Nunca sobrescribe un hook
`pre-commit` o `commit-msg` que no sea suyo (esos proyectos se listan con la línea que hay que añadirles).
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


HOOKS = ("pre-commit", "commit-msg")


def _hook_file(repo: str, name: str = "pre-commit") -> Path:
    rel = _git(repo, "rev-parse", "--git-path", "hooks").strip()
    if not rel:
        raise HTTPException(409, f"{repo} no es un repositorio git")
    hooks = Path(rel) if Path(rel).is_absolute() else Path(repo) / rel
    return hooks / name


def commit_msg_script() -> str:
    """S2S-099: `orch commit-check <mensaje>` sale con 3 solo si entregó ahora el contexto que el agente no tenía."""
    py = Path(sys.executable).as_posix()
    orch = ORCH_CLI.as_posix()
    return f"""#!/bin/sh
# {MARK} (Spec2Ship · S2S-099): Memory-First. Un agente no hace commits de una tarea cuyo contexto nunca recibió.
# Lo instala y lo quita Spec2Ship (Ajustes → «Proteger archivos reservados en los commits»).
[ -f "{orch}" ] && [ -x "{py}" ] || exit 0
"{py}" "{orch}" commit-check "$1"
[ $? -eq {CONFLICT_EXIT} ] && exit 1
exit 0
"""


def _script_for(name: str) -> str:
    return commit_msg_script() if name == "commit-msg" else script()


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


def _hook_state(repo: str, name: str) -> dict:
    f = _hook_file(repo, name)
    text = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
    return {"hook": str(f), "enabled": MARK in text, "foreign_hook": bool(text) and MARK not in text}


def _status(p: dict) -> dict | None:
    """Estado de los hooks en un proyecto (los campos de primer nivel son los del pre-commit; `commit_msg`, el del
    hook commit-msg de S2S-099); None si su carpeta no es un repositorio git."""
    try:
        pre = _hook_state(p["path"], "pre-commit")
        msg = _hook_state(p["path"], "commit-msg")
    except HTTPException:
        return None
    return {"id": p["id"], "name": p["name"], **pre, "commit_msg": msg}


def _apply(p: dict, enabled: bool) -> dict | None:
    st = _status(p)
    if st is None:
        return st
    for name, hs in (("pre-commit", st), ("commit-msg", st["commit_msg"])):
        if hs["foreign_hook"]:
            continue  # un hook ajeno nunca se toca
        f = Path(hs["hook"])
        current = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
        want = _script_for(name)
        if enabled and current != want:  # nuevo o versión anterior del hook
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want, encoding="utf-8", newline="\n")
            f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        elif not enabled and hs["enabled"]:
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
    msg_line = (f'"{Path(sys.executable).as_posix()}" "{ORCH_CLI.as_posix()}" commit-check "$1"; '
                f'[ $? -eq {CONFLICT_EXIT} ] && exit 1')
    return {"enabled": enabled, "projects": found, "foreign_hooks": [s["name"] for s in found if s["foreign_hook"]],
            "manual_line": line,
            "foreign_commit_msg_hooks": [s["name"] for s in found if s["commit_msg"]["foreign_hook"]],
            "commit_msg_manual_line": msg_line}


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
    """Al arrancar: reescribe los hooks instalados con la versión actual. Con el ajuste apagado no queda ningún hook
    suyo (apagarlo los quita todos), así que si hay alguno instalado viene de cuando se activaba proyecto a proyecto:
    la protección queda activada para todos."""
    from app.core import settings
    projects = _projects()
    installed = [p for p in projects if (_status(p) or {}).get("enabled")]
    if installed and not settings.load().get("git_guard"):
        settings.update({"git_guard": True})
    if settings.load().get("git_guard"):
        for p in projects:
            try:
                _apply(p, True)
            except OSError:
                pass
