"""Tests para perfiles declarativos de agentes y adaptadores de entrega automática (S2S-025.6, .7, .8)."""
import json
from pathlib import Path

from app.modules.agents import profiles as agent_profiles
from app.modules.agents import hooks
from app.modules.agents import instructions
def _set_home(monkeypatch, path: Path) -> None:
    home = str(path)
    monkeypatch.setenv("HOME", home)
    monkeypatch.setenv("USERPROFILE", home)


def test_builtin_profiles_cover_popular_agents():
    profs = agent_profiles.all_profiles()
    for pid in (
        "claude-hook", "antigravity-hook", "opencode-plugin",
        "codex-hook", "gemini-hook", "cursor-hook", "windsurf-hook", "copilot-hook",
    ):
        assert pid in profs
        assert profs[pid]["hook_file"]
        assert profs[pid]["instructions_file"]


def test_cursor_and_codex_hooks_install_and_uninstall(monkeypatch, tmp_path):
    _set_home(monkeypatch, tmp_path)

    # Cursor (cursor-json)
    res = hooks.apply("cursor-hook", "Cursor", install=True)
    assert res["changes"] is True
    cur_file = tmp_path / ".cursor" / "hooks.json"
    data = json.loads(cur_file.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert any("inbox --hook=plain" in h["command"] for h in data["hooks"]["beforeSubmitPrompt"])

    res_u = hooks.apply("cursor-hook", "Cursor", install=False)
    assert res_u["changes"] is True
    data_u = json.loads(cur_file.read_text(encoding="utf-8"))
    assert "beforeSubmitPrompt" not in data_u.get("hooks", {})

    # Codex CLI (shell-hook)
    res_c = hooks.apply("codex-hook", "Codex CLI", install=True)
    assert res_c["changes"] is True
    sh_file = tmp_path / ".codex" / "hooks" / "orch-inbox.sh"
    assert sh_file.exists()
    assert "inbox --hook=plain" in sh_file.read_text(encoding="utf-8")

    # GitHub Copilot CLI discovers JSON hook files, not standalone shell scripts.
    copilot = hooks.apply("copilot-hook", "GitHub Copilot", install=True)
    assert copilot["changes"] is True
    copilot_file = tmp_path / ".copilot" / "hooks" / "orch-inbox.json"
    data = json.loads(copilot_file.read_text(encoding="utf-8"))
    hook = data["hooks"]["userPromptSubmitted"][0]
    assert data["version"] == 1
    assert hook["type"] == "command"
    assert "inbox --hook=copilot" in hook["command"]
    assert hook["timeoutSec"] == 5

    removed = hooks.apply("copilot-hook", "GitHub Copilot", install=False)
    assert removed["changes"] is True
    assert not copilot_file.exists()
    assert copilot_file.with_name(copilot_file.name + ".orch-bak").exists()

    # Instructions for Codex CLI
    ins = instructions.apply("codex-hook", "Codex CLI", install=True)
    assert ins["status"] == "installed"
    assert (tmp_path / ".codex" / "AGENTS.md").exists()


def test_copilot_delivery_status_requires_valid_copilot_hook(client, monkeypatch, tmp_path):
    _set_home(monkeypatch, tmp_path)
    added = client.post("/api/agents/config", json={
        "name": "GitHub Copilot",
        "role": "Asistencia en código y revisiones",
        "color": "#8B93A1",
        "delivery": "copilot-hook",
    })
    assert added.status_code == 201

    def copilot_status():
        return next(a for a in client.get("/api/agents").json()["agents"] if a["name"] == "GitHub Copilot")

    legacy = tmp_path / ".copilot" / "hooks" / "orch-inbox.sh"
    legacy.parent.mkdir(parents=True)
    legacy.write_text("orch inbox --hook=plain\n", encoding="utf-8")
    assert copilot_status()["auto_delivery"] is False

    hooks.apply("copilot-hook", "GitHub Copilot", install=True)
    assert copilot_status()["auto_delivery"] is True

    (tmp_path / ".copilot" / "hooks" / "orch-inbox.json").write_text("{}", encoding="utf-8")
    assert copilot_status()["auto_delivery"] is False


def test_custom_declarative_profile_crud_via_api(client, monkeypatch, tmp_path):
    _set_home(monkeypatch, tmp_path)

    # Create custom declarative agent profile without touching backend code
    r = client.post("/api/agents/profiles", json={
        "id": "aider-hook",
        "name": "Aider",
        "role": "Pair programming CLI",
        "color": "#F59E0B",
        "hook_file": "~/.aider/hooks/orch-inbox.sh",
        "hook_strategy": "shell-hook",
        "hook_flag": "=plain",
        "instructions_file": "~/.aider/CONVENTIONS.md",
    })
    assert r.status_code == 201
    assert r.json()["id"] == "aider-hook"

    # List profiles includes custom one
    profs = {p["id"]: p for p in client.get("/api/agents/profiles").json()["profiles"]}
    assert "aider-hook" in profs

    # Configure an agent using the custom delivery type
    a = client.post("/api/agents/config", json={
        "name": "Aider",
        "role": "Pair programming CLI",
        "color": "#F59E0B",
        "delivery": "aider-hook",
    })
    assert a.status_code == 201

    # Install hook & instructions for the custom agent
    h = client.post("/api/agents/config/Aider/hook", json={"action": "install", "confirm": True})
    assert h.status_code == 200
    assert (tmp_path / ".aider" / "hooks" / "orch-inbox.sh").exists()

    i = client.post("/api/agents/config/Aider/instructions", json={"action": "install", "confirm": True})
    assert i.status_code == 200
    assert (tmp_path / ".aider" / "CONVENTIONS.md").exists()

    # Builtin profile cannot be deleted
    assert client.delete("/api/agents/profiles/claude-hook").status_code == 400

    # Custom profile can be deleted
    assert client.delete("/api/agents/profiles/aider-hook").status_code == 200
    assert client.delete("/api/agents/config/Aider").status_code == 200
