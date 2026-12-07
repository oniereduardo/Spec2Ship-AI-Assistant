"""Resumen para el Dashboard: todas las cifras salen del estado actual (tareas, tests, red, conectores)."""
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter

from app.core.config import PROJECTS_DIR
from .repository import session, rows
from app.modules.integrations.mcps_service import _load_registry, _public


COLUMN = {"pending": "planning", "planning": "planning", "in_progress": "implementation", "testing": "testing", "done": "done"}
PRIO = {"critical": 4, "high": 3, "medium": 2, "low": 1}
MES_CORTO = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
PHASE_META = [
    ("pending", "Pendiente"),
    ("planning", "Planificación"),
    ("in_progress", "Implementación"),
    ("testing", "Pruebas / QA"),
]
CREATED_STATUS_RE = re.compile(r"estado\s+(pending|planning|in_progress|testing|done)\b")


def _parse_dt(iso: Optional[str]) -> Optional[datetime]:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _week_key(dt: datetime) -> str:
    y, w, _ = dt.isocalendar()
    return f"{y}-W{w:02d}"


def _build_history(conn, ids: list[str], now: datetime, n_weeks: int = 8) -> dict:
    ph = ",".join("?" * len(ids))
    # Lunes de la semana actual (UTC) y ventana de `n_weeks` semanas hacia atrás.
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    starts = [monday - timedelta(weeks=i) for i in range(n_weeks - 1, -1, -1)]
    buckets = {
        _week_key(s): {
            "week": _week_key(s),
            "label": f"{s.day} {MES_CORTO[s.month - 1]}",
            "closed": 0,
            "failed_tests": 0,
            "total_tests": 0,
        }
        for s in starts
    }
    since_iso = starts[0].isoformat(timespec="seconds")

    # 1. Tareas cerradas por semana (raíz, no borradas)
    for r in conn.execute(
        f"SELECT completed_at FROM tasks WHERE parent_id IS NULL AND deleted_at IS NULL "
        f"AND status='done' AND completed_at IS NOT NULL AND completed_at>=? AND project_id IN ({ph})",
        (since_iso, *ids),
    ):
        dt = _parse_dt(r["completed_at"])
        if dt and (k := _week_key(dt)) in buckets:
            buckets[k]["closed"] += 1

    # 2. Tests fallidos por semana
    for r in conn.execute(
        f"SELECT r.status, r.created_at FROM test_runs r JOIN tasks t ON t.id=r.task_id "
        f"WHERE t.deleted_at IS NULL AND r.created_at>=? AND t.project_id IN ({ph})",
        (since_iso, *ids),
    ):
        dt = _parse_dt(r["created_at"])
        if dt and (k := _week_key(dt)) in buckets:
            buckets[k]["total_tests"] += 1
            if r["status"] in ("failed", "error"):
                buckets[k]["failed_tests"] += 1

    # 3. Tiempo medio por fase a partir de los logs kind='status'
    logs_by_task: dict[int, list[dict]] = defaultdict(list)
    for l in rows(conn.execute(
        f"""SELECT l.task_id, l.message, l.data, l.created_at, t.created_at task_created_at
            FROM task_logs l JOIN tasks t ON t.id=l.task_id
            WHERE l.kind='status' AND t.deleted_at IS NULL AND t.parent_id IS NULL AND t.project_id IN ({ph})
            ORDER BY l.task_id, l.created_at, l.id""", ids
    )):
        logs_by_task[l["task_id"]].append(l)

    durations: dict[str, list[float]] = defaultdict(list)
    for _tid, seq in logs_by_task.items():
        cur_phase: Optional[str] = None
        cur_dt: Optional[datetime] = None
        for idx, l in enumerate(seq):
            dt = _parse_dt(l["created_at"])
            if not dt:
                continue
            data = l.get("data") or {}
            fr, to = data.get("from"), data.get("to")
            if fr and to:
                if cur_dt is None and idx == 0:
                    start_dt = _parse_dt(l.get("task_created_at"))
                    if start_dt and dt >= start_dt and fr != "done":
                        durations[fr].append((dt - start_dt).total_seconds() / 3600.0)
                elif cur_dt is not None and dt >= cur_dt:
                    phase = cur_phase or fr
                    if phase and phase != "done":
                        durations[phase].append((dt - cur_dt).total_seconds() / 3600.0)
                cur_phase, cur_dt = to, dt
            else:
                m = CREATED_STATUS_RE.search(l.get("message") or "")
                cur_phase = m.group(1) if m else "pending"
                cur_dt = dt

    phase_avg = []
    for phase, label in PHASE_META:
        ds = durations.get(phase, [])
        avg = round(sum(ds) / len(ds), 1) if ds else None
        phase_avg.append({"phase": phase, "label": label, "avg_hours": avg, "samples": len(ds)})

    return {"weeks": list(buckets.values()), "phase_avg": phase_avg}


