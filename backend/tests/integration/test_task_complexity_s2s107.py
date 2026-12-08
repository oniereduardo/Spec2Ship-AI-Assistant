"""S2S-107: complejidad de la tarea, plan obligatorio para las tareas del agente y aprobación por complejidad."""
import pytest

from app.db.upgrade import initial_complexity
from app.modules.tasks.service import hours_warning

PANEL = {"X-Orchestrator-Client": "mission-control"}
CLI = {"X-Orchestrator-Client": "orch-cli", "X-Orchestrator-Agent": "Claude Code"}

PLAN = """## 1. Ficha de la Tarea

- **Código y Título:** `{code}` — Paginar pedidos
- **Tipo:** `Nueva Funcionalidad`
- **Estimación, Complejidad y Prioridad:** {hours} h · Complejidad **{cx}** · Prioridad **{prio}**
- **Objetivo / Valor:** listas largas sin bloquear el panel.
- **Dependencias / Prerrequisitos:** ninguna.

## 3. Criterios de Aceptación Verificables

- `CA-01 [Flujo Principal]: Dado un listado, cuando se pide la página 2, entonces llegan 20 pedidos.`
"""


@pytest.fixture(autouse=True)
def _policy_high(client):
    prev = client.get("/api/settings").json().get("plan_review", "high")
    client.patch("/api/settings", json={"plan_review": "high"})
    yield
    client.patch("/api/settings", json={"plan_review": prev})


def _agent_task(client, code, *, cx="Alta", prio="Media", hours=8, **extra):
    body = {"project_id": "alpha", "code": code, "title": "Paginar pedidos", "agent": "Claude Code",
            "complexity": extra.pop("complexity", None) or cx.lower().replace("í", "i"),
            "priority": extra.pop("priority", None) or {"Media": "medium", "Baja": "low", "Alta": "high"}.get(prio, "medium"),
            "plan": PLAN.format(code=code, hours=hours, cx=cx, prio=prio), **extra}
    return client.post("/api/tasks", json=body, headers=CLI)


def test_ca01_agent_task_with_plan_lands_in_planning_and_waits_by_complexity(client):
    r = _agent_task(client, "CX-101", cx="Alta", prio="Baja", hours=8)
    assert r.status_code in (200, 201), r.text
    t = r.json()
    assert (t["status"], t["complexity"], t["priority"], t["estimated_hours"]) == ("planning", "high", "low", 8.0)
    assert t["review_state"] == "pending_review"  # complejidad alta aunque la prioridad sea baja
    assert "Complejidad **Alta**" in t["plan"] and not t.get("warnings")


def test_ca02_agent_task_without_plan_or_complexity_is_rejected_but_panel_is_free(client):
    r = client.post("/api/tasks", json={"project_id": "alpha", "title": "Sin plan", "priority": "high"}, headers=CLI)
    assert r.status_code == 422
    assert "plan" in r.json()["detail"] and "complejidad" in r.json()["detail"]
    r = client.post("/api/tasks", json={"project_id": "alpha", "title": "Sin prioridad", "complexity": "low",
                                        "plan": "1. Paso"}, headers=CLI)
    assert r.status_code == 422 and "prioridad" in r.json()["detail"]
    r = client.post("/api/tasks", json={"project_id": "alpha", "title": "Desde el panel"}, headers=PANEL)
    assert r.status_code == 201 and r.json()["complexity"] == "medium" and r.json()["status"] == "pending"
    # Las subtareas de un agente no necesitan plan propio: son pasos del plan de su tarea
    parent = r.json()["id"]
    sub = client.post("/api/tasks", json={"project_id": "alpha", "title": "Paso 1", "parent_id": parent}, headers=CLI)
    assert sub.status_code == 201


