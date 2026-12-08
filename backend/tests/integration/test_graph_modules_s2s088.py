"""S2S-088 paso 2: módulos con granularidad útil, proyectos anidados sin duplicados e IMPLEMENTS módulo → contrato."""
from pathlib import Path

from app.modules.memory_graph.sync import analyze_project

ROUTER = (
    "from fastapi import APIRouter\nrouter = APIRouter(prefix=\"/api/orders\")\n"
    "@router.get(\"\")\ndef list_orders(): return []\n"
    "@router.post(\"\")\ndef create_order(): return {}\n"
)


def _w(path: Path, text: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _py_app(root: Path) -> None:
    """app/core (código propio) + app/modules (contenedor de orders y billing) + app/enterprise/orders (mismo nombre)."""
    _w(root / "pyproject.toml", "[project]\nname='shop'\n")
    _w(root / "app" / "__init__.py")
    _w(root / "app" / "main.py", "from app.modules.orders import router\n")
    _w(root / "app" / "core" / "__init__.py")
    _w(root / "app" / "core" / "config.py", "X = 1\n")
    _w(root / "app" / "modules" / "__init__.py")
    _w(root / "app" / "modules" / "orders" / "__init__.py")
    _w(root / "app" / "modules" / "orders" / "router.py", ROUTER + "from app.core.config import X\nfrom ..billing import service\n")
    _w(root / "app" / "modules" / "billing" / "__init__.py")
    _w(root / "app" / "modules" / "billing" / "service.py", "from app.modules.orders.router import list_orders\n")
    _w(root / "app" / "enterprise" / "__init__.py")
    _w(root / "app" / "enterprise" / "orders" / "__init__.py")
    _w(root / "app" / "enterprise" / "orders" / "x.py", "from ...core import config\n")
    _w(root / "app" / "enterprise" / "sso" / "__init__.py")
    _w(root / "app" / "enterprise" / "sso" / "y.py", "")


def test_python_container_packages_are_split_into_their_modules(tmp_path):
    _py_app(tmp_path)
    info = analyze_project(tmp_path, "python")
    assert set(info["features"]) == {"core", "billing", "modules.orders", "enterprise.orders", "sso"}
    assert info["features"]["modules.orders"]["path"] == "app/modules/orders"
    assert {("modules.orders", "core"), ("modules.orders", "billing"), ("billing", "modules.orders"),
            ("enterprise.orders", "core")} <= info["deps"]


def test_nested_registered_project_owns_its_modules_and_project_kind(client, tmp_path):
    parent = tmp_path / "suite"
    _py_app(parent / "api")
    _w(parent / "web" / "package.json", '{"name":"web"}')
    _w(parent / "web" / "src" / "features" / "cart" / "Cart.jsx", "export default () => null\n")
    assert client.post("/api/projects", json={"id": "suite", "name": "Suite", "path": str(parent)}).status_code == 201
    assert client.post("/api/projects", json={"id": "suite-api", "name": "Suite API", "path": str(parent / "api")}).status_code == 201
    assert client.post("/api/graph/sync", json={}).status_code == 200

    nodes = client.get("/api/graph").json()["nodes"]
    mods = lambda pid: {n["id"] for n in nodes if n.get("project_id") == pid and n["id"].startswith(f"{pid}:feature:")}  # noqa: E731
    assert "suite-api:feature:modules.orders" in mods("suite-api")
    # El padre conserva lo suyo (web) y no repite los módulos del proyecto anidado
    assert mods("suite") == {"suite:feature:web/cart"}
    kinds = {n["id"]: n.get("node_kind") for n in nodes}
    assert kinds["project:suite"] == kinds["project:suite-api"] == "project"


def test_contracts_are_implemented_by_their_module_even_across_nested_projects(client, tmp_path):
    parent = tmp_path / "suite2"
    _py_app(parent / "api")
    assert client.post("/api/projects", json={"id": "s2", "name": "S2", "path": str(parent)}).status_code == 201
    assert client.post("/api/projects", json={"id": "s2-api", "name": "S2 API", "path": str(parent / "api")}).status_code == 201
    assert client.post("/api/graph/sync", json={}).status_code == 200
    # El padre ingiere los contratos (incluidos los del anidado): el módulo del anidado los implementa igual
    r = client.post("/api/graph/ingest", json={"project_id": "s2", "scan_repo": True})
    assert r.status_code == 200 and r.json()["implements"] >= 2, r.text

    g = client.get("/api/graph").json()
    by_id = {n["id"]: n for n in g["nodes"]}
    impl = [e for e in g["edges"] if e["type"] == "IMPLEMENTS" and e["source"] == "s2-api:feature:modules.orders"]
    labels = {by_id[e["target"]]["label"] for e in impl}
    assert {"GET /api/orders", "POST /api/orders"} <= labels

    # El contexto de la tarea del módulo llega al contrato e indica el archivo
    ctx = client.get("/api/graph/context", params={"project_id": "s2-api", "role": "backend_dev", "max_tokens": 4000}).json()
    files = {(it["node"].get("meta") or {}).get("file") for it in ctx["items"] if it["node"]["node_kind"] == "contract"}
    assert any(f and f.endswith("orders/router.py") for f in files), [it["node"] for it in ctx["items"]]
    contract = next(it["node"] for it in ctx["items"] if it["node"]["label"] == "GET /api/orders")
    assert "router.py" not in contract.get("description", "")  # la ruta no se repite

    # Re-sincronizar no duplica ni pierde las aristas
    assert client.post("/api/graph/sync", json={}).status_code == 200
    g2 = client.get("/api/graph").json()
    assert len([e for e in g2["edges"] if e["type"] == "IMPLEMENTS" and e["source"] == "s2-api:feature:modules.orders"]) == len(impl)
