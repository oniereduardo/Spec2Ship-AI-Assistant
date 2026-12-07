"""El backend solo acepta peticiones locales y las escrituras exigen cabecera de cliente y token."""


def test_health_is_open(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_write_without_client_header_is_rejected(client):
    r = client.post("/api/tasks", json={}, headers={"X-Orchestrator-Client": ""})
    assert r.status_code == 403


def test_write_without_token_is_rejected(client):
    r = client.post("/api/tasks", json={}, headers={"Authorization": "Bearer malo"})
    assert r.status_code == 401


def test_foreign_origin_and_host_are_rejected(client):
    assert client.get("/api/projects", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/projects", headers={"Host": "evil.example"}).status_code == 403


def test_gitlab_token_never_leaves_the_api(client):
    r = client.patch("/api/settings", json={"gitlab_token": "glpat-SECRETO"})
    assert r.status_code == 200
    assert "glpat-SECRETO" not in r.text and r.json()["gitlab_configured"] is True
    assert "glpat-SECRETO" not in client.get("/api/settings").text
    client.patch("/api/settings", json={"gitlab_token": ""})
    assert client.get("/api/settings").json()["gitlab_configured"] is False


def test_gitlab_url_must_be_https(client):
    assert client.patch("/api/settings", json={"gitlab_url": "http://inseguro"}).status_code == 422
