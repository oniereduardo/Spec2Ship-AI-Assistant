"""Papelera: borrado lógico de tareas, restauración de tareas y artefactos, y vaciado tras 30 días."""
import os
import time
from datetime import datetime, timedelta, timezone

from app.db import get_conn
from app.modules.tasks.trash_router import purge_expired


def test_task_soft_delete_and_restore(client):
    t = client.post("/api/tasks", json={"project_id": "alpha", "code": "TR-001", "title": "Tarea papelera"}).json()
    sub = client.post(f"/api/tasks/{t['id']}/subtasks", json={"title": "Subtarea papelera"}).json()

    assert client.delete(f"/api/tasks/{t['id']}").status_code == 200
    # Oculta en API normal, tablero y búsqueda
    assert client.get(f"/api/tasks/{t['id']}").status_code == 404
    assert all(x["id"] != t["id"] for x in client.get("/api/tasks", params={"project_id": "alpha"}).json())
    assert all(x["title"] != "Tarea papelera" for x in client.get("/api/search", params={"q": "papelera"}).json()["results"])

    # Aparece en la papelera con contador de subtareas
    tr = client.get("/api/trash").json()
    item = next((x for x in tr["tasks"] if x["id"] == t["id"]), None)
    assert item is not None and item["subtask_count"] == 1 and item["days_left"] >= 29

    # Restaurar devuelve tarea y subtarea
    r = client.post("/api/trash/restore", json={"kind": "task", "id": t["id"]})
    assert r.status_code == 200
    restored = client.get(f"/api/tasks/{t['id']}").json()
    assert restored["title"] == "Tarea papelera"
    assert [s["id"] for s in restored["subtasks"]] == [sub["id"]]


def test_restore_conflict_on_reused_code(client):
    t1 = client.post("/api/tasks", json={"project_id": "alpha", "code": "TR-DUP", "title": "Vieja"}).json()
    assert client.delete(f"/api/tasks/{t1['id']}").status_code == 200
    # Se puede reutilizar el código mientras la vieja está en papelera
    t2 = client.post("/api/tasks", json={"project_id": "alpha", "code": "TR-DUP", "title": "Nueva"})
    assert t2.status_code == 201
    # Restaurar la vieja devuelve conflicto 409
    r = client.post("/api/trash/restore", json={"kind": "task", "id": t1["id"]})
    assert r.status_code == 409


def test_artifact_trash_and_restore(client):
    art = client.post("/api/artifacts", json={"project_id": "alpha", "title": "Nota recuperable", "content": "# Hola\n"}).json()
    assert client.delete(f"/api/artifacts/alpha/{art['name']}").status_code == 200
    assert client.get(f"/api/artifacts/alpha/{art['name']}").status_code == 404

    tr = client.get("/api/trash").json()
    trashed = next((a for a in tr["artifacts"] if a["name"] == art["name"]), None)
    assert trashed is not None and trashed["project_id"] == "alpha"

    r = client.post("/api/trash/restore", json={"kind": "artifact", "trash_name": trashed["trash_name"]})
    assert r.status_code == 200 and r.json()["name"] == art["name"]
    assert client.get(f"/api/artifacts/alpha/{art['name']}").status_code == 200


def test_trash_purges_items_older_than_30_days(client, root):
    old_t = client.post("/api/tasks", json={"project_id": "beta", "title": "Muy vieja"}).json()
    new_t = client.post("/api/tasks", json={"project_id": "beta", "title": "Reciente"}).json()
    client.delete(f"/api/tasks/{old_t['id']}")
    client.delete(f"/api/tasks/{new_t['id']}")

    old_iso = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat(timespec="seconds")
    with get_conn() as conn:
        conn.execute("UPDATE tasks SET deleted_at=? WHERE id=?", (old_iso, old_t["id"]))

    # Artefacto caducado en .trash
    tdir = root / "artifacts" / ".trash"
    tdir.mkdir(parents=True, exist_ok=True)
    old_file = tdir / "beta__20250101-000000__caducado.md"
    old_file.write_text("# Caducado\n", encoding="utf-8")
    old_ts = time.time() - 32 * 86400
    os.utime(old_file, (old_ts, old_ts))

    res = purge_expired(30)
    assert res["tasks"] >= 1 and res["artifacts"] >= 1
    assert not old_file.exists()

    tr = client.get("/api/trash").json()
    ids = [x["id"] for x in tr["tasks"]]
    assert old_t["id"] not in ids and new_t["id"] in ids
