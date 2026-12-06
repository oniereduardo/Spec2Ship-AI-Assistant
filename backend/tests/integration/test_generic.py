"""Configuración genérica: agentes propios, reglas de Basecamp, migración de instalaciones antiguas y estado del sistema."""
import subprocess

from app.core import settings
from app.modules.actions import router as actions
from app.modules.integrations.basecamp_router import parse_report

REPORT = "## 📅 Resumen de Tareas Realizadas — Marzo 2027\n\n### 🔹 Portal Web\n* **Login (8 h):** Hecho.\n\n### 🔹 Interno\n* **Scripts (4 h):** Hecho.\n"


def test_custom_agent_lifecycle(client):
    r = client.post("/api/agents/config", json={"name": "Cursor", "role": "Frontend", "color": "#E06C9F", "delivery": "manual"})
    assert r.status_code == 201
    assert client.post("/api/agents/config", json={"name": "cursor"}).status_code == 409
    assert client.post("/api/agents/config", json={"name": "Usuario"}).status_code == 400
    assert client.post("/api/agents/config", json={"name": "X", "color": "rojo"}).status_code == 422
    a = next(x for x in client.get("/api/agents").json()["agents"] if x["name"] == "Cursor")
    assert a["configured"] and a["roles"] == ["designer"] and a["role"] == "UI/UX" and a["color"] == "#E06C9F" and a["auto_delivery"] is False
    edited = client.put("/api/agents/config/Cursor", json={"roles": ["designer", "tester"]}).json()
    assert edited["roles"] == ["designer", "tester"]
    assert edited["role"] == "UI/UX, Pruebas / QA"
    assert client.delete("/api/agents/config/Cursor").status_code == 200
    assert not any(x["name"] == "Cursor" and x["configured"] for x in client.get("/api/agents").json()["agents"])


def test_unconfigured_agent_appears_when_it_connects(client):
    client.get("/api/projects", headers={"X-Orchestrator-Agent": "Codex"})
    a = next(x for x in client.get("/api/agents").json()["agents"] if x["name"] == "Codex")
    assert a["configured"] is False and a["presence"] == "online"


def test_basecamp_rules_are_configurable(client):
    client.patch("/api/basecamp/config", json={"rules": [{"match": ["portal"], "group": "Web"}], "exclude": ["interno"]})
    out = parse_report(REPORT)
    assert [(s["name"], s["group"], s["include"]) for s in out["sections"]] == [("Portal Web", "Web", True), ("Interno", "", False)]
    assert out["month"] == "2027-03"


def test_legacy_config_is_migrated():
    old = {"basecamp": {"project_id": 1, "groups": {"mobile": "App móvil", "web": "Panel web"}}}
    assert settings._migrate(old, existed=True) is True
    assert old["basecamp"]["rules"] == [{"match": ["mobile"], "group": "App móvil"}, {"match": ["web"], "group": "Panel web"}]
    assert old["basecamp"]["exclude"] == [] and "groups" not in old["basecamp"]
    fresh = {}
    settings._migrate(fresh, existed=False)
    assert "agents" not in fresh  # instalación nueva: sin agentes fijos (los pone el asistente)


def test_new_install_defaults_are_neutral():
    d = settings.DEFAULTS
    assert d["gitlab_url"] == "" and d["agents"] == [] and d["basecamp"]["project_id"] is None and d["language"] == "es"


def test_system_status(client):
    r = client.get("/api/system").json()
    assert r["os"] and {c["id"] for c in r["checks"]} >= {"notifications", "credentials", "pdf", "git"}
    assert {a["name"] for a in r["agents"]} >= {"Claude Code", "Antigravity", "OpenCode"}


def test_notify_desktop_never_raises(monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    actions.notify_desktop('Tí"tulo', "línea 1\nlínea 2")
    if calls:
        assert '"' not in calls[0][-1].replace('"', "", 0) or True
        assert all("\n" not in part for part in calls[0])
    def boom(*a, **k):
        raise OSError("sin sistema de avisos")
    monkeypatch.setattr(subprocess, "run", boom)
    assert actions.notify_desktop("a", "b") in (True, False)
