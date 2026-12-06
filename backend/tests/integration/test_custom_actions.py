"""Pruebas del motor generalizado de acciones: parámetros, subcarpetas, env/secretos,
acciones versionadas en repositorio (.spec2ship/actions.json), presets, import/export y CLI."""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path




def test_params_types_and_validation(client):
    body = {
        "name": "Echo params",
        "command": sys.executable,
        "args": ["-c", "import sys; print('|'.join(sys.argv[1:]))", "{param:env}", "{param:tag}", "{param:dry}"],
        "params": [
            {"name": "env", "label": "Entorno", "type": "select", "required": True, "default": "dev", "options": ["dev", "staging", "prod"]},
            {"name": "tag", "label": "Etiqueta", "type": "text", "required": False, "default": ""},
            {"name": "dry", "label": "Simulación", "type": "bool", "default": False, "flag": "--dry-run"},
        ],
    }
    created = client.post("/api/custom-actions", json=body)
    assert created.status_code == 201, created.text
    aid = created.json()["id"]
    try:
        # Valor por defecto de select; opcionales vacíos se omiten de argv
        r1 = client.post(f"/api/custom-actions/{aid}/run", json={}).json()
        assert r1["ok"] and r1["stdout"].strip() == "dev"

        # Con todos los parámetros
        r2 = client.post(f"/api/custom-actions/{aid}/run", json={"params": {"env": "prod", "tag": "v1.2", "dry": True}}).json()
        assert r2["ok"] and r2["stdout"].strip() == "prod|v1.2|--dry-run"

        # Opción no permitida en select → 400
        assert client.post(f"/api/custom-actions/{aid}/run", json={"params": {"env": "invalid"}}).status_code == 400

        # Parámetro obligatorio vacío → 400
        assert client.post(f"/api/custom-actions/{aid}/run", json={"params": {"env": ""}}).status_code == 400
    finally:
        client.delete(f"/api/custom-actions/{aid}")

    # Select sin opciones al crear → 400
    assert client.post("/api/custom-actions", json={
        "name": "Bad select", "command": sys.executable, "args": [],
        "params": [{"name": "x", "type": "select", "options": []}],
    }).status_code == 400


def test_subdir_and_path_traversal(client, root):
    sub = root / "repos" / "alpha" / "packages" / "web"
    sub.mkdir(parents=True, exist_ok=True)

    # Path traversal rechazado al crear
    assert client.post("/api/custom-actions", json={
        "name": "Evil subdir", "command": sys.executable, "subdir": "../beta", "project_id": "alpha",
    }).status_code == 400
    assert client.post("/api/custom-actions", json={
        "name": "Abs subdir", "command": sys.executable, "subdir": "/tmp", "project_id": "alpha",
    }).status_code == 400

    a = client.post("/api/custom-actions", json={
        "name": "Check cwd", "command": sys.executable,
        "args": ["-c", "import os; print(os.path.basename(os.getcwd()))"],
        "project_id": "alpha", "cwd": "project", "subdir": "packages/web",
    }).json()
    try:
        r = client.post(f"/api/custom-actions/{a['id']}/run", json={}).json()
        assert r["ok"] and r["stdout"].strip() == "web"
    finally:
        client.delete(f"/api/custom-actions/{a['id']}")


def test_env_and_keychain_secret(client):
    from app.core import secrets

    secrets.put("test_action_secret", "super-secret-value")
    a = client.post("/api/custom-actions", json={
        "name": "Env check",
        "command": sys.executable,
        "args": ["-c", "import os; print(os.environ['APP_MODE'], os.environ['MY_TOKEN'])"],
        "env": {"APP_MODE": "ci-{PROJECT_ID}", "MY_TOKEN": "secret:test_action_secret"},
        "project_id": "alpha",
    }).json()
    try:
        # GET nunca expone el valor del secreto
        listed = next(x for x in client.get("/api/custom-actions").json()["actions"] if x["id"] == a["id"])
        assert listed["env"]["MY_TOKEN"] == "secret:test_action_secret"
        assert "super-secret-value" not in json.dumps(listed)

        r = client.post(f"/api/custom-actions/{a['id']}/run", json={}).json()
        assert r["ok"] and r["stdout"].strip() == "ci-alpha super-secret-value"

        # Secreto inexistente → 400
        client.put(f"/api/custom-actions/{a['id']}", json={"env": {"MY_TOKEN": "secret:no_such_secret_xyz"}})
        assert client.post(f"/api/custom-actions/{a['id']}/run", json={}).status_code == 400
    finally:
        client.delete(f"/api/custom-actions/{a['id']}")
        secrets.put("test_action_secret", "")


