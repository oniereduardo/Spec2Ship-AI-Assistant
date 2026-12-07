"""Buzón: mensajes del usuario a los agentes, lectura y presencia (incluye el hook de Claude Code)."""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ORCH = Path(__file__).resolve().parents[3] / "bin" / "orch"


def test_inbox_and_read(client):
    m = client.post("/api/messages", json={"body": "Revisa NW-1", "recipient": "Antigravity", "project_id": "alpha"}).json()
    unread = client.get("/api/inbox", params={"agent": "Antigravity"}).json()
    assert any(x["id"] == m["id"] for x in unread)
    a = next(x for x in client.get("/api/agents").json()["agents"] if x["name"] == "Antigravity")
    assert a["unread"] >= 1 and isinstance(a["auto_delivery"], bool)
    client.post("/api/inbox/read", json={"reader": "Antigravity", "ids": [m["id"]]})
    assert not any(x["id"] == m["id"] for x in client.get("/api/inbox", params={"agent": "Antigravity"}).json())


def test_agent_header_marks_presence(client):
    client.get("/api/projects", headers={"X-Orchestrator-Agent": "OpenCode"})
    a = next(x for x in client.get("/api/agents").json()["agents"] if x["name"] == "OpenCode")
    assert a["presence"] == "online"


def test_edit_own_message_and_delete_any_message(client):
    """Desde los chats se editan mensajes propios y se elimina cualquier mensaje."""
    task = client.post("/api/tasks", json={
        "project_id": "alpha", "title": "Editar conversación", "agent": "OpenCode",
    }).json()
    mine = client.post("/api/messages", json={
        "body": "Texto original", "recipient": "OpenCode", "task_id": task["id"],
    }).json()
    answer = client.post("/api/messages", json={
        "body": "Respuesta del agente", "sender": "OpenCode", "recipient": "Usuario",
        "task_id": task["id"], "reply_to": mine["id"], "kind": "answer",
    }).json()

    edited = client.patch(f"/api/messages/{mine['id']}", json={"body": "  Texto corregido  "})
    assert edited.status_code == 200
    assert edited.json()["body"] == "Texto corregido"
    for key in ("sender", "recipient", "task_id", "project_id", "kind", "created_at"):
        assert edited.json()[key] == mine[key]

    client.post("/api/inbox/read", json={"reader": "OpenCode", "ids": [mine["id"]]})
    marked_read = next(
        m for m in client.get(f"/api/tasks/{task['id']}").json()["messages"] if m["id"] == mine["id"]
    )
    assert marked_read["read_at"] and marked_read["read_by"] == "OpenCode"

    retargeted = client.patch(f"/api/messages/{mine['id']}", json={
        "body": "Texto corregido",
        "recipient": "Antigravity",
    })
    assert retargeted.status_code == 200
    assert retargeted.json()["recipient"] == "Antigravity"
    assert retargeted.json()["read_at"] is None
    assert retargeted.json()["read_by"] is None
    assert client.get(f"/api/tasks/{task['id']}").json()["agent"] == "Antigravity"

    broadcast = client.patch(f"/api/messages/{mine['id']}", json={
        "body": "Texto corregido",
        "recipient": "*",
    })
    assert broadcast.status_code == 200
    assert client.get(f"/api/tasks/{task['id']}").json()["agent"] == ""

    # La restricción de edición se aplica en el backend, no solo ocultando botones.
    assert client.patch(f"/api/messages/{answer['id']}", json={"body": "Manipulado"}).status_code == 403
    assert client.patch(f"/api/messages/{mine['id']}", json={"body": "   "}).status_code == 400
    assert client.patch("/api/messages/999999999", json={"body": "Nada"}).status_code == 404

    # Se puede borrar tanto una respuesta del agente como un mensaje propio.
    assert client.delete(f"/api/messages/{answer['id']}").json() == {"deleted": answer["id"]}
    assert client.delete(f"/api/messages/{mine['id']}").status_code == 200
    remaining = client.get(f"/api/tasks/{task['id']}").json()["messages"]
    assert not {mine["id"], answer["id"]} & {m["id"] for m in remaining}
    conversation = client.get("/api/messages", params={"agent": "OpenCode"}).json()
    assert not {mine["id"], answer["id"]} & {m["id"] for m in conversation}
    assert client.delete(f"/api/messages/{mine['id']}").status_code == 404


