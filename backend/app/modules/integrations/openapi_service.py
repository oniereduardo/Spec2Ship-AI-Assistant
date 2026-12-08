"""Conector «Contrato OpenAPI → tareas» (ver services/openapi_sync).

Las entradas viven en el registro de conectores (mcps.json, `type: "openapi"`); aquí se crean y editan con sus
secretos, se analiza el contrato (vista previa) y se crean las tareas de los endpoints pendientes.
"""
import re
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .repository import session, now, row
from app.core.events import publish
from app.modules.integrations import openapi_sync as oas
from app.modules.artifacts import router as artifacts
from app.modules.integrations.mcps_service import _backup, _find, _load_registry, _public, _save_registry
from app.modules.tasks.service import add_log, attach_generated_plan, endpoints_classification, insert_task, next_code



class Source(BaseModel):
    kind: Literal["url", "file", "wso2"] = "url"
    url: str = ""
    file: str = ""
    verify_tls: bool = True


class Auth(BaseModel):
    mode: Literal["none", "bearer", "basic", "client_credentials"] = "none"
    token_url: str = ""
    scope: str = ""


class Wso2(BaseModel):
    am_url: str = ""
    is_url: str = ""
    token_path: str = "/oauth2/token"
    api_id: str = ""
    scope: str = "openid apim:subscribe apim:api_view profile email"
    fallback_scope: str = "openid profile email"
    environment: str = "Default"


class Scan(BaseModel):
    dirs: list[str] = []
    strip_prefixes: list[str] = []
    ignore: list[str] = []


class SubtaskTmpl(BaseModel):
    title: str
    agent: str = ""
    description: str = ""


class Plan(BaseModel):
    agent: str = ""
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    subtasks: list[SubtaskTmpl] = []