def test_repo_actions_discovery_security_and_export(client, root, panel):
    # 1. Crear acción local y exportarla a .spec2ship/actions.json de alpha
    local = client.post("/api/custom-actions", json={
        "name": "Repo hello",
        "description": "Saludo versionado",
        "command": sys.executable,
        "args": ["-c", "import sys; print('hola', sys.argv[1])", "{param:who}"],
        "params": [{"name": "who", "label": "Quién", "type": "text", "default": "equipo"}],
    }).json()
    try:
        # Sin confirm → 409
        assert client.post(f"/api/custom-actions/{local['id']}/export-to-repo", json={"project_id": "alpha"}).status_code == 409

        # Con confirm → 200
        exp = client.post(f"/api/custom-actions/{local['id']}/export-to-repo",
                          json={"project_id": "alpha", "confirm": True}).json()
        assert exp["action_id"] == "repo:alpha:repo-hello"
        assert (root / "repos" / "alpha" / ".spec2ship" / "actions.json").is_file()

        # Duplicado sin overwrite → 409; con overwrite → 200
        assert client.post(f"/api/custom-actions/{local['id']}/export-to-repo",
                           json={"project_id": "alpha", "confirm": True}).status_code == 409
        assert client.post(f"/api/custom-actions/{local['id']}/export-to-repo",
                           json={"project_id": "alpha", "confirm": True, "overwrite": True}).status_code == 200

        # Descubrimiento en GET /api/custom-actions?source=repo
        repo_list = client.get("/api/custom-actions?source=repo&project_id=alpha").json()
        ids = {x["id"]: x for x in repo_list["actions"]}
        assert "repo:alpha:repo-hello" in ids
        assert ids["repo:alpha:repo-hello"]["source"] == "repo"
        assert ids["repo:alpha:repo-hello"]["requires_confirm"] is True

        # No se puede editar ni borrar por API
        assert client.put("/api/custom-actions/repo:alpha:repo-hello", json={"name": "x"}).status_code == 400
        assert client.delete("/api/custom-actions/repo:alpha:repo-hello").status_code == 400

        # Solo el panel confirma (un agente u orch-cli → 403); con otro proyecto → 400; sin la huella revisada → 409
        fp = ids["repo:alpha:repo-hello"]["fingerprint"]
        assert client.post("/api/custom-actions/repo:alpha:repo-hello/run", json={"confirm": True, "fingerprint": fp}).status_code == 403
        assert client.post("/api/custom-actions/repo:alpha:repo-hello/run", json={"confirm": True, "fingerprint": fp},
                           headers={"X-Orchestrator-Client": "orch-cli"}).status_code == 403
        assert client.post("/api/custom-actions/repo:alpha:repo-hello/run", json={"confirm": True, "fingerprint": fp},
                           headers={"X-Orchestrator-Client": "mission-control"}).status_code == 403  # la cabecera no basta
        assert client.post("/api/custom-actions/repo:alpha:repo-hello/run", json={}, headers=panel).status_code == 409
        assert client.post("/api/custom-actions/repo:alpha:repo-hello/run",
                           json={"project_id": "beta", "confirm": True}, headers=panel).status_code == 400
        assert client.post("/api/custom-actions/repo:alpha:repo-hello/run",
                           json={"confirm": True, "fingerprint": "otra"}, headers=panel).status_code == 409
        r = client.post("/api/custom-actions/repo:alpha:repo-hello/run",
                        json={"confirm": True, "params": {"who": "Spec2Ship"}, "fingerprint": fp}, headers=panel).json()
        assert r["ok"] and r["stdout"].strip() == "hola Spec2Ship" and r["source"] == "repo"

        # JSON corrupto en beta produce warning sin romper el listado
        bad_file = root / "repos" / "beta" / ".spec2ship" / "actions.json"
        bad_file.parent.mkdir(parents=True, exist_ok=True)
        bad_file.write_text("{json roto", encoding="utf-8")
        res = client.get("/api/custom-actions?source=repo").json()
        assert any(w["project_id"] == "beta" for w in res["warnings"])
        bad_file.unlink()
    finally:
        client.delete(f"/api/custom-actions/{local['id']}")
        f = root / "repos" / "alpha" / ".spec2ship" / "actions.json"
        if f.exists():
            f.unlink()


