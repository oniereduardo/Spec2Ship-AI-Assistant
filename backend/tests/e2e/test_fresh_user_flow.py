"""Recorrido completo de un usuario nuevo desde una carpeta de datos vacía hasta aprobar un plan."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from app.core.config import APP_ROOT
from app.shared import defaults
from app.modules.agents import hooks
from app.modules.agents import instructions
def test_installer_explains_missing_git(tmp_path):
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash is required to exercise the shell installer")

    empty_path = tmp_path / "empty-path"
    empty_path.mkdir()
    orch_root = tmp_path / "orchestrator"
    env = {
        **os.environ,
        "PATH": str(empty_path),
        "HOME": str(tmp_path / "home"),
        "ORCH_ROOT": str(orch_root),
    }
    result = subprocess.run(
        [bash, str(APP_ROOT / "install.sh"), "--no-start", "--no-path"],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == 1
    assert "Falta git." in result.stderr
    assert "https://git-scm.com" in result.stderr
    assert "Descargando el código" not in result.stdout
    assert not orch_root.exists()


def test_fresh_user_full_onboarding_and_plan_approval(client, root, tmp_path, monkeypatch):
    # 1. Carpeta de datos completamente vacía: defaults.seed() crea contenido neutro sin servidores MCP
    empty_root = tmp_path / "empty-orch"
    empty_root.mkdir()
    monkeypatch.setattr(defaults, "ORCH_ROOT", empty_root)
    created = defaults.seed()
    assert set(created) == {
        "core-rules/", "skills/", "ORCHESTRATOR.md", "mcps/mcps.json",
        "templates/flutter-clean/", "templates/spring-boot-modulo/",
        "templates/react-vite-feature/", "templates/python-fastapi-module/",
        "templates/node-express-module/", "templates/go-clean-package/",
    }
    assert (empty_root / "ORCHESTRATOR.md").exists()
    assert (empty_root / "core-rules" / "00-orchestrator-protocol.md").exists()
    assert json.loads((empty_root / "mcps" / "mcps.json").read_text(encoding="utf-8"))["servers"] == []

    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["version"] == (APP_ROOT / "VERSION").read_text(encoding="utf-8").strip()

    # 2. Workspace limpio del usuario con un proyecto Spring Boot real
    fake_home = tmp_path / "fresh-home"
    ws = fake_home / "workspace"
    repo = ws / "orders-api"
    pkg = repo / "src/main/java/com/example/orders"
    (pkg / "order").mkdir(parents=True)
    (pkg / "customer").mkdir(parents=True)
    (repo / "pom.xml").write_text("<project><parent><artifactId>spring-boot-starter-parent</artifactId></parent></project>")
    (pkg / "OrdersApplication.java").write_text("package com.example.orders;\n@SpringBootApplication\nclass OrdersApplication {}")
    (pkg / "order" / "OrderController.java").write_text(
        "package com.example.orders.order;\nimport com.example.orders.customer.CustomerService;\n"
        '@RestController\nclass OrderController { @GetMapping("/orders") void list(){} }'
    )
    (pkg / "customer" / "CustomerService.java").write_text("package com.example.orders.customer;\n@Service\nclass CustomerService {}")

    # Escanear y registrar desde el asistente
    scan = client.post("/api/onboarding/scan", json={"path": str(ws)})
    assert scan.status_code == 200
    found = [f for f in scan.json()["found"] if f["name"] == "orders-api"]
    assert len(found) == 1
    assert found[0]["detected_analyzer"] == "spring-boot"
    assert found[0]["stack"] == "Spring Boot"
    assert "pom.xml" in found[0]["markers"]

    reg = client.post("/api/onboarding/register", json={
        "workspace": str(ws),
        "projects": [{"name": "orders-api", "path": str(repo), "stack": "Java", "analyzer": "auto"}],
    })
    assert reg.status_code == 200
    pid = reg.json()["created"][0]["id"]

    # Sincronizar red de casos de uso
    sync = client.post("/api/graph/sync", json={"project_id": pid})
    assert sync.status_code == 200
    assert sync.json()["synced"][pid]["analyzer"] == "spring-boot"
    assert sync.json()["synced"][pid]["features"] == 2

    # 3. Configurar agente e instalar hook + indicaciones en el HOME aislado del usuario nuevo
    monkeypatch.setattr(hooks, "_home", lambda rel: fake_home / rel.lstrip("~/"))
    monkeypatch.setattr(instructions, "target", lambda d: (fake_home / instructions.FILES[d].lstrip("~/")) if d in instructions.FILES else None)

    add_ag = client.post("/api/agents/config", json={
        "name": "FreshAgent",
        "role": "Quick IDE edits",
        "color": "#7C7CF0",
        "delivery": "manual",
    })
    assert add_ag.status_code in (200, 201)

    hook_apply = client.post("/api/agents/config/Claude Code/hook", json={"action": "install", "confirm": True})
    assert hook_apply.status_code == 200
    assert (fake_home / ".claude" / "settings.json").exists()

    instr_apply = client.post("/api/agents/config/Claude Code/instructions", json={"action": "install", "confirm": True})
    assert instr_apply.status_code == 200
    assert (fake_home / ".claude" / "CLAUDE.md").exists()

    # 4. Aplicar paquete de reglas al proyecto recién registrado y probar cambio de idioma sin contaminar otros tests
    packs = client.get("/api/onboarding/rule-packs").json()["packs"]
    assert any(p["id"] == "neutral" for p in packs)
    assert client.post("/api/onboarding/rule-packs/apply", json={"pack": "neutral", "project_id": pid}).status_code == 200
    prev_lang = client.get("/api/settings").json().get("language", "es")
    try:
        assert client.patch("/api/settings", json={"onboarded": True, "language": "en"}).status_code == 200

        # 5. Flujo de tarea con aprobación de plan
        t = client.post("/api/tasks", json={
            "project_id": pid,
            "title": "Add pagination to /orders",
            "agent": "Claude Code",
            "priority": "high",
            "complexity": "high",
        }).json()
        p = client.post(f"/api/tasks/{t['id']}/plan", json={
            "plan": "## Plan\n1. Add Pageable parameter\n2. Add unit test",
            "agent": "Claude Code",
        }).json()
        assert p["review_state"] == "pending_review"

        rev = client.post(f"/api/tasks/{t['id']}/review", json={"decision": "approve", "comment": "Looks good"})
        assert rev.status_code == 200
        after = client.get(f"/api/tasks/{t['id']}").json()
        assert after["status"] == "in_progress" and after["review_state"] == "approved"

        inbox = client.get("/api/inbox", params={"agent": "Claude Code", "unread": "true"}).json()
        assert any(m["kind"] == "approval" and "Plan aprobado" in m["body"] for m in inbox)
    finally:
        client.patch("/api/settings", json={"language": prev_lang})
        client.delete("/api/agents/config/FreshAgent")
