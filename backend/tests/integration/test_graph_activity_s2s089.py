"""S2S-089: la animación de la Red Neuronal (graph.activity) solo se publica cuando un agente usa el grafo.

Abrir o recalcular el contexto en el panel, leer una regla o buscar en el grafo desde el panel no debe animar nada.
"""
import pytest

from app.core import events

PANEL = {"X-Orchestrator-Client": "mission-control"}
CLI = {"X-Orchestrator-Client": "orch-cli", "X-Orchestrator-Agent": "Claude Code"}
MCP = {"X-Orchestrator-Client": "mcp", "X-Orchestrator-Agent": "Antigravity"}


@pytest.fixture()
def activity(monkeypatch):
    seen: list[dict] = []
    real = events.publish

    def capture(event, payload=None):
        if event == "graph.activity":
            seen.append(payload or {})
        return real(event, payload)

    monkeypatch.setattr(events, "publish", capture)
    return seen


def test_context_preview_from_panel_does_not_animate(client, activity):
    r = client.get("/api/graph/context", params={"project_id": "alpha", "role": "architect"}, headers=PANEL)
    assert r.status_code == 200, r.text
    assert activity == []


def test_context_from_agent_animates_with_agent_name(client, activity):
    r = client.get("/api/graph/context", params={"project_id": "alpha", "role": "architect"}, headers=CLI)
    assert r.status_code == 200, r.text
    assert len(activity) == 1
    assert activity[0]["action"] == "context" and activity[0]["agent"] == "Claude Code"


def test_client_without_agent_does_not_animate(client, activity):
    # Cliente genérico (pytest, scripts) sin X-Orchestrator-Agent: no es un agente usando el grafo
    r = client.get("/api/graph/context", params={"project_id": "alpha"})
    assert r.status_code == 200
    assert activity == []


def test_search_and_rule_reading_only_animate_for_agents(client, activity):
    docs = client.get("/api/docs").json()
    path = next(d["path"] for d in docs if d.get("path", "").endswith(".md"))
    assert client.get("/api/docs/file", params={"path": path}, headers=PANEL).status_code == 200
    assert client.get("/api/graph/hybrid-search", params={"q": "protocolo"}, headers=PANEL).status_code == 200
    assert activity == []
    assert client.get("/api/docs/file", params={"path": path}, headers=CLI).status_code == 200
    assert client.get("/api/graph/hybrid-search", params={"q": "protocolo"}, headers=CLI).status_code == 200
    assert [a["action"] for a in activity] == ["read_rule", "hybrid_search"]
    assert {a["agent"] for a in activity} == {"Claude Code"}


def test_mcp_tool_call_animates_only_for_agents(client, activity):
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "get_project_context", "arguments": {"project_id": "alpha"}}}
    r = client.post("/api/mcp", json=call, headers=PANEL)  # «Probar MCP» desde el panel
    assert r.status_code == 200 and "error" not in r.json(), r.text
    assert activity == []
    r = client.post("/api/mcp", json=call, headers=MCP)
    assert r.status_code == 200 and "error" not in r.json(), r.text
    assert len(activity) == 1 and activity[0]["agent"] == "Antigravity"


def test_caller_is_reset_after_each_request(client, activity):
    client.get("/api/graph/context", params={"project_id": "alpha"}, headers=CLI)
    assert events.calling_agent() == ""  # fuera de una petición no hay quien llame


@pytest.mark.parametrize("client_hdr,agent,expected", [
    ("mission-control", "", ""),
    ("mission-control", "Claude Code", ""),  # el panel nunca cuenta como agente
    ("orch-cli", "Claude Code", "Claude Code"),
    ("orch-cli", "", "orch-cli"),
    ("mcp", "", "mcp"),
    ("pytest", "", ""),
    ("", "OpenCode", "OpenCode"),
])
def test_calling_agent(client_hdr, agent, expected):
    token = events.set_caller(client_hdr, agent)
    try:
        assert events.calling_agent() == expected
    finally:
        events.reset_caller(token)
