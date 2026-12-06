"""Tests para proveedores plug-and-play (Jira, Linear, Bitbucket, Slack) e import/publish (S2S-025.9, .10)."""
from app.modules.integrations import providers as pv
def test_catalog_includes_plug_and_play_providers(client):
    ints = {i["id"]: i for i in client.get("/api/integrations").json()["integrations"]}
    for pid in ("gitlab", "github", "basecamp", "jira", "linear", "bitbucket", "slack"):
        assert pid in ints
    assert ints["jira"]["status"] == "off"  # ya no es "soon"
    assert "issues" in ints["jira"]["capabilities"]
    assert "publish" in ints["jira"]["capabilities"]
    assert "publish" in ints["slack"]["capabilities"]
    assert "git" in ints["bitbucket"]["capabilities"]


def test_jira_configure_test_fetch_import_and_publish(client, monkeypatch):
    # 1. Configure Jira
    r = client.put("/api/integrations/jira", json={
        "url": "https://acme.atlassian.net",
        "email": "dev@acme.com",
        "token": "jira-secret-token",
        "project_key": "APP",
    })
    assert r.status_code == 200
    assert r.json()["configured"] is True

    # Mock HTTP calls to Jira
    def fake_http(url, headers, payload=None, method=None):
        if url.endswith("/rest/api/3/myself"):
            return {"displayName": "Ada Lovelace"}
        if "/rest/api/3/search/jql" in url:
            return {
                "issues": [
                    {
                        "key": "APP-42",
                        "fields": {
                            "summary": "Implementar login OAuth",
                            "description": {"content": [{"content": [{"text": "Soporte PKCE"}]}]},
                            "status": {"name": "To Do"},
                            "priority": {"name": "High"},
                            "labels": ["auth"],
                        },
                    }
                ]
            }
        if url.endswith("/rest/api/3/issue"):
            return {"key": "APP-99"}
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(pv, "_http_json", fake_http)

    # 2. Test connection
    t = client.post("/api/integrations/jira/test")
    assert t.status_code == 200
    assert t.json()["last_test"]["ok"] is True
    assert "Ada Lovelace" in t.json()["last_test"]["detail"]

    # 3. Fetch Jira issues
    items_res = client.get("/api/integrations/jira/items")
    assert items_res.status_code == 200
    items = items_res.json()["items"]
    assert len(items) == 1
    assert items[0]["external_id"] == "APP-42"
    assert items[0]["priority"] == "high"
    assert "PKCE" in items[0]["description"]

    # 4. Import into Spec2Ship tasks
    imp = client.post("/api/integrations/jira/import", json={
        "project_id": "alpha",
        "items": [{**items[0], "estimated_hours": 6.0}],
    })
    assert imp.status_code == 201
    created = imp.json()["created"]
    assert len(created) == 1
    assert created[0]["title"] == "Implementar login OAuth"
    assert created[0]["estimated_hours"] == 6.0
    assert "APP-42" in created[0]["tags"]

    # 5. Publish to Jira
    pub = client.post("/api/integrations/jira/publish", json={
        "title": "Reporte mensual",
        "body": "Resumen de entregas del mes",
    })
    assert pub.status_code == 200
    assert pub.json()["id"] == "APP-99"

    # Cleanup
    assert client.delete("/api/integrations/jira").status_code == 200


def test_linear_and_slack_publish(client, monkeypatch):
    client.put("/api/integrations/linear", json={"token": "lin_api_123", "team_id": "team_1"})
    client.put("/api/integrations/slack", json={"token": "https://hooks.slack.com/services/T00/B00/XXX"})

    def fake_http(url, headers, payload=None, method=None):
        if "linear.app" in url:
            if "issueCreate" in (payload or {}).get("query", ""):
                return {"data": {"issueCreate": {"success": True, "issue": {"id": "1", "identifier": "ENG-7", "url": "https://linear.app/eng/ENG-7"}}}}
            return {"data": {"viewer": {"id": "u1", "name": "Grace Hopper"}}}
        if "hooks.slack.com" in url:
            return {"raw": "ok"}
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(pv, "_http_json", fake_http)

    assert client.post("/api/integrations/linear/test").json()["last_test"]["ok"] is True
    assert client.post("/api/integrations/linear/publish", json={"title": "Sync", "body": "Done"}).json()["id"] == "ENG-7"
    assert client.post("/api/integrations/slack/test").json()["last_test"]["ok"] is True
    assert client.post("/api/integrations/slack/publish", json={"title": "Release", "body": "v1.0"}).json()["ok"] is True

    client.delete("/api/integrations/linear")
    client.delete("/api/integrations/slack")
