"""API de acciones propias del usuario y acciones versionadas en repositorios (.spec2ship/actions.json)."""
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .repository import session, rows
from app.core.events import publish
from app.modules.actions import service as svc
from app.modules.actions.service import ActionIn, ActionPatch, REGISTRY
from app.modules.projects.service import _detect, get_project_or_404



class RunIn(BaseModel):
    project_id: Optional[str] = None
    confirm: bool = False
    params: dict[str, Any] = Field(default_factory=dict)
    fingerprint: Optional[str] = None  # acciones del repo: huella de lo que se revisó en el panel


class ExportToRepoIn(BaseModel):
    project_id: str
    confirm: bool = False
    overwrite: bool = False


class ImportActionsIn(BaseModel):
    actions: list[ActionIn]
    overwrite: bool = False


def _find_local(actions: list[dict[str, Any]], aid: str) -> dict[str, Any]:
    a = next((x for x in actions if x["id"] == aid), None)
    if not a:
        raise HTTPException(404, f"Acción '{aid}' no existe")
    return a


def _all_projects() -> list[dict[str, Any]]:
    with session() as conn:
        return rows(conn.execute("SELECT * FROM projects ORDER BY name"))


def list_actions(project_id: Optional[str] = None, source: str = "all"):
    if source not in ("all", "local", "repo"):
        raise HTTPException(400, f"Origen no válido: {source}")
    projects = _all_projects()
    by_id = {p["id"]: p for p in projects}
    out: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []

    if source in ("all", "local"):
        for a in svc.load_local():
            if project_id and a.get("project_id") and not a.get("needs_project") and a["project_id"] != project_id:
                continue
            ppath = Path(by_id[a["project_id"]]["path"]) if a.get("project_id") in by_id else (
                Path(by_id[project_id]["path"]) if project_id in by_id else None
            )
            out.append(svc.public_action(a, source="local", project_path=ppath))

    if source in ("all", "repo"):
        target_projects = [by_id[project_id]] if (project_id and project_id in by_id) else ([] if project_id else projects)
        repo_actions, warnings = svc.load_repo_actions(target_projects)
        out.extend(repo_actions)

    return {"actions": out, "registry": str(REGISTRY), "warnings": warnings}


def get_presets(project_id: Optional[str] = None):
    project = None
    if project_id and project_id != "all":
        with session() as conn:
            project = get_project_or_404(conn, project_id)
        project["detected_analyzer"] = _detect(project["path"])
    return svc.load_presets(project)


def import_actions(body: ImportActionsIn):
    actions = svc.load_local()
    imported: list[dict[str, Any]] = []
    skipped: list[str] = []
    needs_review: list[str] = []
    for item in body.actions:
        d = item.model_dump()
        svc.validate_action_dict(d)
        if svc.uses_secrets(d.get("env")) and not d.get("external"):
            # Viene de otra persona o de un repo: si lee secretos, cada ejecución se confirma en el panel viendo su env.
            d["external"] = True
            needs_review.append(svc.slug_id(d["name"]))
        aid = svc.slug_id(d["name"])
        idx = next((i for i, x in enumerate(actions) if x["id"] == aid), None)
        entry = {"id": aid, **d}
        if idx is not None:
            if not body.overwrite:
                skipped.append(aid)
                continue
            actions[idx] = entry
        else:
            actions.append(entry)
        imported.append(svc.public_action(entry, source="local"))
    if imported:
        svc.save_local(actions)
        publish("action.created", {"imported": len(imported)})
    return {"imported": imported, "skipped": skipped, "marked_external": needs_review}


def create_action(body: ActionIn):
    d = body.model_dump()
    svc.validate_action_dict(d)
    actions = svc.load_local()
    aid = svc.slug_id(d["name"])
    if any(a["id"] == aid for a in actions):
        raise HTTPException(409, f"Ya existe una acción con id '{aid}'")
    a = {"id": aid, **d}
    actions.append(a)
    svc.save_local(actions)
    publish("action.created", {"id": aid})
    ppath = None
    if a.get("project_id"):
        with session() as conn:
            row_p = conn.execute("SELECT path FROM projects WHERE id=?", (a["project_id"],)).fetchone()
            if row_p:
                ppath = Path(row_p[0])
    return svc.public_action(a, source="local", project_path=ppath)


