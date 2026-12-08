"""S2S-088 paso 4: contexto por tarea (orch context / get_task_context): semillas, ranking, memoria, presupuesto y versión."""
import json
import math
from pathlib import Path

from app.modules.memory_graph import repository
from app.modules.tasks.service import add_log, insert_task

MODS = {
    "orders": ["orders", "orders/{id}", "orders/{id}/cancel"],
    "billing": ["invoices", "invoices/{id}", "invoices/{id}/pdf", "payments", "refunds"],
    "users": ["users", "users/{id}", "users/{id}/roles", "sessions", "sessions/{id}"],
    "catalog": ["products", "products/{id}", "categories", "categories/{id}", "stock"],
}


def _w(path: Path, text: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(client, tmp_path: Path, pid: str) -> Path:
    root = tmp_path / pid
    _w(root / "pyproject.toml", f"[project]\nname='{pid}'\n")
    _w(root / "app" / "__init__.py")
    _w(root / "app" / "modules" / "__init__.py")
    for mod, routes in MODS.items():
        _w(root / "app" / "modules" / mod / "__init__.py")
        # Prefijo propio: los contratos son canónicos en el workspace y si coinciden serían del primer proyecto
        body = f"from fastapi import APIRouter\nrouter = APIRouter(prefix=\"/api/{pid}\")\n"
        for i, r in enumerate(routes):
            body += f"@router.get(\"/{r}\")\ndef h{i}(): return {{}}\n@router.post(\"/{r}\")\ndef p{i}(): return {{}}\n"
        _w(root / "app" / "modules" / mod / "router.py", body)
    assert client.post("/api/projects", json={"id": pid, "name": pid, "path": str(root)}).status_code == 201
    assert client.post("/api/graph/sync", json={"project_id": pid}).status_code == 200
    assert client.post("/api/graph/ingest", json={"project_id": pid, "scan_repo": True}).status_code == 200
    return root


def _real_tokens(obj) -> int:
    return math.ceil(len(json.dumps(obj, ensure_ascii=False, separators=(",", ":"))) / 4)


def _tasks(pid: str, code: str):
    with repository.session() as conn:
        old = insert_task(conn, {"project_id": pid, "code": f"{code}-1", "title": "Reembolsos parciales", "status": "done",
                                 "files": ["app/modules/billing/router.py"]})
        add_log(conn, project_id=pid, task_id=old["id"], kind="decision", message="Los reembolsos parciales se registran como pagos negativos")
        task = insert_task(conn, {
            "project_id": pid, "code": f"{code}-2", "title": "Descargar factura en PDF", "status": "in_progress",
            "description": "Añadir la descarga de la factura en PDF desde el detalle.",
            "technical_scope": [{"path": "app/modules/billing/router.py", "responsibility": "endpoint pdf de invoices"}],
        })
        sub = insert_task(conn, {"project_id": pid, "parent_id": task["id"], "title": "Pruebas del PDF"})
        loose = insert_task(conn, {"project_id": pid, "code": f"{code}-3", "title": "Cancelar pedidos",
                                   "description": "Permitir cancel de orders pendientes"})
    return old, task, sub, loose


def test_task_context_starts_from_the_task_modules_and_fits_the_budget(client, tmp_path):
    _project(client, tmp_path, "tc-shop")
    old, task, _sub, _loose = _tasks("tc-shop", "TC")
    r = client.get("/api/graph/task-context", params={"task": "TC-2", "role": "backend_dev"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["task"]["code"] == "TC-2" and d["task"]["modules"] == ["app/modules/billing"]
    assert d["estimated_tokens"] == _real_tokens(d) and d["estimated_tokens"] <= 1500
    labels = [it["node"]["label"] for it in d["items"]]
    contracts = [it["node"] for it in d["items"] if it["node"]["node_kind"] == "contract"]
    # Los contratos del módulo de la tarea (billing) llegan; el más relevante para «pdf de invoices» va primero
    assert contracts and all(any(f"/{r}" in c["label"] for r in ("invoices", "payments", "refunds"))
                             for c in contracts), labels
    assert "pdf" in contracts[0]["label"], labels
    assert all(c.get("meta", {}).get("file") == "app/modules/billing/router.py" for c in contracts)
    # Memoria: la tarea anterior que tocó billing, con su decisión; no la propia tarea
    assert [(m["task"], m["kind"]) for m in d["memory"]] == [("TC-1", "decision")]
    assert "methodology" not in d and "workspace_id" not in d


def test_unchanged_version_and_change_detection(client, tmp_path):
    _project(client, tmp_path, "tc-v")
    old, *_ = _tasks("tc-v", "TV")
    first = client.get("/api/graph/task-context", params={"task": "TV-2"}).json()
    again = client.get("/api/graph/task-context", params={"task": "TV-2", "since_version": first["version"]}).json()
    assert again == {"task": "TV-2", "unchanged": True, "version": first["version"]}
    with repository.session() as conn:
        add_log(conn, project_id="tc-v", task_id=old["id"], kind="decision", message="Los PDF se generan en el servidor")
    changed = client.get("/api/graph/task-context", params={"task": "TV-2", "since_version": first["version"]}).json()
    assert changed.get("unchanged") is None and changed["version"] != first["version"]
    assert any("servidor" in m["text"] for m in changed["memory"])


def test_subtask_uses_its_parent_scope_and_loose_task_falls_back_to_search(client, tmp_path):
    _project(client, tmp_path, "tc-s")
    _old, task, sub, loose = _tasks("tc-s", "TS")
    d = client.get("/api/graph/task-context", params={"task": str(sub["id"])}).json()
    assert d["task"]["code"] == "TS-2" and d["task"]["subtask"] == "Pruebas del PDF"
    assert d["task"]["modules"] == ["app/modules/billing"]
    # Sin alcance ni archivos: semillas por búsqueda con el texto de la tarea («cancel», «orders»)
    d = client.get("/api/graph/task-context", params={"task": "TS-3"}).json()
    assert "modules" not in d["task"]
    assert any("/orders" in it["node"]["label"] for it in d["items"]), d
    assert client.get("/api/graph/task-context", params={"task": "NOPE-1"}).status_code == 404


def test_mcp_get_task_context(client, tmp_path):
    _project(client, tmp_path, "tc-m")
    _tasks("tc-m", "TM")
    tools = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json()["result"]["tools"]
    assert "get_task_context" in {t["name"] for t in tools}
    call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "get_task_context", "arguments": {"task": "TM-2", "max_tokens": 900}}}
    r = client.post("/api/mcp", json=call)
    assert r.status_code == 200 and "error" not in r.json(), r.text
    text = r.json()["result"]["content"][0]["text"]
    d = json.loads(text)
    assert d["task"]["code"] == "TM-2" and d["estimated_tokens"] <= 900
    assert all("excerpt" not in mr for mr in d["mandatory_rules"])  # known_rules=* por defecto


def test_own_module_contracts_rank_above_dependency_contracts(client, tmp_path):
    """El módulo de la tarea depende de otro: sus contratos (1.er grado) van antes que los del otro (2.º grado)."""
    root = _project(client, tmp_path, "tc-r")
    dep = root / "app" / "modules" / "billing" / "service.py"
    _w(dep, "from app.modules.users import router\n")  # billing → users
    assert client.post("/api/graph/sync", json={"project_id": "tc-r"}).status_code == 200
    _tasks("tc-r", "TR")
    d = client.get("/api/graph/task-context", params={"task": "TR-2", "role": "backend_dev", "max_tokens": 3000}).json()
    files = [(it["node"].get("meta") or {}).get("file") for it in d["items"] if it["node"]["node_kind"] == "contract"]
    own = [i for i, f in enumerate(files) if f and "billing" in f]
    other = [i for i, f in enumerate(files) if f and "users" in f]
    assert own and (not other or max(own) < min(other)), [(it["depth"], it["score"], it["node"]["label"]) for it in d["items"] if "users" in str(it["node"].get("meta")) or "sessions" in it["node"]["label"]]


def test_legacy_paths_match_modules_by_name(client, tmp_path):
    _project(client, tmp_path, "tc-l")
    with repository.session() as conn:
        insert_task(conn, {"project_id": "tc-l", "code": "TL-1", "title": "Arreglo antiguo",
                           "files": ["backend/app/routers/orders.py", "frontend/src/views/Catalog.jsx", "backend/app/schemas.py"]})
    d = client.get("/api/graph/task-context", params={"task": "TL-1"}).json()
    assert sorted(d["task"]["modules"]) == ["app/modules/catalog", "app/modules/orders"]
