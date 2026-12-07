"""Históricos del dashboard: tareas cerradas por semana, tiempo medio por fase y tests fallidos por semana."""
import json
from datetime import datetime, timedelta, timezone

from app.db import get_conn


def test_dashboard_history_metrics(client, root):
    now = datetime.now(timezone.utc)
    iso = lambda dt: dt.isoformat(timespec="seconds")  # noqa: E731

    pdir = root / "repos" / "hist-demo"
    pdir.mkdir(parents=True, exist_ok=True)
    assert client.post("/api/projects", json={"id": "hist-demo", "name": "Hist Demo", "path": str(pdir)}).status_code in (200, 201)

    t1 = client.post("/api/tasks", json={"project_id": "hist-demo", "code": "HI-1", "title": "Histórico 1"}).json()
    t2 = client.post("/api/tasks", json={"project_id": "hist-demo", "code": "HI-2", "title": "Histórico 2"}).json()

    # Colocar transiciones de fase controladas en task_logs (planning 2 h, in_progress 4 h, testing 1 h)
    t_start = now - timedelta(hours=8)
    with get_conn() as conn:
        conn.execute("DELETE FROM task_logs WHERE task_id=?", (t1["id"],))
        conn.execute("UPDATE tasks SET status='done', completed_at=? WHERE id=?", (iso(now - timedelta(seconds=30)), t1["id"]))
        conn.execute("UPDATE tasks SET status='done', completed_at=? WHERE id=?", (iso(now - timedelta(days=7)), t2["id"]))
        entries = [
            (t_start, "Tarea creada en estado planning", {}),
            (t_start + timedelta(hours=2), "Estado: planning → in_progress", {"from": "planning", "to": "in_progress"}),
            (t_start + timedelta(hours=6), "Estado: in_progress → testing", {"from": "in_progress", "to": "testing"}),
            (t_start + timedelta(hours=7), "Estado: testing → done", {"from": "testing", "to": "done"}),
        ]
        for dt, msg, data in entries:
            conn.execute(
                "INSERT INTO task_logs(project_id,task_id,kind,level,agent,message,data,source,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                ("hist-demo", t1["id"], "status", "info", "Claude Code", msg, json.dumps(data), "test", iso(dt)),
            )

    # Registrar 2 tests fallidos esta semana y 1 en verde
    client.post(f"/api/tasks/{t1['id']}/tests", json={"status": "failed", "passed": 5, "failed": 1})
    client.post(f"/api/tasks/{t1['id']}/tests", json={"status": "error", "passed": 0, "failed": 1})
    client.post(f"/api/tasks/{t1['id']}/tests", json={"status": "passed", "passed": 6, "failed": 0})

    dash = client.get("/api/dashboard", params={"projects": "hist-demo"}).json()
    hist = dash["history"]
    assert len(hist["weeks"]) == 8
    # Última semana: 1 tarea cerrada y 2 tests fallidos; semana anterior: 1 tarea cerrada
    assert hist["weeks"][-1]["closed"] >= 1
    assert hist["weeks"][-2]["closed"] >= 1
    assert hist["weeks"][-1]["failed_tests"] >= 2

    by_phase = {p["phase"]: p for p in hist["phase_avg"]}
    assert by_phase["planning"]["avg_hours"] == 2.0 and by_phase["planning"]["samples"] >= 1
    assert by_phase["in_progress"]["avg_hours"] == 4.0
    assert by_phase["testing"]["avg_hours"] == 1.0
