"""Onboarding: detección de agentes instalados y bootstrap automático de proyectos."""
import json

from app.modules.agents import hooks
from app.modules.agents import instructions
from app.modules.integrations import mcps_service


def test_detect_agents_endpoint(client):
    r = client.get("/api/onboarding/detect-agents")
    assert r.status_code == 200, r.text
    det = r.json()["detected"]
    for key in ("claude", "antigravity", "opencode", "copilot", "codex", "cursor"):
        assert key in det and isinstance(det[key], bool)


def test_project_bootstrap_generates_map_syncs_graph_and_configures_agents(client, root, tmp_path, monkeypatch):
    # Aislar archivos de instrucciones, hooks y MCP dentro de tmp_path
    instr_file = tmp_path / "CLAUDE.md"
    hook_file = tmp_path / "settings.json"
    mcp_file = tmp_path / "claude.json"
    monkeypatch.setattr(instructions, "target", lambda delivery: instr_file if delivery == "claude-hook" else None)
    monkeypatch.setattr(hooks, "target", lambda delivery: hook_file if delivery == "claude-hook" else None)
    monkeypatch.setitem(mcps_service._AGENT_MCP_PATHS, "claude", [mcp_file])

    client.post(
        "/api/agents/config",
        json={"name": "Claude Code", "role": "Arquitectura", "delivery": "claude-hook", "color": "#D97757"},
    )

    repo = tmp_path / "demo-service"
    (repo / "src").mkdir(parents=True)
    (repo / "pyproject.toml").write_text('[project]\nname = "demo-service"\n', encoding="utf-8")
    (repo / "src" / "main.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n@app.get('/api/v1/demo')\ndef hello():\n    return {'ok': True}\n",
        encoding="utf-8",
    )

    reg = client.post(
        "/api/onboarding/register",
        json={"workspace": str(tmp_path), "projects": [{"name": "demo-service", "path": str(repo), "stack": "Python", "analyzer": "auto"}]},
    )
    assert reg.status_code == 200, reg.text
    pid = reg.json()["created"][0]["id"]

    boot = client.post(f"/api/projects/{pid}/bootstrap", json={"install_agents": True})
    assert boot.status_code == 200, boot.text
    data = boot.json()
    assert data["project_id"] == pid
    assert data["project_map"] is True
    assert data["graph_synced"] is True
    assert data["contracts_ingested"] >= 2
    assert (root / "projects" / pid / "context" / "PROJECT_MAP.md").is_file()
    instr_txt = instr_file.read_text(encoding="utf-8")
    assert "04-docs-and-artifacts-standard.md" in instr_txt
    assert "spec2ship-memory-graph" in instr_txt
    assert hook_file.is_file()
    assert mcp_file.is_file()
    mcp_cfg = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert "spec2ship-memory-graph" in mcp_cfg["mcpServers"]
    assert mcp_cfg["mcpServers"]["spec2ship-memory-graph"]["headers"]["X-Orchestrator-Agent"] == "Claude Code"

    # Aplicar pack de reglas sincroniza automáticamente el Grafo de Memoria
    pack_r = client.post("/api/onboarding/rule-packs/apply", json={"pack": "neutral", "project_id": pid})
    assert pack_r.status_code == 200
    g = client.get("/api/graph").json()
    assert any(n.get("node_kind") == "business_rule" and n.get("project_id") == pid for n in g["nodes"])
