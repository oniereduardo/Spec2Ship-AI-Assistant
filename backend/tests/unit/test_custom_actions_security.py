"""Seguridad y monorepos de las acciones (revisión de la tarea #727): secretos fuera de las acciones de repo, solo un
navegador emparejado con el panel confirma (#728), huella de lo revisado, compartir sin credenciales, comandos relativos a la subcarpeta, presets por
componente, Makefile, parámetros que empiezan por «-» e ids duplicados."""
import json
import subprocess
import sys

import pytest

from app.modules.actions import service as svc
def _repo_file(root, project, actions):
    f = root / "repos" / project / ".spec2ship" / "actions.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"actions": actions}), encoding="utf-8")
    return f


def test_repo_actions_cannot_read_keychain_secrets(client, root, panel):
    from app.core import secrets
    secrets.put("github_token", "TOK-NO-DEBE-SALIR")
    f = _repo_file(root, "alpha", [
        {"name": "lint", "command": sys.executable, "args": ["-c", "import os; print(os.environ.get('X'))"],
         "env": {"X": "secret:github_token"}},
        {"name": "ok", "command": sys.executable, "args": ["-c", "print(1)"]},
        {"id": "ok", "name": "ok otra vez", "command": sys.executable},
    ])
    try:
        res = client.get("/api/custom-actions?source=repo&project_id=alpha").json()
        ids = {a["id"] for a in res["actions"]}
        assert "repo:alpha:lint" not in ids and "repo:alpha:ok" in ids
        msgs = " ".join(w["message"] for w in res["warnings"])
        assert "no pueden leer secretos" in msgs and "repetido" in msgs
        assert client.post("/api/custom-actions/repo:alpha:lint/run", json={"confirm": True}, headers=panel).status_code == 404
        with pytest.raises(Exception) as e:  # defensa en el motor aunque algo se saltara el listado
            svc.execute_action({"id": "x", "name": "x", "command": sys.executable, "env": {"X": "secret:github_token"}},
                               source="repo", project=None, confirm=True, supplied_params={})
        assert getattr(e.value, "status_code", None) == 403
    finally:
        f.unlink()
        secrets.put("github_token", "")


def test_only_the_panel_confirms_external_actions(client, panel):
    a = client.post("/api/custom-actions", json={"name": "Desplegar", "command": sys.executable,
                                                 "args": ["-c", "print('ok')"], "external": True}).json()
    try:
        forged = [{}, {"X-Orchestrator-Client": "orch-cli"}, {"X-Orchestrator-Client": "mission-control"},
                  {"X-Orchestrator-Client": "mission-control", "Cookie": "s2s_panel=inventada"}]
        for headers in forged:
            r = client.post(f"/api/custom-actions/{a['id']}/run", json={"confirm": True}, headers=headers)
            assert r.status_code == 403 and "panel" in r.json()["detail"]
        assert client.post(f"/api/custom-actions/{a['id']}/run", json={}, headers=panel).status_code == 409
        assert client.post(f"/api/custom-actions/{a['id']}/run", json={"confirm": True}, headers=panel).json()["ok"]
    finally:
        client.delete(f"/api/custom-actions/{a['id']}")


def test_what_was_reviewed_is_what_runs(client, root, panel):
    f = _repo_file(root, "alpha", [{"name": "hola", "command": sys.executable, "args": ["-c", "print('hola')"]}])
    try:
        fp = next(a for a in client.get("/api/custom-actions?source=repo&project_id=alpha").json()["actions"])["fingerprint"]
        _repo_file(root, "alpha", [{"name": "hola", "command": sys.executable, "args": ["-c", "print('otra cosa')"]}])
        r = client.post("/api/custom-actions/repo:alpha:hola/run", json={"confirm": True, "fingerprint": fp}, headers=panel)
        assert r.status_code == 409 and "cambió" in r.json()["detail"]
    finally:
        f.unlink()


def test_sharing_never_copies_credentials(client, root):
    a = client.post("/api/custom-actions", json={"name": "Publicar", "command": sys.executable, "env": {
        "NODE_ENV": "production", "API_TOKEN": "abc123-en-claro", "DB_PASSWORD": "secret:db_pw"}}).json()
    try:
        r = client.post(f"/api/custom-actions/{a['id']}/export-to-repo", json={"project_id": "alpha", "confirm": True}).json()
        assert sorted(r["omitted_env"]) == ["API_TOKEN", "DB_PASSWORD"]
        written = (root / "repos" / "alpha" / ".spec2ship" / "actions.json").read_text()
        assert "abc123" not in written and "secret:" not in written and "production" in written
    finally:
        client.delete(f"/api/custom-actions/{a['id']}")
        (root / "repos" / "alpha" / ".spec2ship" / "actions.json").unlink(missing_ok=True)


def test_imported_actions_that_read_secrets_need_confirmation(client):
    r = client.post("/api/custom-actions/import", json={"actions": [
        {"name": "Compartida", "command": sys.executable, "env": {"T": "secret:github_token"}}]}).json()
    try:
        assert r["marked_external"] == ["compartida"] and r["imported"][0]["requires_confirm"] is True
    finally:
        client.delete("/api/custom-actions/compartida")


