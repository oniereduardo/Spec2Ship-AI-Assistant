"""Detección de analizadores en subcarpetas (monorepos) y PROJECT_MAP para cualquier lenguaje."""
from pathlib import Path

import pytest

from app.modules.memory_graph import sync as graph_sync
from app.modules.projects import project_map
def w(base: Path, files: dict[str, str]) -> Path:
    for rel, txt in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt)
    return base


@pytest.fixture()
def mono(tmp_path):
    """backend/ en Python y frontend/ en React, sin manifiesto en la raíz."""
    return w(tmp_path / "mono", {
        "README.md": "# Mono",
        "backend/requirements.txt": "fastapi\n",
        "backend/app/__init__.py": "",
        "backend/app/main.py": "from .users import api\n",
        "backend/app/users/__init__.py": "",
        "backend/app/users/api.py": "from ..billing import charge\n",
        "backend/app/billing/__init__.py": "",
        "backend/app/billing/charge.py": "X = 1\n",
        "backend/tests/fixtures/package.json": "{}",  # manifiesto de prueba: no es un componente
        "frontend/package.json": "{}",
        "frontend/src/main.jsx": "import App from './views/App'\n",
        "frontend/src/views/App.jsx": "import { get } from '../lib/api'\n",
        "frontend/src/lib/api.js": "export const get = 1\n",
        "frontend/node_modules/x/package.json": "{}",
        "docs/site/package.json": "{}",
    })


@pytest.fixture()
def flutter(tmp_path):
    return w(tmp_path / "fl", {
        "pubspec.yaml": "name: fl\n",
        "lib/main.dart": "import 'package:fl/features/pay/pay.dart';\n",
        "lib/features/pay/pay.dart": "import 'package:fl/features/auth/auth.dart';\n",
        "lib/features/pay/pay.g.dart": "// generado\n",
        "lib/features/auth/auth.dart": "class Auth {}\n",
        "android/app/build.gradle": "android { }\n",
        "android/app/src/main/kotlin/com/x/MainActivity.kt": "class MainActivity\n",
        "ios/Runner.xcodeproj/project.pbxproj": "",
        "ios/Runner/AppDelegate.swift": "",
        "packages/keys/pubspec.yaml": "name: keys\n",
        "packages/keys/lib/src/store/store.dart": "class Store {}\n",
        "packages/keys/android/build.gradle": "",
    })


def test_monorepo_detects_each_subfolder(mono):
    comps = {c["path"]: c["analyzer"] for c in graph_sync.find_components(mono)}
    assert comps == {"backend": "python", "frontend": "js"}  # sin tests/, docs/ ni node_modules/
    assert graph_sync.detect(mono) == "multi"
    out = graph_sync.analyze_project(mono)
    assert out["analyzer"] == "multi"
    assert {"backend/users", "backend/billing", "frontend/views", "frontend/lib"} <= set(out["features"])
    assert out["features"]["backend/users"]["path"] == "backend/app/users"
    assert ("backend/users", "backend/billing") in out["deps"]
    assert ("frontend/views", "frontend/lib") in out["deps"]


def test_single_subfolder_is_its_analyzer(tmp_path):
    p = w(tmp_path / "solo", {"server/go.mod": "module x\n", "server/internal/api/a.go": "package api\n"})
    assert graph_sync.detect(p) == "go"
    assert "server/api" in graph_sync.analyze_project(p)["features"]


def test_explicit_analyzer_applies_to_subfolders(mono):
    out = graph_sync.analyze_project(mono, "python")
    assert set(out["features"]) == {"backend/users", "backend/billing"}


def test_flutter_root_ignores_platform_folders_and_keeps_ids(flutter):
    comps = {c["path"]: c["analyzer"] for c in graph_sync.find_components(flutter)}
    assert comps == {".": "flutter", "packages/keys": "dart"}  # android/ e ios/ son el embedding, no componentes
    out = graph_sync.analyze_project(flutter)
    assert {"pay", "auth"} <= set(out["features"])  # los módulos de la raíz conservan su id de siempre
    assert ("pay", "auth") in out["deps"]
    assert graph_sync.detect(flutter) == "flutter"