def edit_action(aid: str, body: ActionPatch):
    if aid.startswith("repo:"):
        raise HTTPException(400, "Las acciones del repositorio se editan en .spec2ship/actions.json o copiándolas a tus acciones")
    changes = body.model_dump(exclude_none=True)
    actions = svc.load_local()
    a = _find_local(actions, aid)
    merged = {**a, **changes}
    svc.validate_action_dict(merged)
    a.update(merged)
    svc.save_local(actions)
    publish("action.updated", {"id": aid})
    return svc.public_action(a, source="local")


def delete_action(aid: str):
    if aid.startswith("repo:"):
        raise HTTPException(400, "Las acciones del repositorio se editan en .spec2ship/actions.json o copiándolas a tus acciones")
    actions = svc.load_local()
    _find_local(actions, aid)
    svc.save_local([x for x in actions if x["id"] != aid])
    publish("action.deleted", {"id": aid})
    return {"deleted": aid, "backup": str(REGISTRY.with_suffix(".json.bak"))}


def export_to_repo(aid: str, body: ExportToRepoIn):
    if not body.confirm:
        raise HTTPException(409, "Escribir en .spec2ship/actions.json exige confirmación explícita")
    a = _find_local(svc.load_local(), aid)
    with session() as conn:
        project = get_project_or_404(conn, body.project_id)
    res = svc.export_action_to_repo(a, project, overwrite=body.overwrite)
    publish("action.updated", {"id": res["action_id"], "exported_to": res["relative"]})
    return res


def _only_panel_confirms(request: Request, what: str) -> None:
    """Las acciones que exigen confirmación humana solo se confirman desde un navegador emparejado con el panel
    (cookie HttpOnly de services/panel_session.py): un agente tiene el token Bearer, pero no esa cookie."""
    from app.core import panel_session
    if not panel_session.valid(request.cookies.get(panel_session.COOKIE)):
        raise HTTPException(403, f"{what} solo se confirma desde un navegador emparejado con el panel (Acciones › Ejecutar); un agente no puede autoconfirmarla")


def run_action(aid: str, body: RunIn, request: Request):
    if aid.startswith("repo:"):
        parts = aid.split(":", 2)
        if len(parts) != 3:
            raise HTTPException(404, f"Acción '{aid}' no existe")
        repo_pid = parts[1]
        if body.project_id and body.project_id != repo_pid:
            raise HTTPException(400, f"Esta acción pertenece al proyecto '{repo_pid}'")
        with session() as conn:
            project = get_project_or_404(conn, repo_pid)
        repo_actions, _ = svc.load_repo_actions([project])
        a = next((x for x in repo_actions if x["id"] == aid), None)
        if not a:
            raise HTTPException(404, f"Acción '{aid}' no existe")
        _only_panel_confirms(request, "Una acción del repositorio")
        if body.fingerprint != a["fingerprint"]:
            raise HTTPException(409, "La acción cambió en el repositorio desde que la revisaste; vuelve a abrirla y revísala")
        result = svc.execute_action(a, source="repo", project=project, confirm=body.confirm, supplied_params=body.params)
        publish("action.finished", {"id": aid, "ok": result["ok"]})
        return result

    a = _find_local(svc.load_local(), aid)
    if a.get("external"):
        _only_panel_confirms(request, "Una acción externa")
    if a.get("needs_project") and not body.project_id:
        raise HTTPException(400, "Elige el proyecto en el que ejecutar la acción")
    pid = body.project_id or a.get("project_id")
    project = None
    if pid:
        with session() as conn:
            project = get_project_or_404(conn, pid)
    result = svc.execute_action(a, source="local", project=project, confirm=body.confirm, supplied_params=body.params)
    publish("action.finished", {"id": aid, "ok": result["ok"]})
    return result
