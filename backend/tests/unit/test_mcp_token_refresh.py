"""Token del MCP del orquestador en las configuraciones de los agentes: se repara al arrancar y al regenerarlo."""
import json
from pathlib import Path

from app.core import settings
from app.modules.integrations import mcps_service

URL = "http://127.0.0.1:8000/api/mcp"


def _configs(tmp_path, monkeypatch, token):
    oc = tmp_path / "opencode.json"
    oc.write_text(json.dumps({"mcp": {
        "spec2ship-memory-graph": {"type": "remote", "url": URL, "enabled": True,
                                   "headers": {"X-Orchestrator-Client": "mcp", "X-Orchestrator-Agent": "OpenCode",
                                               "Authorization": "Bearer orch_viejo"}},
        "otro": {"type": "remote", "url": "https://example.com/mcp", "headers": {"Authorization": "Bearer ajeno"}},
    }}))
    ag = tmp_path / "mcp_config.json"
    ag.write_text(json.dumps({"mcpServers": {"spec2ship-memory-graph": {"serverUrl": URL}}}))
    ok = tmp_path / "claude.json"
    ok.write_text(json.dumps({"mcpServers": {"spec2ship-memory-graph": {"type": "http", "url": URL, "headers": {
        "X-Orchestrator-Client": "mcp", "Authorization": f"Bearer {token}"}}}}, indent=1))
    bad = tmp_path / "roto.json"
    bad.write_text("{ // jsonc\n}")
    monkeypatch.setitem(mcps_service._AGENT_MCP_PATHS, "opencode", [oc])
    monkeypatch.setitem(mcps_service._AGENT_MCP_PATHS, "antigravity", [ag])
    monkeypatch.setitem(mcps_service._AGENT_MCP_PATHS, "claude", [ok])
    monkeypatch.setitem(mcps_service._AGENT_MCP_PATHS, "cursor", [bad])
    return oc, ag, ok, bad


def test_refresh_updates_only_stale_local_entries(tmp_path, monkeypatch):
    token = settings.load()["token"]
    oc, ag, ok, bad = _configs(tmp_path, monkeypatch, token)
    before_ok = ok.read_text()
    fixed = mcps_service.refresh_local_mcp_headers()
    assert sorted((Path(f["file"]).name, f["entry"]) for f in fixed) == [
        ("mcp_config.json", "spec2ship-memory-graph"), ("opencode.json", "spec2ship-memory-graph")]
    o = json.loads(oc.read_text())["mcp"]
    assert o["spec2ship-memory-graph"]["headers"] == {"X-Orchestrator-Client": "mcp", "X-Orchestrator-Agent": "OpenCode",
                                                      "Authorization": f"Bearer {token}"}
    assert o["otro"]["headers"]["Authorization"] == "Bearer ajeno"  # MCP ajeno: no se toca
    assert json.loads(ag.read_text())["mcpServers"]["spec2ship-memory-graph"]["headers"]["Authorization"] == f"Bearer {token}"
    assert (tmp_path / "opencode.json.bak").read_text().count("orch_viejo") == 1
    assert ok.read_text() == before_ok and bad.read_text() == "{ // jsonc\n}"  # al día o ilegible: intactos
    assert mcps_service.refresh_local_mcp_headers() == []  # idempotente


def test_regenerating_the_token_updates_the_agents(client, tmp_path, monkeypatch):
    old = settings.load()["token"]
    oc, *_ = _configs(tmp_path, monkeypatch, old)
    r = client.post("/api/settings/token")
    new = r.json().get("token")
    settings.update({"token": old})  # el resto de pruebas usa el token de la sesión
    assert r.status_code == 200, r.text
    assert str(oc) in r.json()["agents_updated"]
    assert json.loads(oc.read_text())["mcp"]["spec2ship-memory-graph"]["headers"]["Authorization"] == f"Bearer {new}"


def test_well_known_is_json_404_not_the_panel(client):
    r = client.get("/.well-known/oauth-authorization-server")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")


def test_copilot_entry_gets_http_type_and_tools(tmp_path, monkeypatch):
    token = settings.load()["token"]
    cp = tmp_path / "mcp-config.json"
    cp.write_text(json.dumps({"mcpServers": {"spec2ship-memory-graph": {"url": URL, "headers": {
        "X-Orchestrator-Client": "mcp", "Authorization": f"Bearer {token}"}}}}))
    for fam in list(mcps_service._AGENT_MCP_REL_PATHS):
        monkeypatch.setitem(mcps_service._AGENT_MCP_PATHS, fam, [])
    monkeypatch.setitem(mcps_service._AGENT_MCP_PATHS, "copilot", [cp])
    assert mcps_service.refresh_local_mcp_headers() == [{"file": str(cp), "entry": "spec2ship-memory-graph"}]
    e = json.loads(cp.read_text())["mcpServers"]["spec2ship-memory-graph"]
    assert e["type"] == "http" and e["tools"] == ["*"] and e["headers"]["Authorization"] == f"Bearer {token}"
    assert mcps_service._format_agent_mcp_entry("copilot", {"type": "http", "url": URL})[1]["type"] == "http"


def test_mcp_http_transport_rules(client):
    from fastapi.testclient import TestClient
    from app.main import app

    token = settings.load()["token"]
    raw = TestClient(app, base_url="http://127.0.0.1:8000")  # sin las cabeceras por defecto del fixture
    init = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    # Con el token válido basta, aunque el cliente no envíe X-Orchestrator-Client
    assert raw.post("/api/mcp", json=init, headers={"Authorization": f"Bearer {token}"}).status_code == 200
    # Sin token ni cabecera: sigue rechazado
    assert raw.post("/api/mcp", json=init).status_code == 403
    assert raw.post("/api/mcp", json=init, headers={"Authorization": "Bearer otro"}).status_code == 403
    # Notificaciones: 202 sin cuerpo; GET: 405
    r = client.post("/api/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert r.status_code == 202 and r.content == b""
    assert client.get("/api/mcp").status_code == 405
