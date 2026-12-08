"""S2S-099: Memory-First garantizado. Spec2Ship entrega el contexto de la tarea a cada agente (buzón, claim, paso a
in_progress, commit), lo deja en el log de la tarea, anima la Red Neuronal y no deja a un agente hacer commits de una
tarea cuyo contexto nunca recibió."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from app.core import events
from app.modules.memory_graph import repository
from app.modules.tasks.service import insert_task

ORCH = Path(__file__).resolve().parents[3] / "bin" / "orch"
PANEL = {"X-Orchestrator-Client": "mission-control"}
AGENTS = ("Claude Code", "Antigravity", "OpenCode")
PLAN = "## 1. Ficha\n\nPlan de prueba.\n"


def cli(agent: str = "Claude Code") -> dict:
    return {"X-Orchestrator-Client": "orch-cli", "X-Orchestrator-Agent": agent}


def _task(code: str, status: str = "planning", **extra) -> dict:
    with repository.session() as conn:
        return insert_task(conn, {"project_id": "alpha", "code": code, "title": f"Tarea {code}", "status": status,
                                  "plan": PLAN, "files": ["lib/main.dart"], **extra})


def _context_logs(client, task_id: int) -> list[dict]:
    return [lg for lg in client.get(f"/api/tasks/{task_id}/logs").json() if lg["kind"] == "context"]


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


def test_ca02_ca04_each_new_version_is_logged_once_and_last_returns_unchanged(client):
    t = _task("MF-001")
    r = client.get("/api/graph/task-context", params={"task": t["id"]}, headers=cli()).json()
    assert r["task"]["code"] == "MF-001" and r["version"]
    logs = _context_logs(client, t["id"])
    assert len(logs) == 1
    assert logs[0]["agent"] == "Claude Code" and "versión " + r["version"] in logs[0]["message"]
    data = logs[0]["data"] if isinstance(logs[0]["data"], dict) else json.loads(logs[0]["data"])
    assert data == {"agent": "Claude Code", "version": r["version"], "tokens": r["estimated_tokens"], "via": "consulta"}

    again = client.get("/api/graph/task-context", params={"task": t["id"], "since_version": "last", "via": "buzon"},
                       headers=cli()).json()
    assert again == {"task": "MF-001", "unchanged": True, "version": r["version"]}
    assert len(_context_logs(client, t["id"])) == 1  # misma versión: no se repite el log

    # otro agente aún no la tiene: con «last» recibe el contexto completo
    other = client.get("/api/graph/task-context", params={"task": t["id"], "since_version": "last"}, headers=cli("OpenCode")).json()
    assert other.get("unchanged") is None and other["version"] == r["version"]

    # el panel (vista previa) no es un agente: ni log ni entrega
    client.get("/api/graph/task-context", params={"task": t["id"]}, headers=PANEL)
    assert len(_context_logs(client, t["id"])) == 2


def test_ca03_claim_by_an_agent_returns_the_context(client):
    t = _task("MF-002")
    r = client.post("/api/actions/claim", json={"task_id": t["id"], "agent": "Antigravity"}, headers=cli("Antigravity"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "in_progress" and body["context"]["task"]["code"] == "MF-002"
    assert [lg["agent"] for lg in _context_logs(client, t["id"])] == ["Antigravity"]

    # el panel asignándola a un agente no le entrega nada a ese agente
    t2 = _task("MF-003")
    body2 = client.post("/api/actions/claim", json={"task_id": t2["id"], "agent": "OpenCode"}, headers=PANEL).json()
    assert "context" not in body2 and _context_logs(client, t2["id"]) == []


def test_ca05_moving_to_in_progress_returns_the_context_or_unchanged(client):
    t = _task("MF-004", status="testing")
    r = client.patch(f"/api/tasks/{t['id']}", json={"status": "in_progress"}, headers=cli()).json()
    assert r["status"] == "in_progress" and r["context"]["task"]["code"] == "MF-004"
    client.patch(f"/api/tasks/{t['id']}", json={"status": "testing"}, headers=cli())
    r2 = client.patch(f"/api/tasks/{t['id']}", json={"status": "in_progress"}, headers=cli()).json()
    assert r2["context"] == {"task": "MF-004", "unchanged": True, "version": r["context"]["version"]}
    # el panel mueve la tarjeta: sin contexto
    client.patch(f"/api/tasks/{t['id']}", json={"status": "testing"}, headers=PANEL)
    assert "context" not in client.patch(f"/api/tasks/{t['id']}", json={"status": "in_progress"}, headers=PANEL).json()


def test_ca06_delivered_endpoint_and_subtasks_count_as_their_parent(client):
    t = _task("MF-005")
    with repository.session() as conn:
        sub = insert_task(conn, {"project_id": "alpha", "parent_id": t["id"], "code": "MF-005.1", "title": "Sub"})
    q = {"task": "MF-005.1", "agent": "Claude Code", "project_id": "alpha"}
    assert client.get("/api/graph/task-context/delivered", params=q).json()["delivered"] is False
    client.get("/api/graph/task-context", params={"task": "MF-005"}, headers=cli())
    d = client.get("/api/graph/task-context/delivered", params=q).json()
    assert d["delivered"] is True and d["task"] == "MF-005" and d["version"]
    assert client.get("/api/graph/task-context/delivered", params={**q, "agent": "OpenCode"}).json()["delivered"] is False
    assert sub["parent_id"] == t["id"]


def test_ca08_ca09_every_delivery_animates_the_graph_for_each_agent(client, activity):
    for i, agent in enumerate(AGENTS):
        t = _task(f"MF-01{i}")
        body = client.post("/api/actions/claim", json={"task_id": t["id"], "agent": agent}, headers=cli(agent)).json()
        assert body["context"]["task"]["code"] == f"MF-01{i}"
        for other in AGENTS:
            d = client.get("/api/graph/task-context/delivered",
                           params={"task": f"MF-01{i}", "agent": other, "project_id": "alpha"}).json()
            assert d["delivered"] is (other == agent)
    claims = [a for a in activity if a.get("action") == "task_context"]
    assert [(a["agent"], a["via"]) for a in claims] == [(a, "claim") for a in AGENTS]
    assert all("project:alpha" in a["node_ids"] for a in claims)


# ---------------------------------------------------------------- hook commit-msg con git y bin/orch reales

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def live_server(root):
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                            cwd=Path(__file__).resolve().parents[2], env={**os.environ},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            urllib.request.urlopen(url + "/api/health", timeout=1)
            break
        except OSError:
            time.sleep(0.2)
    yield url
    proc.terminate()
    proc.wait(5)


def _commit(repo: Path, url: str, message: str, agent: str | None, claudecode: bool = False):
    from app.core import settings
    # un archivo que no reserva ninguna tarea: aquí solo se prueba el hook commit-msg (no el pre-commit de S2S-108)
    (repo / "notas-mf.txt").write_text(f"{time.time()}\n")
    env = {k: v for k, v in os.environ.items() if k not in ("ORCH_AGENT", "CLAUDECODE")}
    env.update({"ORCH_API": url, "ORCH_TOKEN": settings.load()["token"], "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "t@example.com"})
    if agent:
        env["ORCH_AGENT"] = agent
    if claudecode:
        env["CLAUDECODE"] = "1"
    subprocess.run(["git", "-C", str(repo), "add", "notas-mf.txt"], check=True, env=env)
    r = subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", message], capture_output=True, text=True,
                       env=env, timeout=60)
    r.out = r.stdout + r.stderr  # git pasa la salida de los hooks por stderr
    return r


def test_ca06_ca07_commit_msg_hook_blocks_agents_without_context(client, live_server, root):
    repo = root / "repos" / "alpha"
    prev = client.get("/api/git-guard").json()["enabled"]
    g = client.put("/api/git-guard", json={"enabled": True}).json()
    alpha = next(p for p in g["projects"] if p["id"] == "alpha")
    assert alpha["commit_msg"]["enabled"] and Path(alpha["commit_msg"]["hook"]).is_file()
    try:
        _task("MF-020")
        # CA-06: el agente no tiene el contexto → rechazado, se le entrega y el segundo intento pasa
        first = _commit(repo, live_server, "feat(app): [MF-020] cambio", "Antigravity")
        assert first.returncode != 0
        assert "Commit rechazado: Antigravity" in first.out and "Tarea MF-020" in first.out
        assert _commit(repo, live_server, "feat(app): [MF-020] cambio", "Antigravity").returncode == 0
        logs = _context_logs(client, client.get("/api/tasks/by-code/alpha/MF-020").json()["id"])
        assert [(lg["agent"], "en un commit" in lg["message"]) for lg in logs] == [("Antigravity", True)]

        # Claude Code se reconoce por su terminal (CLAUDECODE=1) aunque no ponga ORCH_AGENT
        _task("MF-021")
        cc = _commit(repo, live_server, "fix(app): [MF-021] arreglo", None, claudecode=True)
        assert cc.returncode != 0 and "Commit rechazado: Claude Code" in cc.out

        # CA-07: una persona (sin ORCH_AGENT ni CLAUDECODE), un mensaje sin código o un código desconocido pasan
        _task("MF-022")
        assert _commit(repo, live_server, "fix(app): [MF-022] lo hago yo", None).returncode == 0
        assert _commit(repo, live_server, "chore: sin tarea", "OpenCode").returncode == 0
        assert _commit(repo, live_server, "chore: [ZZ-999] de otro proyecto", "OpenCode").returncode == 0
    finally:
        client.put("/api/git-guard", json={"enabled": prev})
    assert not (Path(alpha["commit_msg"]["hook"]).is_file() and not prev)

    # CA-07: con la protección apagada no hay hook commit-msg: el agente sin contexto también pasa
    if not prev:
        _task("MF-023")
        assert _commit(repo, live_server, "feat(app): [MF-023] sin hook", "OpenCode").returncode == 0


def test_ca01_inbox_hook_brings_the_task_context_then_unchanged(client, live_server, root):
    from app.core import settings
    t = _task("MF-030")
    env = {**os.environ, "ORCH_API": live_server, "ORCH_TOKEN": settings.load()["token"], "ORCH_AGENT": "OpenCode"}
    payload = json.dumps({"cwd": str(root / "repos" / "alpha")})

    def deliver(body: str) -> str:
        client.post("/api/messages", json={"body": body, "recipient": "OpenCode", "project_id": "alpha", "task_id": t["id"]})
        out = subprocess.run([sys.executable, str(ORCH), "inbox", "--hook=plain", "--agent=OpenCode"], input=payload,
                             capture_output=True, text=True, env=env, timeout=30)
        assert out.returncode == 0, out.stderr
        return out.stdout

    first = deliver("Revisa el plan")
    assert "Revisa el plan" in first and "🧠 Contexto de la memoria" in first and "Tarea MF-030" in first
    second = deliver("Otra cosa")
    assert "Otra cosa" in second and "Sin cambios en el contexto de MF-030" in second
    assert [lg["agent"] for lg in _context_logs(client, t["id"])] == ["OpenCode"]
