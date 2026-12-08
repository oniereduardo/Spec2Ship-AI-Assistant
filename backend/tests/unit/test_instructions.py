"""Indicaciones del orquestador en el archivo global de instrucciones de cada agente."""
import pytest

from app.modules.agents import instructions
@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    return tmp_path


def test_install_keeps_user_content_and_uninstall_restores_it(home):
    f = home / ".claude" / "CLAUDE.md"
    f.parent.mkdir()
    f.write_text("# Mis reglas\n\nResponde en español.\n")
    assert instructions.status("claude-hook", "Claude Code") == "missing"

    out = instructions.apply("claude-hook", "Claude Code", install=True)
    text = f.read_text()
    assert out["status"] == "installed" and text.startswith("# Mis reglas\n\nResponde en español.\n")
    assert text.count('ai-orchestrator:start agent="Claude Code"') == 1
    assert "core-rules/claude-code.md" in text and (home / ".claude" / "CLAUDE.md.orch-bak").exists()

    instructions.apply("claude-hook", "Claude Code", install=True)  # idempotente
    assert f.read_text().count("ai-orchestrator:start") == 1

    instructions.apply("claude-hook", "Claude Code", install=False)
    assert f.read_text() == "# Mis reglas\n\nResponde en español.\n"


def test_new_file_is_created_and_removed(home):
    out = instructions.apply("opencode-plugin", "OpenCode", install=True)
    f = home / ".config" / "opencode" / "AGENTS.md"
    assert out["exists"] is False and f.exists() and "core-rules/opencode.md" in f.read_text()
    instructions.apply("opencode-plugin", "OpenCode", install=False)
    assert not f.exists()


def test_two_agents_share_a_file(home):
    instructions.apply("antigravity-hook", "Antigravity", install=True)
    instructions.apply("antigravity-hook", "Gemini", install=True)
    text = (home / ".gemini" / "GEMINI.md").read_text()
    assert "Eres **Antigravity**" in text and "Eres **Gemini**" in text
    instructions.apply("antigravity-hook", "Gemini", install=False)
    text = (home / ".gemini" / "GEMINI.md").read_text()
    assert "Eres **Antigravity**" in text and "Gemini**" not in text


def test_manual_pointer_is_detected_and_not_duplicated(home):
    f = home / ".claude" / "CLAUDE.md"
    f.parent.mkdir()
    f.write_text("# Orquestador\n\n1. Lee `~/.ai-orchestrator/ORCHESTRATOR.md`.\n")
    assert instructions.status("claude-hook", "Claude Code") == "manual"
    with pytest.raises(PermissionError):
        instructions.apply("claude-hook", "Claude Code", install=True)
    assert instructions.apply("claude-hook", "Claude Code", install=True, force=True)["status"] == "installed"


def test_english_block(home):
    assert "You are **OpenCode**" in instructions.block("OpenCode", lang="en")


def test_endpoints(client, home):
    client.post("/api/agents/config", json={"name": "Codex", "delivery": "opencode-plugin"})
    prev = client.get("/api/agents/config/Codex/instructions").json()
    assert prev["changes"] and prev["status"] == "missing" and "Codex" in prev["content"]
    assert client.post("/api/agents/config/Codex/instructions", json={"action": "install"}).status_code == 400
    r = client.post("/api/agents/config/Codex/instructions", json={"action": "install", "confirm": True}).json()
    assert r["status"] == "installed"
    assert next(a for a in client.get("/api/system").json()["agents"] if a["name"] == "Codex")["instructions"] == "installed"
    client.post("/api/agents/config", json={"name": "Manual", "delivery": "manual"})
    assert client.get("/api/agents/config/Manual/instructions").status_code == 400
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("Lee ORCHESTRATOR.md\n")
    client.post("/api/agents/config", json={"name": "Claude 2", "delivery": "claude-hook"})
    assert client.post("/api/agents/config/Claude 2/instructions", json={"action": "install", "confirm": True}).status_code == 409
    for n in ("Codex", "Manual", "Claude 2"):
        client.delete(f"/api/agents/config/{n}")


