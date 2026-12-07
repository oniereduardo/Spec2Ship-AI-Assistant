"""Onboarding: detección de agentes instalados y bootstrap automático de proyectos."""
from app.modules.agents import hooks
from app.modules.agents import instructions
def test_detect_agents_endpoint(client):
    r = client.get("/api/onboarding/detect-agents")
    assert r.status_code == 200, r.text
    det = r.json()["detected"]
    for key in ("claude", "antigravity", "opencode", "copilot", "codex", "cursor"):
        assert key in det and isinstance(det[key], bool)


def test_project_bootstrap_generates_map_syncs_graph_and_configures_agents(client, root, tmp_path, monkeypatch):
    # Aislar archivos de instrucciones y hooks dentro de tmp_path
    instr_file = tmp_path / "CLAUDE.md"
    hook_file = tmp_path / "settings.json"
    monkeypatch.setattr(instructions, "target", lambda delivery: instr_file if delivery == "claude-hook" else None)
    monkeypatch.setattr(hooks, "target", lambda delivery: hook_file if delivery == "claude-hook" else None)

    client.post(
        "/api/agents/config",
        json={"name": "Claude Code", "role": "Arquitectura", "delivery": "claude-hook", "color": "#D97757"},
    )

    repo = tmp_path / "demo-service"
    (repo / "src").mkdir(parents=True)
    (repo / "pyproject.toml").write_text('[project]\nname = "demo-service"\n', encoding="utf-8")
    (repo / "src" / "main.py").write_text("def hello():\n    return 'ok'\n", encoding="utf-8")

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
    assert (root / "projects" / pid / "context" / "PROJECT_MAP.md").is_file()
    assert instr_file.is_file() and "04-docs-and-artifacts-standard.md" in instr_file.read_text(encoding="utf-8")
    assert hook_file.is_file()