def test_message_edit_errors_are_translated(client):
    message = client.post("/api/messages", json={
        "body": "Respuesta", "sender": "OpenCode", "recipient": "Usuario",
    }).json()
    r = client.patch(f"/api/messages/{message['id']}", json={"body": "Cambiado"},
                     headers={"X-Orchestrator-Lang": "en"})
    assert r.status_code == 403 and r.json()["detail"] == "You can only edit your own messages"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def live_server(root):
    """Uvicorn real sobre el mismo ORCH_ROOT temporal, para probar bin/orch de extremo a extremo."""
    port = _free_port()
    env = {**os.environ}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                            cwd=Path(__file__).resolve().parents[2], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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


def _orch(url, *args, stdin="", agent="Claude Code"):
    from app.core import settings
    env = {**os.environ, "ORCH_API": url, "ORCH_TOKEN": settings.load()["token"], "ORCH_AGENT": agent}
    return subprocess.run([sys.executable, str(ORCH), *args], input=stdin, capture_output=True, text=True, env=env, timeout=20)


def test_hook_delivers_and_marks_read(client, live_server, root):
    m = client.post("/api/messages", json={"body": "PRUEBA hook", "recipient": "Claude Code", "project_id": "alpha"}).json()
    payload = json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": str(root / "repos" / "alpha" / "lib")})
    out = _orch(live_server, "inbox", "--hook", stdin=payload)
    assert out.returncode == 0
    data = json.loads(out.stdout)
    assert data["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    assert "PRUEBA hook" in data["hookSpecificOutput"]["additionalContext"]
    again = _orch(live_server, "inbox", "--hook", stdin=payload)
    assert again.stdout.strip() == ""  # ya leído
    read = client.get("/api/inbox", params={"agent": "Claude Code", "unread": "false"}).json()
    assert next(x for x in read if x["id"] == m["id"])["read_by"] == "Claude Code"


def test_hook_is_silent_outside_projects_and_without_backend(live_server, tmp_path):
    # Una carpeta vacía y propia: «/tmp» no vale, en Linux contiene los proyectos de prueba (y la carpeta padre de
    # proyectos registrados sí recibe sus mensajes).
    assert _orch(live_server, "inbox", "--hook", stdin=json.dumps({"cwd": str(tmp_path)})).stdout == ""
    dead = _orch("http://127.0.0.1:9", "inbox", "--hook", stdin="{}")
    assert dead.returncode == 0 and dead.stdout == ""


def test_reply_reaches_user(client, live_server):
    m = client.post("/api/messages", json={"body": "¿Usas Isar?", "recipient": "Claude Code", "project_id": "alpha"}).json()
    r = _orch(live_server, "reply", str(m["id"]), "Sí, Isar 3")
    assert r.returncode == 0, r.stderr
    mine = client.get("/api/inbox", params={"agent": "Usuario"}).json()
    assert any(x["body"] == "Sí, Isar 3" and x["reply_to"] == m["id"] for x in mine)


def test_reply_inherits_task_and_exposes_quoted_context(client, live_server, root):
    """Responder desde el chat de una tarea hereda tarea/proyecto y guarda la cita."""
    t = client.post("/api/tasks", json={"project_id": "alpha", "title": "Aclarar almacenamiento"}).json()
    q = client.post("/api/messages", json={
        "body": "¿Usamos Isar o Hive?", "sender": "OpenCode", "recipient": "Usuario",
        "task_id": t["id"], "kind": "question",
    }).json()
    r = client.post("/api/messages", json={
        "body": "Usa Isar 3", "recipient": "Antigravity", "reply_to": q["id"],
    }).json()
    # La respuesta aparece en la misma conversación aunque el destinatario sea otro agente.
    assert r["task_id"] == t["id"] and r["project_id"] == "alpha"
    assert r["reply_to"] == q["id"]

    messages = {m["id"]: m for m in client.get(f"/api/tasks/{t['id']}").json()["messages"]}
    assert messages[r["id"]]["reply_sender"] == "OpenCode"
    assert messages[r["id"]]["reply_body"] == "¿Usamos Isar o Hive?"
    assert messages[r["id"]]["reply_kind"] == "question"

    # El buzón del agente nuevo incluye la cita, sin depender de que la escribiera él.
    inbox = {m["id"]: m for m in client.get("/api/inbox", params={"agent": "Antigravity"}).json()}
    assert inbox[r["id"]]["reply_sender"] == "OpenCode"
    assert inbox[r["id"]]["reply_body"] == "¿Usamos Isar o Hive?"

    # Y también llega citada al hook de entrega (texto plano de OpenCode/Antigravity).
    assert client.post("/api/inbox/read", json={"reader": "Antigravity", "ids": [r["id"]]}).status_code == 200
    client.post("/api/messages", json={
        "body": "Usa Isar 3", "recipient": "Antigravity", "reply_to": q["id"],
    })
    out = _orch(live_server, "inbox", "--hook=plain",
                stdin=json.dumps({"cwd": str(root / "repos" / "alpha")}), agent="Antigravity")
    assert out.returncode == 0, out.stderr
    assert "En respuesta a OpenCode" in out.stdout
    assert "¿Usamos Isar o Hive?" in out.stdout
    assert "Usa Isar 3" in out.stdout


def test_reply_to_missing_message_is_rejected(client):
    r = client.post("/api/messages", json={"body": "Respuesta huérfana", "reply_to": 999999999})
    assert r.status_code == 400
    assert r.json()["detail"] == "El mensaje al que respondes no existe"


def test_edit_and_retarget_reply_preserves_quote_and_delete_parent_sets_null(client, live_server, root):
    """Editar/reasignar una respuesta conserva su cita al nuevo agente y borrar el mensaje padre no rompe el hilo."""
    t = client.post("/api/tasks", json={"project_id": "alpha", "title": "Revisar cita editada", "agent": "Antigravity"}).json()
    q = client.post("/api/messages", json={
        "body": "[Artefacto adjunto: Plan técnico | alpha/plan.md | /tmp/plan.md]",
        "sender": "OpenCode",
        "recipient": "Usuario",
        "task_id": t["id"],
        "kind": "question",
    }).json()
    r = client.post("/api/messages", json={
        "body": "Revisado",
        "recipient": "Antigravity",
        "reply_to": q["id"],
        "kind": "answer",
    }).json()
    assert r["task_id"] == t["id"] and r["reply_to"] == q["id"]

    # Marcar leído por Antigravity, luego editar y reasignar a GitHub Copilot
    client.post("/api/inbox/read", json={"reader": "Antigravity", "ids": [r["id"]]})
    edited = client.patch(f"/api/messages/{r['id']}", json={
        "body": "Revisado con cambios",
        "recipient": "GitHub Copilot",
    })
    assert edited.status_code == 200
    ev = edited.json()
    assert ev["body"] == "Revisado con cambios"
    assert ev["recipient"] == "GitHub Copilot"
    assert ev["reply_to"] == q["id"]
    assert ev["read_at"] is None and ev["read_by"] is None
    assert client.get(f"/api/tasks/{t['id']}").json()["agent"] == "GitHub Copilot"

    # El buzón del nuevo agente recibe la cita con el adjunto original
    inbox = {m["id"]: m for m in client.get("/api/inbox", params={"agent": "GitHub Copilot"}).json()}
    assert inbox[r["id"]]["reply_sender"] == "OpenCode"
    assert "Artefacto adjunto: Plan técnico" in inbox[r["id"]]["reply_body"]

    # Borrar el mensaje padre deja reply_to=None (ON DELETE SET NULL) sin romper el hilo
    assert client.delete(f"/api/messages/{q['id']}").status_code == 200
    thread = {m["id"]: m for m in client.get(f"/api/tasks/{t['id']}").json()["messages"]}
    assert r["id"] in thread and thread[r["id"]]["reply_to"] is None
    client.post("/api/inbox/read", json={"reader": "GitHub Copilot", "ids": [r["id"]]})


def test_monthly_draft_request_reaches_claude_inbox(client):
    body = "Redacta el reporte mensual (📅 Resumen de Tareas Realizadas — Noviembre 2026) y guarda con orch artifact save --type monthly."
    r = client.post("/api/messages", json={"sender": "Usuario", "recipient": "Claude Code", "project_id": None, "body": body})
    assert r.status_code == 201
    mid = r.json()["id"]
    inbox = client.get("/api/inbox", params={"agent": "Claude Code"}).json()
    assert any(x["id"] == mid and "--type monthly" in x["body"] for x in inbox)
    client.post("/api/inbox/read", json={"reader": "Claude Code", "ids": [mid]})


def test_hook_antigravity_and_opencode_plain(client, live_server, root):
    # Antigravity: formato injectSteps + {} cuando no hay mensajes o sin backend
    m_agy = client.post("/api/messages", json={"body": "PRUEBA antigravity", "recipient": "Antigravity", "project_id": "alpha"}).json()
    agy_in = json.dumps({"hookEventName": "PreInvocation", "workspacePaths": [str(root / "repos" / "alpha")]})
    out = _orch(live_server, "inbox", "--hook=antigravity", stdin=agy_in, agent="Antigravity")
    assert out.returncode == 0
    data = json.loads(out.stdout)
    assert "PRUEBA antigravity" in data["injectSteps"][0]["systemMessage"]["systemMessage"]
    empty = _orch(live_server, "inbox", "--hook=antigravity", stdin=agy_in, agent="Antigravity")
    assert empty.returncode == 0 and json.loads(empty.stdout) == {}
    dead = _orch("http://127.0.0.1:9", "inbox", "--hook=antigravity", stdin="{}", agent="Antigravity")
    assert dead.returncode == 0 and json.loads(dead.stdout) == {}
    read = client.get("/api/inbox", params={"agent": "Antigravity", "unread": "false"}).json()
    assert next(x for x in read if x["id"] == m_agy["id"])["read_by"] == "Antigravity"

    # OpenCode (--hook=plain): texto plano y vacío si no hay mensajes
    m_oc = client.post("/api/messages", json={"body": "PRUEBA opencode", "recipient": "OpenCode", "project_id": "alpha"}).json()
    oc_in = json.dumps({"cwd": str(root / "repos" / "alpha")})
    out_oc = _orch(live_server, "inbox", "--hook=plain", stdin=oc_in, agent="OpenCode")
    assert out_oc.returncode == 0 and "PRUEBA opencode" in out_oc.stdout
    again_oc = _orch(live_server, "inbox", "--hook=plain", stdin=oc_in, agent="OpenCode")
    assert again_oc.returncode == 0 and again_oc.stdout.strip() == ""
    read_oc = client.get("/api/inbox", params={"agent": "OpenCode", "unread": "false"}).json()
    assert next(x for x in read_oc if x["id"] == m_oc["id"])["read_by"] == "OpenCode"


def test_copilot_user_prompt_hook_delivers_and_marks_web_chat_messages(root):
    pending = [{
        "id": 821,
        "kind": "comment",
        "body": "MENSAJE WEB PARA COPILOT",
        "project_id": "alpha",
        "task_id": None,
    }]
    read_events = []

    class Handler(BaseHTTPRequestHandler):
        def _json(self, data):
            payload = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            path = urllib.parse.urlsplit(self.path).path
            if path == "/api/projects":
                self._json([{"id": "alpha", "path": str(root / "repos" / "alpha")}])
            elif path == "/api/inbox":
                self._json(pending)
            else:
                self._json([])

        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            read_events.append(json.loads(self.rfile.read(size)))
            pending.clear()
            self._json({"marked": 1})

        def log_message(self, _format, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    event = json.dumps({
        "sessionId": "copilot-test",
        "timestamp": "2026-12-04T00:00:00Z",
        "cwd": str(root / "repos" / "alpha"),
        "prompt": "continúa",
    })
    try:
        out = _orch(url, "inbox", "--hook=copilot", stdin=event, agent="GitHub Copilot")
        assert out.returncode == 0, out.stderr
        data = json.loads(out.stdout)
        assert "MENSAJE WEB PARA COPILOT" in data["additionalContext"]
        assert read_events == [{"reader": "GitHub Copilot", "ids": [821]}]

        again = _orch(url, "inbox", "--hook=copilot", stdin=event, agent="GitHub Copilot")
        assert again.returncode == 0
        assert json.loads(again.stdout) == {}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_hook_from_parent_folder_of_projects(client, live_server, root, tmp_path):
    """Sesión abierta en la carpeta que contiene el repo (no dentro de él): recibe los mensajes de esos proyectos."""
    m_in = client.post("/api/messages", json={"body": "PRUEBA carpeta padre", "recipient": "OpenCode", "project_id": "alpha"}).json()
    parent = json.dumps({"cwd": str(root / "repos")})
    out = _orch(live_server, "inbox", "--hook=plain", stdin=parent, agent="OpenCode")
    assert out.returncode == 0 and "PRUEBA carpeta padre" in out.stdout and "alpha" in out.stdout
    m_out = client.post("/api/messages", json={"body": "PRUEBA ajena", "recipient": "OpenCode", "project_id": "alpha"}).json()
    elsewhere = _orch(live_server, "inbox", "--hook=plain", stdin=json.dumps({"cwd": str(tmp_path)}), agent="OpenCode")
    assert elsewhere.returncode == 0 and elsewhere.stdout.strip() == ""  # una carpeta sin proyectos no recibe nada
    unread = client.get("/api/inbox", params={"agent": "OpenCode"}).json()
    assert any(x["id"] == m_out["id"] for x in unread) and not any(x["id"] == m_in["id"] for x in unread)
    client.post("/api/inbox/read", json={"reader": "OpenCode", "ids": [m_out["id"]]})


def test_agent_chat_includes_task_messages_with_their_code(client):
    """El chat del agente en el panel muestra toda la conversación: la general y la de sus tareas."""
    t = client.post("/api/tasks", json={"project_id": "alpha", "title": "Tarea con chat", "code": "CHAT-1"}).json()
    q = client.post("/api/messages", json={"body": "¿Listo?", "recipient": "OpenCode", "task_id": t["id"]}).json()
    a = client.post("/api/messages", json={"body": "Listo", "sender": "OpenCode", "recipient": "Usuario",
                                           "task_id": t["id"], "reply_to": q["id"], "kind": "answer"}).json()
    g = client.post("/api/messages", json={"body": "General", "recipient": "OpenCode"}).json()
    conv = {m["id"]: m for m in client.get("/api/messages", params={"agent": "OpenCode"}).json()}
    assert {q["id"], a["id"], g["id"]} <= set(conv)
    assert conv[a["id"]]["task_code"] == "CHAT-1" and conv[g["id"]]["task_code"] is None
    only_general = {m["id"] for m in client.get("/api/messages", params={"agent": "OpenCode", "include_tasks": "false"}).json()}
    assert g["id"] in only_general and q["id"] not in only_general
    client.post("/api/inbox/read", json={"reader": "OpenCode", "ids": [q["id"], g["id"]]})
