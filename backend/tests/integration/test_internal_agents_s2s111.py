"""S2S-111: «Spec2Ship Probe» (el backend probando su propio MCP) no es un agente: no se registra, no sale en Agentes,
no se puede añadir con ese nombre y nunca recibe tareas, aunque una instalación lo tenga ya en su configuración."""
from datetime import datetime, timedelta, timezone

from app.core import settings
from app.modules.agents.service import PROBE_AGENT, touch
from app.modules.tasks.repository import session

PANEL = {"X-Orchestrator-Client": "mission-control"}


def _seen(name: str) -> None:
    ts = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    with session() as conn:
        conn.execute("INSERT INTO agents(name,last_seen,requests) VALUES(?,?,1) ON CONFLICT(name) DO UPDATE SET "
                     "last_seen=excluded.last_seen", (name, ts))


def test_probe_identity_is_never_an_agent_nor_gets_tasks(client):
    prev = settings.load()
    # Como en una instalación real: el sondeo quedó configurado como agente architect y activo.
    probe = {"name": PROBE_AGENT, "roles": ["architect"], "delivery": "none", "color": "#D97757"}
    settings.update({"auto_assign": True, "agents": [*prev.get("agents", []), probe],
                     "disabled_agents": ["Claude Code", "Antigravity", "OpenCode"]})
    _seen(PROBE_AGENT)
    try:
        r = client.post("/api/agents/config", json={"name": "Arch-111", "roles": ["architect"], "delivery": "manual"})
        assert r.status_code == 201, r.text
        # inactivo: si el sondeo contara como agente, le llegaría la tarea por ser el único architect activo
        with session() as conn:
            conn.execute("DELETE FROM agents WHERE name='Arch-111'")

        t = client.post("/api/tasks", json={"project_id": "alpha", "title": "Decidir la arquitectura del caché",
                                            "required_role": "architect"}, headers=PANEL).json()
        assert t["agent"] == "Arch-111"

        names = [a["name"] for a in client.get("/api/agents").json()["agents"]]
        assert PROBE_AGENT not in names and "Spec2Ship" not in names

        r = client.post("/api/agents/config", json={"name": PROBE_AGENT, "roles": ["developer"], "delivery": "manual"})
        assert r.status_code == 400

        with session() as conn:
            conn.execute("DELETE FROM agents WHERE name=?", (PROBE_AGENT,))
        touch(PROBE_AGENT, "alpha")
        with session() as conn:
            assert conn.execute("SELECT COUNT(*) FROM agents WHERE name=?", (PROBE_AGENT,)).fetchone()[0] == 0
    finally:
        client.delete("/api/agents/config/Arch-111")
        settings.update({k: prev.get(k) for k in ("auto_assign", "agents", "disabled_agents")})


def test_bare_file_names_in_a_plan_are_resolved_or_dropped(tmp_path):
    """Un nombre suelto del plan (`router.py`) no reserva nada por sí mismo: se resuelve a su ruta si es único en el
    repositorio, se queda si existe en la raíz y se descarta si ya está reservado con su ruta, es ambiguo o no existe."""
    import subprocess

    from app.modules.tasks.file_locks import _resolve_bare_names

    for f in ("README.md", "a/router.py", "b/router.py", "c/unico.py", "app/sub/solo.dart"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    got = _resolve_bare_names(["a/router.py", "router.py", "README.md", "unico.py", "otro.py", "lib/*.dart"], str(tmp_path))
    assert got == ["a/router.py", "README.md", "c/unico.py", "lib/*.dart"]
    assert _resolve_bare_names(["router.py"], str(tmp_path)) == []  # ambiguo: a/ y b/
    # proyecto en una subcarpeta del repositorio: rutas relativas a la subcarpeta
    assert _resolve_bare_names(["solo.dart"], str(tmp_path / "app")) == ["sub/solo.dart"]