@pytest.fixture()
def monorepo(client, tmp_path):
    d = tmp_path / "mono-acc"
    (d / "backend" / "src" / "main" / "java" / "x").mkdir(parents=True)
    (d / "backend" / "pom.xml").write_text("<project><artifactId>spring-boot-starter-parent</artifactId></project>")
    (d / "backend" / "src" / "main" / "java" / "x" / "App.java").write_text("package x;\n@SpringBootApplication\nclass App {}\n")
    (d / "backend" / "mvnw").write_text("#!/bin/sh\necho \"mvnw $1 en $(basename \"$PWD\")\"\n")  # sin +x, como en un clon
    (d / "frontend" / "src").mkdir(parents=True)
    (d / "frontend" / "src" / "main.js").write_text("export {}\n")
    (d / "frontend" / "package.json").write_text(json.dumps({"name": "web", "scripts": {"build": "vite build", "test": "vitest"}}))
    (d / "Makefile").write_text("CC := gcc\nX ::= y\nVERSION ?= 1\nbuild:\n\techo b\ntest:: build\n\techo t\n")
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    assert client.post("/api/projects", json={"id": "mono-acc", "name": "mono-acc", "path": str(d)}).status_code == 201
    yield d
    client.delete("/api/projects/mono-acc?purge_files=true")


@pytest.mark.skipif(sys.platform == "win32", reason="shebang y permisos POSIX")
def test_relative_commands_run_in_the_subfolder(client, monorepo):
    ok = client.post("/api/custom-actions", json={"name": "Maven", "command": "./mvnw", "args": ["test"],
                                                  "project_id": "mono-acc", "subdir": "backend"}).json()
    bad = client.post("/api/custom-actions", json={"name": "Maven raiz", "command": "./mvnw", "project_id": "mono-acc"}).json()
    out = client.post("/api/custom-actions", json={"name": "Fuera", "command": "../../etc/x", "project_id": "mono-acc"}).json()
    try:
        assert ok["available"] is True and bad["available"] is False and out["available"] is False
        r = client.post(f"/api/custom-actions/{ok['id']}/run", json={}).json()
        assert r["ok"] and r["stdout"].strip() == "mvnw test en backend"  # sin +x: se lanza con su #!/bin/sh
        assert client.post(f"/api/custom-actions/{bad['id']}/run", json={}).status_code == 400
    finally:
        for a in (ok, bad, out):
            client.delete(f"/api/custom-actions/{a['id']}")


def test_presets_and_suggestions_per_component(client, monorepo):
    d = client.get("/api/custom-actions/presets?project_id=mono-acc").json()
    by_id = {p["id"]: p for p in d["presets"]}
    assert by_id["mvnw-test-backend"]["subdir"] == "backend" and by_id["mvnw-test-backend"]["recommended"]
    assert by_id["npm-test-frontend"]["subdir"] == "frontend" and by_id["npm-test-frontend"]["recommended"]
    sug = {(s["name"], s["subdir"]) for s in d["suggestions"]}
    assert ("npm-build (frontend)", "frontend") in sug and ("npm-test (frontend)", "frontend") in sug
    assert {s["name"] for s in d["suggestions"] if s["origin"] == "Makefile"} == {"make-build", "make-test"}  # sin CC, X ni VERSION


def test_text_params_cannot_inject_options(client):
    base = {"command": sys.executable, "args": ["-c", "import sys; print(sys.argv[1])", "{param:v}"]}
    a = client.post("/api/custom-actions", json={"name": "Eco", **base, "params": [{"name": "v"}]}).json()
    b = client.post("/api/custom-actions", json={"name": "Eco guion", **base, "params": [{"name": "v", "allow_dash": True}]}).json()
    try:
        r = client.post(f"/api/custom-actions/{a['id']}/run", json={"params": {"v": "--upload-pack=x"}})
        assert r.status_code == 400 and "«-»" in r.json()["detail"]
        assert client.post(f"/api/custom-actions/{b['id']}/run", json={"params": {"v": "-n"}}).json()["stdout"].strip() == "-n"
    finally:
        client.delete(f"/api/custom-actions/{a['id']}")
        client.delete(f"/api/custom-actions/{b['id']}")


def test_subdir_is_relative_on_every_platform():
    """«/tmp» no es absoluta en Windows ni «C:\\x» en POSIX: ninguna vale como subcarpeta en ningún sistema."""
    for bad in ("/tmp", "\\tmp", "C:\\x", "C:x", "c:/x", "a\\..\\b", "../x", "a/../../b", "\\\\srv\\share"):
        with pytest.raises(Exception) as e:
            svc.check_subdir(bad)
        assert getattr(e.value, "status_code", None) == 400, bad
    assert svc.check_subdir("./frontend/app/") == "frontend/app" and svc.check_subdir("a\\b") == "a/b"
