"""S2S-108: asignación automática de tareas por rol y estado del agente, y relevo de agentes deshabilitados.

Estados (GLOBAL_MULTI_AGENT_COORDINATION_STANDARD, core-rules/06):
- activo: habilitado y con actividad en los últimos `ACTIVE_WINDOW_S` segundos (cualquier llamada a Spec2Ship);
- inactivo: habilitado, sin actividad reciente;
- deshabilitado: en `disabled_agents` (Agentes → desactivar). Nunca recibe tareas.

Elección (`choose_agent`): (1) activo con el rol requerido y menos tareas abiertas; (2) si los del rol están inactivos,
el activo disponible (sin tarea en curso; si no hay, el de menos carga); (3) sin ninguno activo, el inactivo con el rol;
(4) si no, sin asignar.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

ACTIVE_WINDOW_S = 1800
DEFAULT_ROLE = "developer"
SENDER = "Spec2Ship"

_DOC = re.compile(r"(^|/)(docs?/|readme|changelog|contributing|license)|\.(md|mdx|rst|txt)$", re.I)
_OPS = re.compile(r"(^|/)(\.github/|\.gitlab-ci|dockerfile|docker-compose|helm/|k8s/|deploy|install|start\.|stop\.)"
                  r"|\.(ps1|sh|bat|ya?ml)$", re.I)
_TEST = re.compile(r"(^|/)(tests?/|__tests__/|e2e/|test_[^/]+$)|[._-](test|spec)\.[a-z]+$", re.I)
_TITLE = [
    ("docs", re.compile(r"\b(documentaci[oó]n|documentation|readme|changelog|gu[ií]a de usuario)\b", re.I)),
    ("devops", re.compile(r"\b(ci|cd|pipeline|despliegue|deploy\w*|instalador\w*|installer\w*|workflow de github)\b", re.I)),
    ("tester", re.compile(r"\b(qa|regresi[oó]n|pruebas e2e|plan de pruebas|test plan)\b", re.I)),
    ("researcher", re.compile(r"\b(investiga\w*|research|spike|decisi[oó]n de producto)\b", re.I)),
    ("designer", re.compile(r"\b(maqueta\w*|mockup|dise[nñ]o (de )?ui|ux)\b", re.I)),
]


def infer_role(task_type: Optional[str], title: str = "", paths: Iterable[str] = ()) -> str:
    """Rol que necesita una tarea cuando nadie lo indicó. Los archivos mandan: si todos son de un área (documentación,
    CI/instalación o pruebas), ese rol; si no hay archivos, el título; si no, `developer` (todos los tipos de tarea
    actuales —feature, modification, bugfix, refactor— son de implementación)."""
    paths = [p.strip().strip("`") for p in paths if p and p.strip()]
    if paths:
        for role, rx in (("docs", _DOC), ("devops", _OPS), ("tester", _TEST)):
            if all(rx.search(p) for p in paths):
                return role
        return DEFAULT_ROLE
    for role, rx in _TITLE:
        if rx.search(title or ""):
            return role
    return DEFAULT_ROLE


def task_role(t: dict) -> str:
    if t.get("required_role"):
        return t["required_role"]
    scope = [s.get("path", "") for s in (t.get("technical_scope") or []) if isinstance(s, dict)]
    return infer_role(t.get("task_type"), t.get("title") or "", [*(t.get("files") or []), *scope])


def _age_s(iso: Optional[str]) -> Optional[int]:
    if not iso:
        return None
    try:
        return int((datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds())
    except ValueError:
        return None


def agent_states(conn) -> list[dict[str, Any]]:
    """Agentes configurados con su estado, roles y carga (tareas raíz abiertas; `busy` si tiene alguna en curso)."""
    from app.core import settings
    from app.modules.agents.service import INTERNAL_AGENTS, configured
    from app.modules.tasks.repository import rows

    disabled = set(settings.load().get("disabled_agents", []))
    seen = {r["name"]: r for r in rows(conn.execute("SELECT name, last_seen FROM agents"))}
    load = {r["agent"]: r for r in rows(conn.execute(
        "SELECT agent, COUNT(*) n, SUM(CASE WHEN status='in_progress' THEN 1 ELSE 0 END) busy FROM tasks "
        "WHERE agent!='' AND parent_id IS NULL AND deleted_at IS NULL AND status!='done' GROUP BY agent"))}
    out = []
    for a in configured():
        name = a["name"]
        if name in INTERNAL_AGENTS:  # S2S-111: identidades internas, nunca reciben tareas
            continue
        age = _age_s((seen.get(name) or {}).get("last_seen"))
        state = "disabled" if name in disabled else ("active" if age is not None and age < ACTIVE_WINDOW_S else "inactive")
        lr = load.get(name) or {}
        out.append({"name": name, "roles": list(a.get("roles") or []), "state": state, "age_s": age,
                    "load": int(lr.get("n") or 0), "busy": bool(lr.get("busy"))})
    return out


def agent_state(conn, name: str) -> str:
    return next((a["state"] for a in agent_states(conn) if a["name"] == name), "inactive")


def choose_agent(conn, role: str, exclude: Iterable[str] = ()) -> tuple[Optional[str], str]:
    """Agente al que asignar una tarea que necesita `role`, y el motivo (para el log y el aviso)."""
    exclude = set(exclude)
    cands = [a for a in agent_states(conn) if a["state"] != "disabled" and a["name"] not in exclude]
    by_load = lambda a: (a["load"], a["busy"], a["age_s"] if a["age_s"] is not None else 10**9, a["name"])  # noqa: E731
    with_role = [a for a in cands if role in a["roles"]]
    active_role = [a for a in with_role if a["state"] == "active"]
    if active_role:
        a = min(active_role, key=by_load)
        return a["name"], f"agente activo con el rol {role} y menos carga ({a['load']} tareas abiertas)"
    active = [a for a in cands if a["state"] == "active"]
    if active:
        free = [a for a in active if not a["busy"]]
        a = min(free or active, key=by_load)
        why = "sin tarea en curso" if free else f"el de menos carga ({a['load']} tareas abiertas)"
        lead = (f"los agentes con el rol {role} están inactivos" if with_role else f"ningún agente tiene el rol {role}")
        return a["name"], f"{lead}; asignada al agente activo disponible ({why})"
    if with_role:
        a = min(with_role, key=by_load)
        return a["name"], f"no hay agentes activos; asignada al agente inactivo con el rol {role} (la verá en su siguiente turno)"
    return None, f"no hay ningún agente habilitado activo ni con el rol {role}"


def auto_assign_enabled() -> bool:
    from app.core import settings
    return bool(settings.load().get("auto_assign", True))


def auto_assign(conn, t: dict, actor: str = "") -> dict:
    """Asigna `t` si no tiene agente (S2S-108 · CA-01 a CA-04). Deja log del motivo y avisa al agente por su buzón."""
    if t.get("agent") or t.get("parent_id") or t.get("status") == "done" or not auto_assign_enabled():
        return t
    from app.modules.tasks.service import add_log, get_task_or_404
    role = task_role(t)
    name, reason = choose_agent(conn, role)
    ref = t.get("code") or f"#{t['id']}"
    if not name:
        add_log(conn, project_id=t["project_id"], task_id=t["id"], kind="note", level="warn", agent=actor,
                message=f"Sin asignar: {reason}", data={"auto_assign": True, "role": role})
        return t
    conn.execute("UPDATE tasks SET agent=? WHERE id=?", (name, t["id"]))
    add_log(conn, project_id=t["project_id"], task_id=t["id"], kind="decision", agent=actor or SENDER,
            message=f"Asignada a {name}: {reason}", data={"auto_assign": True, "to": name, "role": role, "reason": reason})
    _notify(conn, name, t, f"Te he asignado {ref} · {t['title']} ({reason}). Cuando te toque según `orch next`, "
                           f"revisa su plan y, si está aprobado, empiézala con `orch claim {ref}`.")
    return get_task_or_404(conn, t["id"])


def _notify(conn, name: str, t: dict, body: str) -> None:
    from app.modules.agents.service import create_message
    create_message(conn, body=body, sender=SENDER, recipient=name, task_id=t["id"], project_id=t["project_id"])


def reassign_from_disabled(names: Optional[Iterable[str]] = None, actor: str = "") -> list[dict]:
    """Reasigna las tareas sin terminar de los agentes deshabilitados (S2S-108 · CA-07). Con `names`, solo las de esos.
    El plan, la aprobación, las subtareas y las reservas de archivos pasan con la tarea. Devuelve las reasignadas."""
    from app.core import settings
    from app.core.events import publish
    from app.modules.tasks.repository import rows, session
    from app.modules.tasks.service import add_log, get_task_or_404

    disabled = set(settings.load().get("disabled_agents", []))
    targets = disabled & set(names) if names is not None else disabled
    if not targets:
        return []
    moved: list[dict] = []
    with session() as conn:
        marks = ",".join("?" * len(targets))
        found = rows(conn.execute(
            f"SELECT * FROM tasks WHERE agent IN ({marks}) AND parent_id IS NULL AND deleted_at IS NULL AND status!='done' "
            "ORDER BY id", tuple(sorted(targets))))
        for t in found:
            old, role = t["agent"], task_role(t)
            ref = t.get("code") or f"#{t['id']}"
            name, reason = choose_agent(conn, role, exclude=disabled)
            if not name:
                add_log(conn, project_id=t["project_id"], task_id=t["id"], kind="note", level="warn", agent=actor or SENDER,
                        message=f"{old} está deshabilitado y la tarea no se pudo reasignar: {reason}")
                continue
            conn.execute("UPDATE tasks SET agent=? WHERE id=?", (name, t["id"]))
            conn.execute("UPDATE tasks SET agent=? WHERE parent_id=? AND agent=? AND status!='done' AND deleted_at IS NULL",
                         (name, t["id"], old))
            add_log(conn, project_id=t["project_id"], task_id=t["id"], kind="handoff", agent=actor or SENDER,
                    message=f"{old} → {name}: {old} está deshabilitado; {reason}",
                    data={"from": old, "to": name, "reason": "agente deshabilitado", "auto_assign": True,
                          "files": t.get("files") or []})
            pending = conn.execute("SELECT COUNT(*) FROM tasks WHERE parent_id=? AND status!='done' AND deleted_at IS NULL",
                                   (t["id"],)).fetchone()[0]
            state = f"en estado {t['status']}" + (f", {pending} subtareas abiertas" if pending else "")
            _notify(conn, name, t, f"Heredas {ref} · {t['title']} de {old}, que está deshabilitado ({state}). Revisa su "
                                   "estado y su log: si está incompleta es tuya. Decide qué terminar primero con "
                                   "`orch next` (prioridad, complejidad y dependencias). Sus archivos siguen reservados "
                                   "para esta tarea.")
            moved.append(get_task_or_404(conn, t["id"]))
    for t in moved:
        publish("task.updated", t)
    return moved