def test_ca02_agent_plan_must_state_complexity(client):
    t = client.post("/api/tasks", json={"project_id": "alpha", "title": "Del panel"}, headers=PANEL).json()
    r = client.post(f"/api/tasks/{t['id']}/plan", json={"plan": "1. Hacer", "agent": "Claude Code"}, headers=CLI)
    assert r.status_code == 422 and "complejidad" in r.json()["detail"]
    r = client.post(f"/api/tasks/{t['id']}/plan", json={"plan": "1. Hacer", "agent": "Claude Code", "complexity": "low"},
                    headers=CLI)
    assert r.status_code == 200 and r.json()["complexity"] == "low" and r.json()["review_state"] == ""


def test_ca03_review_depends_on_complexity_not_priority(client):
    low_prio_high_cx = client.post("/api/tasks", json={"project_id": "alpha", "title": "a", "priority": "low",
                                                       "complexity": "high"}).json()
    crit_prio_low_cx = client.post("/api/tasks", json={"project_id": "alpha", "title": "b", "priority": "critical",
                                                       "complexity": "low"}).json()
    for t in (low_prio_high_cx, crit_prio_low_cx):
        client.post(f"/api/tasks/{t['id']}/plan", json={"plan": "1. Hacer", "agent": "Claude Code"})
    assert client.get(f"/api/tasks/{low_prio_high_cx['id']}").json()["review_state"] == "pending_review"
    assert client.get(f"/api/tasks/{crit_prio_low_cx['id']}").json()["review_state"] == ""
    # La ficha del plan puede cambiar la complejidad: si sube a crítica, pasa a necesitar aprobación
    client.post(f"/api/tasks/{crit_prio_low_cx['id']}/plan", json={
        "plan": PLAN.format(code="X", hours=20, cx="Crítica", prio="Urgente"), "agent": "Claude Code"})
    t = client.get(f"/api/tasks/{crit_prio_low_cx['id']}").json()
    assert (t["complexity"], t["priority"], t["review_state"]) == ("critical", "critical", "pending_review")


def test_ca04_no_task_starts_without_plan(client):
    t = client.post("/api/tasks", json={"project_id": "alpha", "title": "Sin plan", "priority": "low",
                                        "complexity": "low"}).json()
    r = client.post("/api/actions/claim", json={"task_id": t["id"], "agent": "Claude Code"}, headers=CLI)
    assert r.status_code == 409 and "plan" in r.json()["detail"]
    r = client.patch(f"/api/tasks/{t['id']}", json={"status": "in_progress"}, headers=CLI)
    assert r.status_code == 409
    # Desde el panel el usuario puede mover la tarjeta igualmente
    assert client.patch(f"/api/tasks/{t['id']}", json={"status": "in_progress"}, headers=PANEL).status_code == 200
    # Con plan (y sin necesitar aprobación por ser de complejidad baja) el agente ya puede empezar
    t2 = client.post("/api/tasks", json={"project_id": "alpha", "title": "Con plan", "complexity": "low"}).json()
    client.post(f"/api/tasks/{t2['id']}/plan", json={"plan": "1. Hacer", "agent": "Claude Code"})
    r = client.post("/api/actions/claim", json={"task_id": t2["id"], "agent": "Claude Code"}, headers=CLI)
    assert r.status_code == 200 and r.json()["status"] == "in_progress"


def test_ca06_hours_out_of_range_are_accepted_with_a_warning(client):
    t = client.post("/api/tasks", json={"project_id": "alpha", "title": "Larga", "complexity": "medium",
                                        "estimated_hours": 12}).json()
    assert t["estimated_hours"] == 12 and any("2–6 h" in w for w in t["warnings"])
    logs = client.get(f"/api/tasks/{t['id']}").json()["logs"]
    assert any(lg["level"] == "warn" and "fuera del rango" in lg["message"] for lg in logs)
    ok = client.patch(f"/api/tasks/{t['id']}", json={"complexity": "high"}).json()
    assert not ok.get("warnings")
    assert hours_warning("low", 2) is None and hours_warning("medium", 2) is None
    assert "divide la tarea" in hours_warning("critical", 60)


