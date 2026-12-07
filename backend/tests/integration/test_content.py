"""Artefactos, búsqueda en el contenido, grafo y registro MCP."""
import json


def test_artifact_crud_and_export(client, root, tmp_path, monkeypatch):
    r = client.post("/api/artifacts", json={"project_id": "alpha", "title": "Nota de prueba", "content": "# Nota\n\nCanción con tilde.\n", "type": "documento"})
    assert r.status_code == 201, r.text
    a = r.json()
    r = client.put(f"/api/artifacts/alpha/{a['name']}", json={"title": "Nota editada", "content": "# Nota\n\nEditada.\n"})
    assert r.json()["title"] == "Nota editada"
    assert "Editada." in client.get(f"/api/artifacts/alpha/{a['name']}").json()["content"]
    monkeypatch.setenv("HOME", str(tmp_path))  # las descargas van a $HOME/Downloads
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    d = client.delete(f"/api/artifacts/alpha/{a['name']}").json()
    assert ".trash" in d["trash"]
    assert client.get(f"/api/artifacts/alpha/{a['name']}").status_code == 404


def test_search_ignores_case_and_accents(client):
    client.post("/api/tasks", json={"project_id": "alpha", "title": "Desbloqueo con Biometría", "description": "PIN y huella"})
    client.post("/api/artifacts", json={"project_id": "beta", "title": "Informe QR", "content": "# Informe\n\nPago con código QR offline.\n", "type": "qa"})
    r = client.get("/api/search", params={"q": "biometria"}).json()
    kinds = {x["kind"] for x in r["results"]}
    assert "task" in kinds and "skill" in kinds
    r = client.get("/api/search", params={"q": "codigo qr"}).json()
    assert any(x["kind"] == "artifact" and x["view"] == "artifacts" for x in r["results"])
    only_alpha = client.get("/api/search", params={"q": "codigo qr", "project_id": "alpha"}).json()
    assert not any(x["kind"] == "artifact" for x in only_alpha["results"])


def test_graph_nodes_and_edges(client):
    a = client.post("/api/graph/nodes", json={"type": "use_case", "project_id": "alpha", "label": "Pagar", "status": "planned"}).json()
    b = client.post("/api/graph/nodes", json={"type": "use_case", "project_id": "beta", "label": "Cobrar", "status": "planned"}).json()
    c = client.post("/api/graph/nodes", json={"type": "use_case", "project_id": "alpha", "label": "Validar", "status": "planned"}).json()
    assert client.post("/api/graph/edges", json={"source": a["id"], "target": b["id"], "type": "depends_on"}).status_code == 400
    e = client.post("/api/graph/edges", json={"source": a["id"], "target": b["id"], "type": "cross_project_link", "relation_label": "REST"})
    assert e.status_code == 201
    assert client.post("/api/graph/edges", json={"source": a["id"], "target": c["id"], "type": "depends_on"}).status_code == 201
    assert client.patch(f"/api/graph/nodes/{a['id']}", json={"status": "tested"}).json()["status"] == "tested"
    assert client.delete(f"/api/graph/edges/{e.json()['id']}").status_code == 200
    assert client.delete(f"/api/graph/nodes/{c['id']}").status_code == 200


def test_mcp_registry_guards(client, root):
    before = json.loads((root / "mcps" / "mcps.json").read_text())
    r = client.post("/api/mcps", json={"name": "Fetch", "type": "stdio", "command": "npx", "args": ["-y", "fetch"]})
    assert r.status_code == 201 and r.json()["id"] == "fetch"
    assert client.post("/api/mcps", json={"name": "Malo", "type": "stdio", "command": "rm -rf"}).status_code == 400
    assert client.put("/api/mcps/script-demo", json={"command": "bash"}).status_code == 403
    assert client.put("/api/mcps/script-demo", json={"description": "nueva"}).json()["description"] == "nueva"
    assert client.put("/api/mcps/http-secret", json={"url": "https://otra"}).status_code == 403
    assert client.delete("/api/mcps/fetch").status_code == 200
    assert (root / "mcps" / "mcps.json.bak").exists()
    after = json.loads((root / "mcps" / "mcps.json").read_text())
    assert [s["id"] for s in after["servers"]] == [s["id"] for s in before["servers"]]