# ---------- S2S-086: bloques desactualizados ----------
OLD_BLOCK = (
    '<!-- ai-orchestrator:start agent="Claude Code" -->\n## Spec2Ship AI Assistant\n\n'
    "Eres **Claude Code**. (versión anterior, sin Memory-First)\n"
    '<!-- ai-orchestrator:end agent="Claude Code" -->\n'
)


def _old_file(home):
    f = home / ".claude" / "CLAUDE.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("## Notas propias\n\n- algo mío\n\n" + OLD_BLOCK + "\n## Después del bloque\n\nTexto del usuario.\n")
    return f


def test_block_has_task_oriented_memory_first():
    common = ("get_task_context", "context <", "since_version", "task:<", "read_memory_node", 'known_rules="*"')
    for lang, needles in (("es", ("Memory-First, por tarea", "sin cambios", *common)),
                          ("en", ("Memory-First, per task", "unchanged", *common))):
        text = instructions.block("Claude Code", lang=lang)
        assert all(n in text for n in needles), (lang, text)


def test_old_block_is_outdated_and_refresh_rewrites_it_in_place(home):
    f = _old_file(home)
    assert instructions.status("claude-hook", "Claude Code") == "outdated"
    done = instructions.refresh_outdated([{"name": "Claude Code", "delivery": "claude-hook"}])
    assert done == [{"agent": "Claude Code", "file": str(f)}]
    text = f.read_text()
    assert instructions.status("claude-hook", "Claude Code") == "installed"
    assert "Memory-First" in text and "versión anterior" not in text
    # En su sitio: lo del usuario antes y después del bloque se conserva y en el mismo orden
    assert text.startswith("## Notas propias\n\n- algo mío\n\n<!-- ai-orchestrator:start")
    assert text.endswith("<!-- ai-orchestrator:end agent=\"Claude Code\" -->\n\n## Después del bloque\n\nTexto del usuario.\n")
    assert (home / ".claude" / "CLAUDE.md.orch-bak").read_text().count("versión anterior") == 1
    # Idempotente: un segundo refresco no cambia nada
    assert instructions.refresh_outdated([{"name": "Claude Code", "delivery": "claude-hook"}]) == []


def test_refresh_ignores_missing_manual_and_unknown(home):
    manual = home / ".gemini" / "GEMINI.md"
    manual.parent.mkdir(parents=True)
    manual.write_text("1. Lee `~/.ai-orchestrator/ORCHESTRATOR.md`.\n")
    agents = [{"name": "Antigravity", "delivery": "antigravity-hook"},   # manual
              {"name": "OpenCode", "delivery": "opencode-plugin"},       # sin archivo
              {"name": "Otro", "delivery": "manual"}, {"name": "", "delivery": "claude-hook"}]
    assert instructions.refresh_outdated(agents) == []
    assert manual.read_text() == "1. Lee `~/.ai-orchestrator/ORCHESTRATOR.md`.\n"
    assert not (home / ".config" / "opencode" / "AGENTS.md").exists()


def test_status_endpoint_reports_outdated(client, home):
    _old_file(home)
    agents = client.get("/api/agents").json()
    agents = agents.get("agents", agents) if isinstance(agents, dict) else agents
    cc = next(a for a in agents if a["name"] == "Claude Code")
    assert cc["instructions"] == "outdated"


def test_startup_refresh_updates_and_notifies(client, home):
    from app import main
    f = _old_file(home)
    main._refresh_agent_instructions()
    assert "Memory-First" in f.read_text()
    notes = client.get("/api/notifications").json()["notifications"]
    assert any(n["title"] == "Indicaciones de los agentes actualizadas" and "Claude Code" in n["body"] for n in notes)
