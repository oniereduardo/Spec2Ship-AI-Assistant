"""S2S-088 paso 3: memoria de tareas ligada a módulos (decisiones, relevos, reaperturas, fallos, QA y commits)."""
import subprocess
from pathlib import Path

from app.modules.memory_graph import repository
from app.modules.memory_graph.task_memory import commits_by_task, module_history
from app.modules.tasks.service import add_log, insert_task


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"})


def _repo(tmp: Path) -> Path:
    repo = tmp / "shop"
    (repo / "app" / "modules" / "orders").mkdir(parents=True)
    (repo / "app" / "modules" / "billing").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "app" / "modules" / "orders" / "router.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fix(orders): [SHOP-1] total con descuento negativo")
    (repo / "app" / "modules" / "billing" / "service.py").write_text("y = 1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "feat(billing): [SHOP-2] facturas")
    return repo


def _seed(client, tmp_path, pid="tm-shop", code="SHOP"):
    repo = _repo(tmp_path)
    assert client.post("/api/projects", json={"id": pid, "name": pid, "path": str(repo)}).status_code == 201
    with repository.session() as conn:
        t1 = insert_task(conn, {"project_id": pid, "code": code + "-1", "title": "Descuentos en pedidos", "status": "done"})
        t2 = insert_task(conn, {"project_id": pid, "code": code + "-2", "title": "Facturas", "status": "done",
                                "technical_scope": [{"path": "app/modules/billing/**", "responsibility": "facturas"}]})
        t3 = insert_task(conn, {"project_id": pid, "code": code + "-3", "title": "Estados del pedido", "status": "testing",
                                "files": ["app/modules/orders/states.py"]})
        sub = insert_task(conn, {"project_id": pid, "parent_id": t1["id"], "code": None, "title": "Paso 1"})
        add_log(conn, project_id=pid, task_id=t1["id"], kind="decision", message="Plan aprobado")
        add_log(conn, project_id=pid, task_id=t1["id"], kind="decision",
                message="El descuento se aplica antes de impuestos; nunca deja el total por debajo de 0")
        add_log(conn, project_id=pid, task_id=t1["id"], kind="status", message="Estado: done → in_progress — el total salía negativo",
                data={"from": "done", "to": "in_progress"})
        add_log(conn, project_id=pid, task_id=sub["id"], kind="status", message="Estado: pending → in_progress",
                data={"from": "pending", "to": "in_progress"})
        add_log(conn, project_id=pid, task_id=t2["id"], kind="decision", message="Facturas en PDF")
        add_log(conn, project_id=pid, task_id=t3["id"], kind="handoff", message="Claude Code → Antigravity: probar estados",
                data={"files": ["app/modules/orders/states.py"]})
    r = client.post(f"/api/tasks/{t1['id']}/tests", json={"status": "failed", "suite": "unit", "failed": 2,
                                                          "output": "ok\nFAILED test_total_never_negative\n"})
    assert r.status_code in (200, 201), r.text
    return repo, t1, t3


def test_commits_by_task_maps_codes_to_commits_and_files(tmp_path):
    repo = _repo(tmp_path)
    m = commits_by_task(repo)
    assert m["SHOP-1"]["files"] == {"app/modules/orders/router.py"}
    assert m["SHOP-1"]["commits"][0][1].startswith("fix(orders): [SHOP-1]")
    assert "app/modules/billing/service.py" in m["SHOP-2"]["files"]
    assert commits_by_task(tmp_path / "nada") == {}


def test_module_history_links_tasks_by_files_scope_and_commits(client, tmp_path):
    repo, t1, t3 = _seed(client, tmp_path)
    with repository.session() as conn:
        lines = module_history(conn, "tm-shop", ["app/modules/orders"], repo_path=str(repo))
        billing = module_history(conn, "tm-shop", ["app/modules/billing/"], repo_path=str(repo))
        mine = module_history(conn, "tm-shop", ["app/modules/orders"], repo_path=str(repo), exclude_task_ids={t3["id"]})
    tasks = {ln["task"] for ln in lines}
    assert tasks == {"SHOP-1", "SHOP-3"}  # SHOP-1 por su commit, SHOP-3 por sus archivos; SHOP-2 es de billing
    kinds = [(ln["task"], ln["kind"]) for ln in lines]
    # Lo que evita repetir errores va primero: prueba fallida y reapertura antes que la decisión
    s1 = [k for t, k in kinds if t == "SHOP-1"]
    assert s1[:2] == ["test_failed", "reopened"] and "decision" in s1
    text = " ".join(ln["text"] for ln in lines)
    assert "FAILED test_total_never_negative" in text and "el total salía negativo" in text
    assert "Plan aprobado" not in text  # decisiones triviales fuera
    assert ("SHOP-3", "handoff") in kinds
    assert all(ln["modules"] == ["app/modules/orders"] and len(ln["text"]) <= 140 for ln in lines)
    assert {ln["task"] for ln in billing} == {"SHOP-2"}
    assert {ln["task"] for ln in mine} == {"SHOP-1"}
    assert len(lines) <= 8


def test_read_memory_node_reads_a_whole_task(client, tmp_path):
    _seed(client, tmp_path, pid="tm-shop2", code="SHOQ")
    r = client.get("/api/graph/node-content/task:SHOQ-1")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["id"] == "task:SHOQ-1" and d["node_kind"] == "task" and d["project_id"] == "tm-shop2"
    assert "nunca deja el total por debajo de 0" in d["content"]
    assert client.get("/api/graph/node-content/task:NOPE-9").status_code == 404