def test_ca08_initial_complexity_keeps_the_approval_of_open_tasks():
    # Abiertas: no cambian su necesidad de aprobación (antes dependía de la prioridad)
    assert initial_complexity("pending", "critical", 1.5) == "high"
    assert initial_complexity("in_progress", "high", None) == "high"
    assert initial_complexity("planning", "low", 30) == "medium"
    assert initial_complexity("pending", "medium", None) == "medium"
    # Cerradas: según sus horas
    assert initial_complexity("done", "low", 30) == "critical"
    assert initial_complexity("done", "critical", 1) == "low"
    assert initial_complexity("done", "high", None) == "high"


def test_ca08_missing_column_is_added_and_backfilled(tmp_path):
    import sqlite3

    from sqlalchemy import CheckConstraint, MetaData, create_engine

    from app.db.models import Base
    from app.db.upgrade import add_missing_columns

    md = MetaData()
    for table in Base.metadata.sorted_tables:
        table.to_metadata(md)
    tasks = md.tables["tasks"]
    tasks._columns.remove(tasks.c.complexity)
    for c in list(tasks.constraints):
        if isinstance(c, CheckConstraint) and "complexity" in str(c.sqltext):
            tasks.constraints.remove(c)
    db = tmp_path / "old.db"
    eng = create_engine(f"sqlite:///{db}")
    md.create_all(eng)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO projects(id,name,path,created_at,updated_at) VALUES('p','p','/tmp/p','x','x')")
    for status, prio, hours in (("pending", "critical", 1.5), ("done", "low", 30), ("pending", "low", None)):
        con.execute("INSERT INTO tasks(project_id,title,status,priority,estimated_hours,created_at,updated_at)"
                    " VALUES('p','t',?,?,?,'x','x')", (status, prio, hours))
    con.commit()
    con.close()
    with eng.begin() as conn:
        assert add_missing_columns(conn) == ["tasks.complexity"]
    with eng.begin() as conn:
        assert add_missing_columns(conn) == []  # idempotente
    got = [r[0] for r in sqlite3.connect(db).execute("SELECT complexity FROM tasks ORDER BY id")]
    assert got == ["high", "critical", "low"]


def test_ca05_next_task_follows_priority_then_complexity(client):
    client.post("/api/projects", json={"id": "nx-shop", "name": "nx", "path": "/tmp/nx-shop-s2s107"})

    def mk(title, prio, cx, **extra):
        t = client.post("/api/tasks", json={"project_id": "nx-shop", "title": title, "priority": prio,
                                            "complexity": cx, **extra}).json()
        if extra.get("status") != "done":
            client.post(f"/api/tasks/{t['id']}/plan", json={"plan": "1. Hacer", "agent": "Claude Code"})
        return t

    low = mk("baja", "low", "critical")
    med_simple = mk("media simple", "medium", "low")
    med_complex = mk("media compleja", "medium", "medium")
    crit_waiting = mk("crítica que espera aprobación", "critical", "critical")  # complejidad crítica → revisión
    high_blocked = mk("alta bloqueada", "high", "low")
    client.post(f"/api/tasks/{high_blocked['id']}/deps", json={"depends_on_id": low["id"]})

    r = client.get("/api/tasks/next", params={"project_id": "nx-shop"}).json()
    assert r["task"]["id"] == med_complex["id"]  # a igual prioridad (media), primero la de mayor complejidad
    assert r["skipped"]["awaiting_review"] == [f"#{crit_waiting['id']}"]
    assert r["skipped"]["blocked"] == [f"#{high_blocked['id']}"]

    ordered = client.get("/api/tasks", params={"project_id": "nx-shop", "order": "priority"}).json()
    assert [t["id"] for t in ordered] == [crit_waiting["id"], high_blocked["id"], med_complex["id"],
                                         med_simple["id"], low["id"]]
    # Con agent: solo las suyas o sin asignar
    client.patch(f"/api/tasks/{med_complex['id']}", json={"agent": "Antigravity"})
    r = client.get("/api/tasks/next", params={"project_id": "nx-shop", "agent": "Claude Code"}).json()
    assert r["task"]["id"] == med_simple["id"]
