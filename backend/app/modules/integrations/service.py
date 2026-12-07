"""Integraciones (GitLab, GitHub, Basecamp; Jira próximamente): estado, credenciales, prueba de conexión y baja.

Los tokens y credenciales se guardan con services.secrets (llavero del sistema) y nunca se devuelven.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core import settings
from app.core.events import publish
from .repository import session
from app.modules.integrations import git_connections as gc
from app.modules.integrations import providers as pv
from app.core import secrets


CATALOG = {
    "gitlab": {"name": "GitLab", "desc": "Ramas, merge requests y pipelines", "url_key": "gitlab_url",
               "secrets": {"token": "gitlab_token"}, "url_example": "https://gitlab.com",
               "capabilities": ["git", "issues", "publish"]},
    "github": {"name": "GitHub", "desc": "Ramas, pull requests y GitHub Actions", "url_key": "github_url",
               "secrets": {"token": "github_token"}, "url_example": "https://api.github.com",
               "capabilities": ["git", "issues", "publish"]},
    "basecamp": {"name": "Basecamp", "desc": "Publicación del reporte mensual como to-dos",
                 "secrets": {"client_id": "basecamp_client_id", "client_secret": "basecamp_client_secret",
                             "refresh_token": "basecamp_refresh_token"},
                 "capabilities": ["publish"]},
    **pv.PROVIDER_SPECS,
}
_last_test: dict[str, dict] = {}
UA = "Spec2Ship Project Assistant (local)"


def basecamp_credentials() -> dict[str, str]:
    """client_id, client_secret y refresh_token del almacén seguro del orquestador."""
    return {k: secrets.get(v) for k, v in CATALOG["basecamp"]["secrets"].items()}


def _is_git(iid: str) -> bool:
    return gc.get(iid) is not None


def _configured(iid: str) -> bool:
    if _is_git(iid):
        return gc.configured(gc.get(iid))
    c = CATALOG[iid]
    if c.get("soon"):
        return False
    if iid == "basecamp":
        creds = basecamp_credentials()
        return all(creds.values()) and bool(settings.load().get("basecamp", {}).get("account_id"))
    if iid in pv.PROVIDER_SPECS:
        return pv.is_configured(iid)
    return all(secrets.get(v) for v in c["secrets"].values()) and bool(settings.load().get(c["url_key"]))


def _projects_by_connection() -> dict[str, list[dict]]:
    """Qué proyectos usa cada conexión git (elegida a mano o automática por el remoto)."""
    from app.modules.integrations.repo_service import _remotes  # import tardío: repo importa este módulo
    from pathlib import Path
    out: dict[str, list[dict]] = {}
    with session() as conn:
        projects = [dict(r) for r in conn.execute("SELECT id, name, path, repo_connection FROM projects ORDER BY name")]
    for p in projects:
        if not (Path(p["path"]) / ".git").exists():
            continue
        c, _ = gc.resolve(p["repo_connection"], _remotes(p["path"]))
        if c:
            out.setdefault(c["id"], []).append({"id": p["id"], "name": p["name"], "auto": not p["repo_connection"]})
    return out


GIT_OPT_DEFAULTS = {
    "default_branch": "",
    "auto_link_commits": True,
    "publish_issues": False,
    "default_repo": "",
}


def _public_git(conn: dict, used: dict | None = None) -> dict:
    meta, cat = gc.PROVIDERS[conn["provider"]], CATALOG[conn["provider"]]
    configured, last = gc.configured(conn), _last_test.get(conn["id"])
    where = secrets.where(conn["token_key"])
    opts = {**GIT_OPT_DEFAULTS, **((settings.load().get("git_options") or {}).get(conn["id"]) or {})}
    return {"id": conn["id"], "provider": conn["provider"], "name": conn["name"], "desc": cat["desc"],
            "primary": conn["primary"], "url": conn["url"], "host": conn["host"], "url_example": meta["url_example"],
            "status": "off" if not configured else ("error" if last and not last["ok"] else "ok"),
            "configured": configured, "fields": ["name", "url", "token"], "store": secrets.store(), "last_test": last,
            "capabilities": list(cat.get("capabilities", ["git"])),
            "options": opts,
            "keys": [{"field": "token", "key": conn["token_key"], "where": where,
                      "entry": f"{secrets.SERVICE} › {conn['token_key']}" if where == "keyring" else None}],
            "projects": (used or {}).get(conn["id"], [])}


def _public(iid: str, used: dict | None = None) -> dict:
    if _is_git(iid):
        return _public_git(gc.get(iid), used)
    c, cfg = CATALOG[iid], settings.load()
    configured = _configured(iid)
    last = _last_test.get(iid)
    status = "soon" if c.get("soon") else ("off" if not configured else ("error" if last and not last["ok"] else "ok"))
    out = {"id": iid, "provider": iid, "name": c["name"], "desc": c["desc"], "status": status, "configured": configured,
           "fields": list(c.get("fields", [])), "capabilities": list(c.get("capabilities", [])),
           "store": secrets.store(), "last_test": last}
    if c.get("url_key"):
        out["url"] = cfg.get(c["url_key"], "")
        out["url_example"] = c["url_example"]
        out["fields"] = ["url", "token"]
    elif iid in pv.PROVIDER_SPECS:
        pcfg = cfg.get(iid) or {}
        if "url" in c.get("fields", []):
            out["url"] = pcfg.get("url", "")
            out["url_example"] = c.get("url_example", "")
        if "email" in c.get("fields", []):
            out["email"] = pcfg.get("email", "")
        if "project_key" in c.get("fields", []):
            out["project_key"] = pcfg.get("project_key", "")
        if "team_id" in c.get("fields", []):
            out["team_id"] = pcfg.get("team_id", "")
    # Qué claves hay guardadas y dónde (nunca el valor): entrada del llavero = servicio «ai-orchestrator», cuenta = clave.
    out["keys"] = [{"field": f, "key": k, "where": secrets.where(k),
                    "entry": f"{secrets.SERVICE} › {k}" if secrets.where(k) == "keyring" else None}
                   for f, k in c.get("secrets", {}).items()]
    if iid == "basecamp":
        out["account_id"] = cfg.get("basecamp", {}).get("account_id")
        out["fields"] = ["account_id", "client_id", "client_secret", "refresh_token"]
    return out


def list_integrations():
    """Integraciones del catálogo; tras GitLab y GitHub, sus conexiones adicionales."""
    used = _projects_by_connection()
    items = []
    for iid in CATALOG:
        if iid in gc.PROVIDERS:
            items += [_public_git(c, used) for c in gc.all_connections() if c["provider"] == iid]
        else:
            items.append(_public(iid))
    return {"integrations": items, "store": secrets.store()}


class IntegrationIn(BaseModel):
    name: Optional[str] = Field(None, max_length=80)
    url: Optional[str] = Field(None, max_length=300)
    token: Optional[str] = Field(None, max_length=500)
    email: Optional[str] = Field(None, max_length=200)
    project_key: Optional[str] = Field(None, max_length=40)
    team_id: Optional[str] = Field(None, max_length=80)
    account_id: Optional[int] = None
    client_id: Optional[str] = Field(None, max_length=300)
    client_secret: Optional[str] = Field(None, max_length=300)
    refresh_token: Optional[str] = Field(None, max_length=1000)
    options: Optional[dict] = None


def _get(iid: str) -> dict:
    if _is_git(iid):
        return CATALOG[gc.get(iid)["provider"]]
    if iid not in CATALOG:
        raise HTTPException(404, f"Integración '{iid}' no existe")
    if CATALOG[iid].get("soon"):
        raise HTTPException(409, f"{CATALOG[iid]['name']} estará disponible próximamente")
    return CATALOG[iid]


def save_integration(iid: str, body: IntegrationIn):
    c = _get(iid)
    data = body.model_dump(exclude_none=True)
    if _is_git(iid):
        if "url" in data and not data["url"].startswith("https://"):
            raise HTTPException(400, "La dirección debe empezar por https://")
        conn = gc.update(iid, url=data.get("url"), name=data.get("name"))
        if "token" in data:
            secrets.put(conn["token_key"], data["token"])
        if "options" in data and isinstance(data["options"], dict):
            all_opts = dict(settings.load().get("git_options") or {})
            clean_opts = {
                **GIT_OPT_DEFAULTS,
                **(all_opts.get(iid) or {}),
                **{k: v for k, v in data["options"].items() if k in GIT_OPT_DEFAULTS},
            }
            all_opts[iid] = clean_opts
            settings.update({"git_options": all_opts})
        _last_test.pop(iid, None)
        publish("integration.updated", {"id": iid})
        return _public(iid)
    if iid in pv.PROVIDER_SPECS:
        pcfg = dict(settings.load().get(iid) or {})
        if "url" in data:
            if not data["url"].startswith("https://"):
                raise HTTPException(400, "La dirección debe empezar por https://")
            pcfg["url"] = data["url"].rstrip("/")
        for k in ("email", "project_key", "team_id"):
            if k in data:
                pcfg[k] = data[k].strip()
        settings.update({iid: pcfg})
    elif "url" in data:
        if not data["url"].startswith("https://"):
            raise HTTPException(400, "La dirección debe empezar por https://")
        settings.update({c["url_key"]: data["url"].rstrip("/")})
    if iid == "basecamp" and "account_id" in data:
        settings.update({"basecamp": {**settings.load().get("basecamp", {}), "account_id": data["account_id"]}})
    for field, key in c.get("secrets", {}).items():
        if field in data:
            secrets.put(key, data[field])
    _last_test.pop(iid, None)
    publish("integration.updated", {"id": iid})
    return _public(iid)


class ConnectionIn(BaseModel):
    provider: str = Field(..., pattern="^(gitlab|github)$")
    name: str = Field(..., min_length=1, max_length=80)
    url: str = Field(..., max_length=300)
    token: str = Field("", max_length=500)


def add_connection(body: ConnectionIn):
    """Otra conexión de GitLab o GitHub (otro servidor u otra cuenta en el mismo servidor)."""
    if not body.url.startswith("https://"):
        raise HTTPException(400, "La dirección debe empezar por https://")
    conn = gc.create(body.provider, body.name, body.url)
    if body.token:
        secrets.put(conn["token_key"], body.token)
    publish("integration.updated", {"id": conn["id"], "created": True})
    return _public(conn["id"])


def remove_integration(iid: str):
    c = _get(iid)
    if _is_git(iid):
        extra = gc.is_extra(iid)
        gc.remove(iid)
        released = []
        if extra:  # los proyectos que la tenían elegida vuelven a la conexión automática
            with session() as conn:
                released = [r["id"] for r in conn.execute("SELECT id FROM projects WHERE repo_connection=?", (iid,))]
                conn.execute("UPDATE projects SET repo_connection='' WHERE repo_connection=?", (iid,))
        _last_test.pop(iid, None)
        publish("integration.updated", {"id": iid, "removed": True})
        return {**({} if extra else _public(iid)), "id": iid, "removed": True, "deleted": extra,
                "projects_released": released, "note": "Las claves se borraron de este equipo."}
    for key in c.get("secrets", {}).values():
        secrets.put(key, "")
    _last_test.pop(iid, None)
    publish("integration.updated", {"id": iid, "removed": True})
    return {**_public(iid), "note": "Las claves se borraron de este equipo."}


def _http(url: str, headers: dict, data: bytes | None = None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **headers})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode() or "null")


def _test(iid: str) -> tuple[bool, str]:
    cfg = settings.load()
    conn = gc.get(iid)
    try:
        if conn and conn["provider"] == "gitlab":
            me = _http(f"{conn['url']}/api/v4/user", {"PRIVATE-TOKEN": gc.token(conn)})
            return True, f"Conectado como {me.get('username')}"
        if conn and conn["provider"] == "github":
            me = _http(f"{conn['url']}/user", {"Authorization": f"Bearer {gc.token(conn)}",
                                               "Accept": "application/vnd.github+json"})
            return True, f"Conectado como {me.get('login')}"
        if iid == "basecamp":
            creds = basecamp_credentials()
            tok = _http("https://launchpad.37signals.com/authorization/token", {}, urllib.parse.urlencode({
                "type": "refresh", "refresh_token": creds["refresh_token"], "client_id": creds["client_id"],
                "client_secret": creds["client_secret"]}).encode())["access_token"]
            ua = cfg.get("basecamp", {}).get("user_agent") or UA
            me = _http(f"https://3.basecampapi.com/{cfg['basecamp']['account_id']}/my/profile.json",
                       {"Authorization": f"Bearer {tok}", "User-Agent": ua})
            return True, f"Conectado como {me.get('name')}"
        if iid in pv.PROVIDER_SPECS:
            return pv.test_provider(iid)
    except urllib.error.HTTPError as e:
        return False, {401: "La clave no es válida o caducó", 403: "La clave no tiene permiso suficiente",
                       404: "No se encontró la cuenta o la dirección"}.get(e.code, f"El servicio respondió {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError):
        return False, f"No se pudo conectar con {conn['name'] if conn else CATALOG[iid]['name']}. Revisa la dirección o tu conexión."
    return False, "Integración desconocida"


def test_integration(iid: str):
    _get(iid)
    if not _configured(iid):
        raise HTTPException(400, "Falta configurar la dirección o las claves")
    ok, detail = _test(iid)
    _last_test[iid] = {"ok": ok, "detail": detail, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    publish("integration.tested", {"id": iid, "ok": ok})
    return _public(iid)


def list_provider_items(iid: str, query: str = "", limit: int = 20):
    """Obtiene incidencias/elementos desde un proveedor compatible (p. ej. Jira o Linear) para planificar tareas."""
    _get(iid)
    if not _configured(iid):
        raise HTTPException(400, f"{CATALOG[iid]['name']} no está configurado")
    try:
        items = pv.fetch_items(iid, query=query, limit=limit)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise HTTPException(502, f"Error al consultar {CATALOG[iid]['name']}: {e}")
    return {"provider": iid, "items": items}


class ImportItemIn(BaseModel):
    external_id: str = ""
    title: str = Field(..., min_length=1, max_length=240)
    description: str = ""
    priority: str = "medium"
    estimated_hours: Optional[float] = Field(None, ge=0.25, le=500)
    labels: list[str] = Field(default_factory=list)


class ImportBatchIn(BaseModel):
    project_id: str
    items: list[ImportItemIn] = Field(..., min_length=1, max_length=50)
    agent: Optional[str] = None


def import_provider_items(iid: str, body: ImportBatchIn):
    """Importa incidencias de un proveedor externo (Jira, Linear) como tareas planificadas en Spec2Ship."""
    _get(iid)
    from app.modules.tasks.service import insert_task
    from app.shared.schemas import TaskIn
    created = []
    with session() as conn:
        for it in body.items:
            tags = list(dict.fromkeys([iid] + ([it.external_id] if it.external_id else []) + list(it.labels)))
            prio = it.priority if it.priority in ("low", "medium", "high", "critical") else "medium"
            desc = it.description
            if it.external_id and it.external_id not in desc:
                desc = f"[{iid.upper()} {it.external_id}]\n\n{desc}".strip()
            task = insert_task(conn, TaskIn(
                project_id=body.project_id,
                title=it.title,
                description=desc,
                priority=prio,
                agent=body.agent or "",
                tags=tags,
                estimated_hours=it.estimated_hours or 4.0,
            ).model_dump())
            created.append(task)
    publish("integration.imported", {"id": iid, "project_id": body.project_id, "count": len(created)})
    return {"provider": iid, "created": created}


class PublishIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=240)
    body: str = ""
    target: str = ""


def publish_to_provider(iid: str, body: PublishIn):
    """Publica un resumen, artefacto o tarea en cualquier integración con capacidad de publicación."""
    _get(iid)
    if not _configured(iid):
        raise HTTPException(400, f"{CATALOG[iid]['name']} no está configurado")
    try:
        res = pv.publish_item(iid, title=body.title, body=body.body, target=body.target)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise HTTPException(502, f"Error al publicar en {CATALOG[iid]['name']}: {e}")
    publish("integration.published", {"id": iid, "title": body.title})
    return res