def _ids(conn, projects: Optional[str]) -> list[str]:
    all_ids = [r["id"] for r in rows(conn.execute("SELECT id FROM projects ORDER BY name"))]
    if not projects:
        return all_ids
    wanted = [p for p in projects.split(",") if p]
    return [p for p in all_ids if p in wanted]


def dashboard(projects: Optional[str] = None):
    now = datetime.now(timezone.utc)
    with session() as conn:
        ids = _ids(conn, projects)
        if not ids:
            return {"kpis": {}, "projects": [], "attention": [], "events": [], "history": {"weeks": [], "phase_avg": []}}
        ph = ",".join("?" * len(ids))
        tasks = rows(conn.execute(f"SELECT * FROM tasks WHERE parent_id IS NULL AND deleted_at IS NULL AND project_id IN ({ph})", ids))
        # Último test por tarea raíz (incluye los de sus subtareas).
        last_tests = {}
        for r in rows(conn.execute(
                f"""SELECT COALESCE(t.parent_id, t.id) root, r.status, r.passed, r.failed, r.created_at
                    FROM test_runs r JOIN tasks t ON t.id = r.task_id WHERE t.deleted_at IS NULL AND t.project_id IN ({ph})
                    ORDER BY r.created_at""", ids)):
            last_tests[r["root"]] = r
        subs = {r["parent_id"]: (r["n"], r["d"] or 0) for r in conn.execute(
            f"SELECT parent_id, COUNT(*) n, SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) d FROM tasks WHERE parent_id IS NOT NULL AND deleted_at IS NULL AND project_id IN ({ph}) GROUP BY parent_id", ids)}
        blocked_deps: dict[int, list[dict]] = {}
        for r in rows(conn.execute(
                f"""SELECT d.task_id, dep.id, dep.code, dep.title
                    FROM task_deps d
                    JOIN tasks t ON t.id = d.task_id
                    JOIN tasks dep ON dep.id = d.depends_on_id
                    WHERE t.deleted_at IS NULL AND t.status != 'done'
                      AND dep.deleted_at IS NULL AND dep.status != 'done'
                      AND t.project_id IN ({ph})
                    ORDER BY dep.id""", ids)):
            blocked_deps.setdefault(r["task_id"], []).append({"id": r["id"], "code": r["code"], "title": r["title"]})
        nodes = rows(conn.execute(f"SELECT project_id, status FROM graph_nodes WHERE type='use_case' AND project_id IN ({ph})", ids))
        edges = rows(conn.execute(
            f"""SELECT a.project_id pa, b.project_id pb FROM graph_edges e JOIN graph_nodes a ON a.id=e.source
                JOIN graph_nodes b ON b.id=e.target WHERE e.type='cross_project_link'"""))
        events = rows(conn.execute(
            f"""SELECT l.message, l.kind, l.level, l.agent, l.created_at, l.project_id, t.code, t.id task_id
                FROM task_logs l LEFT JOIN tasks t ON t.id = l.task_id WHERE l.project_id IN ({ph})
                ORDER BY l.created_at DESC, l.id DESC LIMIT 8""", ids))
        last_act = {r["project_id"]: r["m"] for r in conn.execute(
            f"SELECT project_id, MAX(created_at) m FROM task_logs WHERE project_id IN ({ph}) GROUP BY project_id", ids)}
        names = {r["id"]: r for r in rows(conn.execute(f"SELECT * FROM projects WHERE id IN ({ph})", ids))}
        history = _build_history(conn, ids, now)

    def failing(t):
        r = last_tests.get(t["id"])
        return t["status"] != "done" and r and r["status"] in ("failed", "error")

    def col_counts(ts):
        c = {"planning": 0, "implementation": 0, "testing": 0, "done": 0}
        for t in ts:
            c[COLUMN[t["status"]]] += 1
        return c

    active = [t for t in tasks if t["status"] != "done"]
    fails = [t for t in tasks if failing(t)]
    uc_done = sum(1 for n in nodes if n["status"] in ("implemented", "tested"))
    oldest = min((t["created_at"] for t in active), default=None)
    kpis = {
        "columns": col_counts(tasks), "total": len(tasks), "active": len(active),
        "failing": [{"id": t["id"], "code": t["code"], "title": t["title"]} for t in fails],
        "uc_done": uc_done, "uc_total": len(nodes), "oldest_open": oldest,
    }

    per_project = []
    for pid in ids:
        pt = [t for t in tasks if t["project_id"] == pid]
        pn = [n for n in nodes if n["project_id"] == pid]
        cur = sorted([t for t in pt if t["status"] in ("in_progress", "testing")],
                     key=lambda t: (PRIO.get(t["priority"], 0), t["updated_at"]), reverse=True)
        pdir = PROJECTS_DIR / pid
        docs = sum(1 for f in pdir.rglob("*.md") if "artifacts" not in f.parts) if pdir.is_dir() else 0
        arts = len(list((pdir / "artifacts").glob("*.md"))) if (pdir / "artifacts").is_dir() else 0
        per_project.append({
            "id": pid, "name": names[pid]["name"], "stack": names[pid]["stack"], "path": names[pid]["path"],
            "columns": col_counts(pt), "total": len(pt),
            "uc_done": sum(1 for n in pn if n["status"] in ("implemented", "tested")), "uc_total": len(pn),
            "failing": sum(1 for t in pt if failing(t)),
            "urgent": sum(1 for t in pt if t["priority"] == "critical" and t["status"] != "done"),
            "blocked": sum(1 for t in pt if t["status"] != "done" and ("blocked" in (t["tags"] or []) or blocked_deps.get(t["id"]))),
            "integrations": sum(1 for e in edges if pid in (e["pa"], e["pb"])),
            "current": ({"id": cur[0]["id"], "code": cur[0]["code"], "title": cur[0]["title"], "status": cur[0]["status"],
                         "subtasks": subs.get(cur[0]["id"], (0, 0))} if cur else None),
            "last_activity": max(
                (x for x in (last_act.get(pid), max((t["updated_at"] for t in pt if t["updated_at"]), default=None)) if x is not None),
                default=None,
            ),
            "docs": docs, "artifacts": arts,
        })

    attention = []
    for t in fails:
        r = last_tests[t["id"]]
        attention.append({"kind": "TEST", "task_id": t["id"], "project_id": t["project_id"], "title": t["title"],
                          "sub": f"{t['code'] or '#' + str(t['id'])} · {r['failed']} fallido{'s' if r['failed'] != 1 else ''} en la última ejecución"})
    for t in tasks:
        if t.get("review_state") == "pending_review" and t["status"] != "done":
            attention.append({"kind": "APROBAR", "task_id": t["id"], "project_id": t["project_id"], "title": t["title"],
                              "sub": f"{t['code'] or '#' + str(t['id'])} · plan listo para revisar"})
    with session() as conn:
        for m in rows(conn.execute(
                f"SELECT m.*, t.code, t.title FROM messages m LEFT JOIN tasks t ON t.id=m.task_id WHERE m.recipient='Usuario' "
                f"AND m.read_at IS NULL AND (m.project_id IN ({ph}) OR m.project_id IS NULL) ORDER BY m.created_at DESC LIMIT 10", ids)):
            attention.append({"kind": "MENSAJE", "task_id": m["task_id"], "project_id": m["project_id"],
                              "title": m["body"].splitlines()[0][:120],
                              "sub": f"{m['sender']}{' · ' + (m['code'] or '#' + str(m['task_id'])) if m['task_id'] else ''} · te escribió"})
    for t in tasks:
        if t["status"] == "done":
            continue
        deps = blocked_deps.get(t["id"]) or []
        has_tag = "blocked" in (t["tags"] or [])
        if deps or has_tag:
            ref = t["code"] or "#" + str(t["id"])
            if deps:
                by_txt = ", ".join(d["code"] or f"#{d['id']}" for d in deps[:3]) + (f" +{len(deps) - 3}" if len(deps) > 3 else "")
                sub = f"{ref} · bloqueada por {by_txt}"
            else:
                sub = f"{ref} · tiene subtareas bloqueadas"
            attention.append({"kind": "BLOQUEADA", "task_id": t["id"], "project_id": t["project_id"], "title": t["title"], "sub": sub})
    for srv in _load_registry().get("servers", []):
        pub = _public(srv)
        if pub["status"] != "active":
            attention.append({"kind": "CONECTOR", "mcp_id": srv["id"], "project_id": None,
                              "title": f"{srv['name']} inactivo", "sub": pub["status_detail"]})

    return {"generated_at": now.isoformat(timespec="seconds"), "kpis": kpis, "projects": per_project,
            "attention": attention, "events": events, "history": history}