def test_nested_component_inside_a_module_is_not_counted_twice(tmp_path):
    p = w(tmp_path / "nest", {
        "package.json": "{}",
        "src/widgets/package.json": "{}",
        "src/widgets/button.js": "export default 1\n",
        "src/core/a.js": "import b from '../widgets/button'\n",
    })
    out = graph_sync.analyze_project(p)
    assert set(out["features"]) == {"widgets", "core"}


def test_map_monorepo(mono):
    md = project_map.generate_tree(mono, "`orch map`")
    assert "`/backend` → Python" in md and "`/frontend` → JavaScript / TypeScript" in md
    assert "- `/backend/app`" in md and "- `/frontend/src`" in md
    assert "`charge.py`" in md and "`App.jsx`" in md
    assert "node_modules" not in md
    assert "| `backend/users` | `backend/app/users` |" in md and "`backend/billing`" in md
    assert "`orch map`" in md


def test_map_flutter_keeps_format_and_skips_generated(flutter):
    md = project_map.generate_tree(flutter, "`orch map`")
    assert "## 📂 Architecture Structure (Clean Architecture)" not in md  # hay un paquete local: varias tecnologías
    assert "- `/lib`" in md and "`pay.dart`" in md and "pay.g.dart" not in md
    assert "- `/packages/keys/lib`" in md and "`store.dart`" in md
    assert "MainActivity" not in md and "AppDelegate" not in md
    solo = w(flutter.parent / "solo", {"pubspec.yaml": "name: solo\n", "lib/features/a/a.dart": "class A {}\n"})
    assert "## 📂 Architecture Structure (Clean Architecture)" in project_map.generate_tree(solo, "x")


def test_map_declarative_and_manual(tmp_path):
    go = w(tmp_path / "go", {"go.mod": "module x\n", "internal/api/h.go": "package api\n", "cmd/srv/main.go": "package main\n",
                             "README.md": ""})
    md = project_map.generate_tree(go, "x")
    assert "`/` → Go" in md and "- `/internal`" in md and "- `/cmd`" in md and "`h.go`" in md and "README" not in md
    plain = w(tmp_path / "plain", {"scripts/run.sh": "", "tool/x.py": "print(1)\n", "notes.txt": ""})
    md = project_map.generate_tree(plain, "x")
    assert "`x.py`" in md and "notes.txt" not in md
    assert project_map.generate_tree(tmp_path / "missing", "x").count("\n") > 3


def test_map_is_capped(tmp_path, monkeypatch):
    monkeypatch.setattr(project_map, "MAX_FILES", 3)
    p = w(tmp_path / "big", {"go.mod": "module x\n", **{f"internal/m/f{i}.go": "package m\n" for i in range(6)}})
    md = project_map.generate_tree(p, "x")
    assert md.count(".go`") == 3 and "3 archivos más" in md


def test_api_test_analyzer_and_project_map(client, root):
    d = w(root / "repos" / "monoapi", {
        "api/requirements.txt": "x\n", "api/svc/__init__.py": "", "api/svc/users/__init__.py": "", "api/svc/users/u.py": "",
        "web/package.json": "{}", "web/src/views/v.js": "",
    })
    assert client.post("/api/projects", json={"id": "monoapi", "name": "Mono API", "path": str(d)}).status_code == 201
    assert client.get("/api/projects/monoapi").json()["detected_analyzer"] == "multi"
    r = client.post("/api/analyzers/test", json={"project_id": "monoapi"}).json()
    assert r["analyzer"] == "multi" and r["detected"]
    assert {c["path"] for c in r["components"]} == {"api", "web"}
    assert {m["name"] for m in r["modules"]} == {"api/users", "web/views"}
    m = client.post("/api/actions/project-map", json={"project_id": "monoapi"}).json()
    assert m["lines"] > 8
    text = Path(m["written"][0]).read_text()
    assert "`u.py`" in text and "`v.js`" in text
