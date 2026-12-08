"""S2S-108 · CA-06: hook `pre-commit` de git opcional por proyecto.

Antes de cada commit ejecuta `orch files check --staged`: si el agente que hace el commit (ORCH_AGENT) va a commitear un
archivo reservado por la tarea en implementación de otro agente, el commit se bloquea con el motivo. Sin ORCH_AGENT
(un commit tuyo) o con el backend parado, solo avisa: nunca te impide trabajar.

Solo se instala si lo activas (Proyecto → «Proteger archivos reservados en los commits») y nunca sobrescribe un hook
`pre-commit` que no sea suyo.
"""
from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel

from app.core.config import ORCH_ROOT
from app.modules.integrations.repo_service import _git
from app.modules.projects.service import get_project_or_404

from .repository import session

MARK = "spec2ship-git-guard"


class GitGuardIn(BaseModel):
    enabled: bool


def _hook_file(repo: str) -> Path:
    rel = _git(repo, "rev-parse", "--git-path", "hooks").strip()
    if not rel:
        raise HTTPException(409, f"{repo} no es un repositorio git")
    hooks = Path(rel) if Path(rel).is_absolute() else Path(repo) / rel
    return hooks / "pre-commit"


def script(project_id: str) -> str:
    py = Path(sys.executable).as_posix()
    orch = (ORCH_ROOT / "bin" / "orch").as_posix()
    return f"""#!/bin/sh
# {MARK} (Spec2Ship · S2S-108): no commitear archivos reservados por la tarea en implementación de otro agente.
# Lo instala y lo quita Spec2Ship (Proyecto → «Proteger archivos reservados en los commits»).
[ -f "{orch}" ] || exit 0
"{py}" "{orch}" -p {project_id} files check --staged || exit 1
"""


def _project_repo(project_id: str) -> str:
    with session() as conn:
        return get_project_or_404(conn, project_id)["path"]


def get_git_guard(project_id: str):
    f = _hook_file(_project_repo(project_id))
    text = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
    return {"project_id": project_id, "enabled": MARK in text, "hook": str(f), "foreign_hook": bool(text) and MARK not in text}


def set_git_guard(project_id: str, body: GitGuardIn):
    f = _hook_file(_project_repo(project_id))
    text = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
    if text and MARK not in text:
        line = f'"{Path(sys.executable).as_posix()}" "{(ORCH_ROOT / "bin" / "orch").as_posix()}" -p {project_id} files check --staged || exit 1'
        raise HTTPException(409, f"Ya hay un hook pre-commit propio en {f}: no lo sobrescribo. Para activar la protección, "
                                 f"añade esta línea a tu hook: {line}")
    if body.enabled:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(script(project_id), encoding="utf-8", newline="\n")
        f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    elif f.is_file():
        os.remove(f)
    return get_git_guard(project_id)