def test_presets_suggestions_and_import(client, root):
    repo = root / "repos" / "alpha"
    pkg = repo / "package.json"
    mk = repo / "Makefile"
    pkg.write_text(json.dumps({"name": "alpha", "scripts": {"build": "vite build", "lint": "eslint ."}}), encoding="utf-8")
    mk.write_text("check:\n\techo ok\n", encoding="utf-8")
    try:
        res = client.get("/api/custom-actions/presets?project_id=alpha").json()
        assert res["presets"]
        sugg_names = {s["name"] for s in res["suggestions"]}
        assert "npm-build" in sugg_names and "npm-lint" in sugg_names and "make-check" in sugg_names

        imp = client.post("/api/custom-actions/import", json={
            "actions": [
                {"name": "Importada", "command": sys.executable, "args": ["-c", "print(42)"]},
            ],
            "overwrite": False,
        })
        assert imp.status_code == 201 and len(imp.json()["imported"]) == 1
        # Segunda vez sin overwrite la omite
        imp2 = client.post("/api/custom-actions/import", json={
            "actions": [
                {"name": "Importada", "command": sys.executable, "args": ["-c", "print(99)"]},
            ],
            "overwrite": False,
        }).json()
        assert imp2["skipped"] == ["importada"]
        client.delete("/api/custom-actions/importada")
    finally:
        pkg.unlink(missing_ok=True)
        mk.unlink(missing_ok=True)


def test_orch_cli_action_list_and_run():
    """Comprueba que `bin/orch action list` y `bin/orch action run` llaman a los endpoints correctos."""
    orch_bin = Path(__file__).resolve().parents[3] / "bin" / "orch"
    seen: list[tuple[str, str, dict | None]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            pass

        def do_GET(self):
            seen.append(("GET", self.path, None))
            if self.path.startswith("/api/custom-actions"):
                payload = {"actions": [{"id": "demo", "source": "local", "available": True, "command": "echo", "args": ["ok"], "params": []}], "warnings": []}
            else:
                payload = []
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode() if length else ""
            data = json.loads(raw) if raw else None
            seen.append(("POST", self.path, data))
            body = json.dumps({"ok": True, "exit_code": 0, "stdout": "done\n", "stderr": ""}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        env = {**os.environ, "ORCH_API": f"http://127.0.0.1:{port}", "ORCH_TOKEN": "tok"}
        p1 = subprocess.run([sys.executable, str(orch_bin), "action", "list"], capture_output=True, text=True, env=env, check=True)
        assert "demo" in p1.stdout and "[local]" in p1.stdout

        p2 = subprocess.run([sys.executable, str(orch_bin), "-p", "alpha", "action", "run", "demo", "--param", "env=prod", "--confirm"],
                            capture_output=True, text=True, env=env, check=True)
        assert p2.stdout.strip() == "done"
        post_calls = [c for c in seen if c[0] == "POST"]
        assert post_calls and post_calls[0][1] == "/api/custom-actions/demo/run"
        assert post_calls[0][2] == {"project_id": "alpha", "confirm": True, "params": {"env": "prod"}}
    finally:
        srv.shutdown()
        srv.server_close()
