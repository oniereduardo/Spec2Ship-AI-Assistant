"""S2S-110: el escaneo no propone como proyectos independientes las partes de un proyecto ya registrado."""
import subprocess


def _mono(root):
    mono = root / "scan-110" / "mono"
    for sub, manifest in (("backend", "pom.xml"), ("frontend", "package.json"), ("docs", None)):
        (mono / sub).mkdir(parents=True, exist_ok=True)
        if manifest:
            (mono / sub / manifest).write_text("{}")
    subprocess.run(["git", "init", "-q", str(mono)], check=True)
    for name in ("repo-a", "repo-b"):
        (root / "scan-110" / name).mkdir(parents=True, exist_ok=True)
        (root / "scan-110" / name / "package.json").write_text("{}")
    return mono


def test_ca01_parts_of_a_registered_project_are_marked_inside(client, root):
    mono = _mono(root)
    assert client.post("/api/projects", json={"id": "mono-110", "name": "Mono", "path": str(mono)}).status_code == 201
    r = client.post("/api/onboarding/scan", json={"path": str(mono)}).json()
    by = {f["name"]: f for f in r["found"]}
    assert by["backend"]["inside"] == {"id": "mono-110", "name": "Mono"} and not by["backend"]["registered"]
    assert by["frontend"]["inside"]["id"] == "mono-110"
    assert r["root_project"] == {"id": "mono-110", "name": "Mono"} and ".git" in r["root_markers"]
    assert r["parent"] == str(mono.parent.resolve())
    # Escaneando la carpeta superior, el propio monorepo sale como ya registrado y no como «parte de»
    up = {f["name"]: f for f in client.post("/api/onboarding/scan", json={"path": str(mono.parent)}).json()["found"]}
    assert up["mono"]["registered"] and up["mono"]["inside"] is None


def test_ca02_independent_repos_are_not_inside(client, root):
    _mono(root)
    r = client.post("/api/onboarding/scan", json={"path": str(root / "scan-110")}).json()
    by = {f["name"]: f for f in r["found"]}
    assert by["repo-a"]["inside"] is None and by["repo-b"]["inside"] is None
    assert r["root_project"] is None and r["root_markers"] == []


def test_ca03_unregistered_folder_that_looks_like_a_project_is_reported(client, root):
    lone = root / "scan-110" / "suelto"
    (lone / "api").mkdir(parents=True, exist_ok=True)
    (lone / "api" / "go.mod").write_text("module x\n")
    subprocess.run(["git", "init", "-q", str(lone)], check=True)
    r = client.post("/api/onboarding/scan", json={"path": str(lone)}).json()
    assert r["root_project"] is None and ".git" in r["root_markers"]
    assert r["found"][0]["inside"] is None