class OpenApiIn(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    project_id: Optional[str] = None
    source: Optional[Source] = None
    auth: Optional[Auth] = None
    wso2: Optional[Wso2] = None
    scan: Optional[Scan] = None
    plan: Optional[Plan] = None
    secrets: dict[str, str] = {}   # solo se guardan los que vienen con valor; nunca se devuelven
    clear_secrets: list[str] = []


class PreviewIn(BaseModel):
    allow_dcr: bool = False  # WSO2: registrar un cliente (efecto externo) si no hay uno guardado


class ApplyIn(BaseModel):
    tags: Optional[list[str]] = None          # etiquetas a planificar (None = todas las que tienen pendientes)
    signatures: Optional[list[str]] = None    # o endpoints concretos «GET /ruta»
    sprint: str = ""
    priority: Optional[Literal["low", "medium", "high", "critical"]] = None


def _project(conn, pid: str) -> dict:
    p = row(conn.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone())
    if not p:
        raise HTTPException(400, f"Proyecto '{pid}' no existe")
    return p


def _server(cid: str) -> tuple[dict, dict]:
    reg, s = _find(cid)
    if s.get("type") != "openapi":
        raise HTTPException(400, f"'{cid}' no es un conector de contrato OpenAPI")
    return reg, s


def public(s: dict) -> dict:
    out = _public(s)
    out["secrets"] = oas.secret_status(s["id"])
    st = oas.load_state(s["project_id"], s["id"]) if s.get("project_id") else {}
    out["last_run"] = {k: st.get(k) for k in ("at", "api", "counts", "source_used") if st.get(k)} or None
    out["planned_count"] = len(st.get("planned") or {})
    return out


def _validate(s: dict) -> None:
    src = s.get("source") or {}
    if src.get("kind") == "url" and not re.match(r"^https?://", src.get("url") or ""):
        raise HTTPException(400, "La URL del contrato debe empezar por http:// o https://")
    if src.get("kind") == "file" and not src.get("file"):
        raise HTTPException(400, "Indica el archivo del contrato (ruta absoluta o relativa al proyecto)")
    if src.get("kind") == "wso2" and not re.match(r"^https?://", (s.get("wso2") or {}).get("am_url") or ""):
        raise HTTPException(400, "Indica la dirección del API Manager de WSO2 (https://…)")
    for p in (s.get("scan") or {}).get("ignore", []):
        try:
            re.compile(p)
        except re.error as e:
            raise HTTPException(400, f"Patrón de ignorar no válido «{p}»: {e}") from e
    for d in (s.get("scan") or {}).get("dirs", []):
        if Path(d).is_absolute() or ".." in Path(d).parts:
            raise HTTPException(400, f"Las carpetas a revisar son relativas al proyecto: «{d}»")


def _apply_fields(s: dict, body: OpenApiIn) -> None:
    for k in ("name", "description"):
        if getattr(body, k) is not None:
            s[k] = getattr(body, k)
    for k in ("source", "auth", "wso2", "scan", "plan"):
        v = getattr(body, k)
        if v is not None:
            s[k] = v.model_dump()


def create(body: OpenApiIn):
    if not body.project_id:
        raise HTTPException(400, "Elige el proyecto del contrato")
    with session() as conn:
        p = _project(conn, body.project_id)
    reg = _load_registry()
    taken = {x["id"] for x in reg.get("servers", [])}
    cid, n = f"openapi-{p['id']}", 2
    while cid in taken:
        cid, n = f"openapi-{p['id']}-{n}", n + 1
    s = {"id": cid, "name": body.name or f"Contrato OpenAPI · {p['name']}", "type": "openapi",
         "description": body.description or "", "enabled": True, "tags": ["openapi"], "clients": [],
         "source": "panel", "project_id": p["id"]}
    _apply_fields(s, body)
    s.setdefault("source", Source().model_dump())
    for k, m in (("auth", Auth), ("wso2", Wso2), ("scan", Scan), ("plan", Plan)):
        s.setdefault(k, m().model_dump())
    _validate(s)
    _backup(reg)
    reg.setdefault("servers", []).append(s)
    _save_registry(reg)
    oas.set_secrets(cid, body.secrets, body.clear_secrets)
    publish("mcp.created", {"id": cid})
    return public(s)


def get(cid: str):
    return public(_server(cid)[1])


def update(cid: str, body: OpenApiIn):
    reg, s = _server(cid)
    if body.project_id and body.project_id != s.get("project_id"):
        with session() as conn:
            _project(conn, body.project_id)
        s["project_id"] = body.project_id
    candidate = {**s}
    _apply_fields(candidate, body)
    _validate(candidate)
    _backup(reg)
    s.clear(); s.update(candidate)
    _save_registry(reg)
    oas.set_secrets(cid, body.secrets, body.clear_secrets)
    publish("mcp.updated", {"id": cid})
    return public(s)


def _planned_signatures(conn, project_id: str, state: dict) -> dict[str, str]:
    """Firmas «MÉTODO /ruta» que ya tienen tarea: las que planificó este conector (si la tarea sigue viva) y las
    que aparecen entre comillas invertidas en cualquier tarea del proyecto (planes antiguos importados)."""
    out = {}
    alive = {r[0]: r[1] for r in conn.execute(
        "SELECT id, COALESCE(code,'') FROM tasks WHERE project_id=? AND deleted_at IS NULL", (project_id,))}
    for sig, ref in (state.get("planned") or {}).items():
        if ref.get("id") in alive:
            out[sig] = ref.get("code") or f"#{ref['id']}"
    sig_re = re.compile(r"`((?:GET|POST|PUT|PATCH|DELETE) /[^`\s]*)`")
    for tid, code, text in conn.execute(
            "SELECT id, COALESCE(code,''), COALESCE(title,'') || ' ' || COALESCE(description,'') FROM tasks "
            "WHERE project_id=? AND deleted_at IS NULL AND (description LIKE '%`%' OR title LIKE '%`%')", (project_id,)):
        for sig in sig_re.findall(text):
            out.setdefault(sig, code or f"#{tid}")
    return out


def _analyze(s: dict, allow_dcr: bool) -> tuple[dict, dict, dict]:
    pid = s.get("project_id")
    if not pid:
        raise HTTPException(400, "El conector no tiene proyecto")
    with session() as conn:
        p = _project(conn, pid)
        state = oas.load_state(pid, s["id"])
        planned = _planned_signatures(conn, pid, state)
    root = Path(p["path"]).expanduser()
    try:
        spec, log = oas.fetch_spec(s, s["id"], root, allow_dcr=allow_dcr)
    except oas.OpenApiError as e:
        raise HTTPException(502, str(e)) from e
    result = oas.analyze(s, spec, root, p.get("analyzer") or "auto", planned)
    src = s.get("source") or {}
    result["source_used"] = {"url": src.get("url") or (s.get("wso2") or {}).get("am_url"), "file": src.get("file"),
                             "wso2": (s.get("wso2") or {}).get("am_url")}.get(src.get("kind") or "url", "")
    result["attempts"] = log[-40:]
    return p, state, result


def preview(cid: str, body: PreviewIn = PreviewIn()):
    _, s = _server(cid)
    p, state, result = _analyze(s, body.allow_dcr)
    state.update(at=now(), api=result["api"], counts=result["counts"], source_used=result["source_used"])
    oas.save_state(p["id"], cid, state)
    publish("mcp.updated", {"id": cid})
    return result


def apply(cid: str, body: ApplyIn = ApplyIn()):
    _, s = _server(cid)
    p, state, result = _analyze(s, False)
    plan_cfg = s.get("plan") or {}
    wanted_sigs = set(body.signatures or [])
    created = []
    first = next_code(p["id"])  # antes de abrir la transacción: los siguientes se numeran aquí
    m = re.fullmatch(r"(.*?)(\d+)", first["code"])
    prefix, num, width = m.group(1), int(m.group(2)), len(m.group(2))
    with session() as conn:
        for g in result["groups"]:
            if body.tags is not None and g["tag"] not in body.tags:
                continue
            eps = [e for e in g["endpoints"] if e["state"] == "missing" and (not wanted_sigs or e["signature"] in wanted_sigs)]
            if not eps:
                continue
            code = f"{prefix}{num:0{width}d}"
            num += 1
            n = len(eps)
            title = f"API «{g['tag']}»: {eps[0]['summary'] or eps[0]['signature']}" if n == 1 else \
                f"API «{g['tag']}»: integrar {n} endpoints"
            t = insert_task(conn, {
                "project_id": p["id"], "code": code, "title": title[:300], "priority": body.priority or plan_cfg.get("priority") or "medium",
                "agent": plan_cfg.get("agent") or "", "sprint": body.sprint, "tags": ["openapi", g["tag"]],
                "description": oas.task_description(result["api"], g["tag"], eps, result["source_used"] or s["name"])})
            add_log(conn, project_id=p["id"], task_id=t["id"], kind="status", agent="Spec2Ship Project Assistant",
                    message=f"Tarea creada desde el contrato OpenAPI ({n} endpoint{'s' if n != 1 else ''})")
            subs = []
            for i, sub in enumerate(oas.subtasks(s, g["tag"], eps), 1):
                st = insert_task(conn, {"project_id": p["id"], "parent_id": t["id"], "code": f"{code}.{i}", "position": i,
                                        "title": sub["title"], "description": sub["description"], "agent": sub["agent"],
                                        "priority": t["priority"], "tags": ["openapi"], "sprint": body.sprint})
                subs.append(st)
            cx, hours = endpoints_classification(n)  # S2S-107: plan, complejidad y horas desde el principio
            t = attach_generated_plan(conn, t, subs, complexity=cx, hours=hours)
            for e in eps:
                state.setdefault("planned", {})[e["signature"]] = {"id": t["id"], "code": code, "at": now()}
            created.append({**t, "subtasks": subs, "endpoints": [e["signature"] for e in eps]})
    state["at"] = now()
    oas.save_state(p["id"], cid, state)
    for t in created:
        publish("task.created", {k: v for k, v in t.items() if k != "subtasks"})
        for st in t["subtasks"]:
            publish("task.created", st)
    report = None
    if created:
        from app.modules.tasks import qa_standards as standards
        oas_art = standards.standard_artifact_name(artifacts.project_prefix(p["id"]), "spec", f"openapi-{cid}", "md")
        report = artifacts.upsert(p["id"], oas_art, f"Contrato OpenAPI · {result['api']['title']}", "report",
                                  _report(result, created), tags=["openapi"])
        publish("openapi.planned", {"id": cid, "project_id": p["id"], "tasks": [t["code"] for t in created]})
    return {"created": [{"id": t["id"], "code": t["code"], "title": t["title"], "endpoints": t["endpoints"],
                         "subtasks": len(t["subtasks"])} for t in created],
            "artifact": report and report.get("name"), "counts": result["counts"]}


def _report(result: dict, created: list[dict]) -> str:
    c, api = result["counts"], result["api"]
    lines = [f"# Contrato OpenAPI · {api['title']}{' v' + api['version'] if api['version'] else ''}", "",
             f"- Origen: {result['source_used'] or '—'}",
             f"- Endpoints: {c['total']} · implementados {c['implemented']} · ya planificados {c['planned']} · "
             f"pendientes {c['missing']} · ignorados {c['ignored']}",
             f"- Carpetas revisadas: {', '.join(f'`{d}`' for d in result['scanned'])}", "", "## Tareas creadas", ""]
    for t in created:
        lines.append(f"- **{t['code']}** {t['title']} ({len(t['subtasks'])} subtareas): " + ", ".join(f"`{e}`" for e in t["endpoints"]))
    lines += ["", "## Estado por etiqueta", "", "| Etiqueta | Endpoint | Estado |", "| :--- | :--- | :--- |"]
    names = {"implemented": "implementado", "planned": "planificado", "missing": "pendiente", "ignored": "ignorado"}
    for g in result["groups"]:
        for e in g["endpoints"]:
            lines.append(f"| {g['tag']} | `{e['signature']}` | {names[e['state']]}{' · ' + e['task'] if e.get('task') else ''} |")
    return "\n".join(lines) + "\n"

