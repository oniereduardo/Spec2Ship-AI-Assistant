"""Conector «Contrato OpenAPI → tareas»: contrato desde archivo, URL (bearer) y WSO2 simulado; detección de endpoints
implementados; tareas con subtareas; sin duplicados en la segunda ejecución; los secretos nunca salen por la API."""
import io
import json
import subprocess
import urllib.error
import urllib.parse

import pytest

from app.modules.integrations import openapi_sync as oas
SPEC = {
    "openapi": "3.0.1", "info": {"title": "Pagos", "version": "1.2"},
    "servers": [{"url": "https://gw.test/pagos/1.2"}],
    "paths": {
        "/api/v1/payments": {
            "post": {"tags": ["Payments"], "summary": "Crear pago",
                     "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/PaymentRequest"}}}},
                     "responses": {"201": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Tx"}}}}}},
            "get": {"tags": ["Payments"], "summary": "Listar pagos",
                    "responses": {"200": {"content": {"application/json": {"schema": {"type": "array", "items": {"$ref": "#/x/Tx"}}}}}}}},
        "/api/v1/payments/{ref}/status": {"get": {"tags": ["Payments"], "summary": "Estado"}},
        "/api/v1/qr/{ref}/image": {"get": {"tags": ["QR"], "summary": "Imagen QR"}},
        "/health": {"get": {"tags": ["Infra"], "summary": "Salud"}},
    },
}


def test_normalize_and_match():
    strip = ["/pagos/1.2"]
    assert oas.normalize("https://gw.test/pagos/1.2/api/v1/payments/${id}/status", strip) == "/api/v1/payments/{param}/status"
    assert oas.matches("/api/v1/payments/{param}/status", "/payments/{param}/status")  # api y versión no cuentan
    assert oas.matches("/api/v1/users/{param}", oas.normalize("/users/:id"))
    assert not oas.matches("/budgets", "/{param}")          # un parámetro suelto no implementa nada
    assert not oas.matches("/payments/qr", "/payments/{param}")  # las partes fijas del contrato deben estar en el código


def test_literals_from_typescript_dart_and_spring():
    ts = "api.get(`${BASE}/perfil/identificadores/${encodeURIComponent(v)}`); api.post('/auth/login'); x = '/users/' + id"
    found = {(m, oas.normalize(x)) for m, x in oas._literals(ts, False)}
    assert {("GET", "/perfil/identificadores/{param}"), ("POST", "/auth/login"), (None, "/users/{param}")} <= found
    java = ('@RestController\n@RequestMapping("/api/v1/deudas")\npublic class DeudaController {\n'
            '  @GetMapping\n  List<D> all() {}\n  @PostMapping("/{id}/pagar")\n  D pay() {}\n'
            '  @DeleteMapping(value = "/{id}")\n  void rm() {}\n}\n')
    found = {(m, oas.normalize(x)) for m, x in oas._literals(java, True)}
    assert {("GET", "/api/v1/deudas"), ("POST", "/api/v1/deudas/{param}/pagar"), ("DELETE", "/api/v1/deudas/{param}")} <= found


def test_endpoints_extracts_dtos():
    eps = {e["signature"]: e for e in oas.endpoints(SPEC)}
    assert eps["POST /api/v1/payments"]["request"] == "PaymentRequest" and eps["POST /api/v1/payments"]["response"] == "Tx"
    assert eps["GET /api/v1/payments"]["response"] == "List<Tx>" and eps["GET /health"]["tag"] == "Infra"


@pytest.fixture()
def proj(client, tmp_path):
    d = tmp_path / "pagos"
    (d / "lib" / "features" / "payments").mkdir(parents=True)
    (d / "pubspec.yaml").write_text("name: pagos\n")
    (d / "lib" / "features" / "payments" / "remote.dart").write_text(
        "final r = dio.post('/api/v1/payments');\nfinal s = dio.get('/api/v1/payments/$ref/status');\n")
    (d / "docs").mkdir()
    (d / "docs" / "openapi.json").write_text(json.dumps(SPEC))
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    assert client.post("/api/projects", json={"id": "pagos", "name": "Pagos", "path": str(d)}).status_code == 201
    yield d
    for s in client.get("/api/mcps").json()["servers"]:
        if s["type"] == "openapi":
            client.delete(f"/api/mcps/{s['id']}")
    client.delete("/api/projects/pagos")


def test_file_source_preview_and_apply_without_duplicates(client, proj):
    r = client.post("/api/openapi", json={"project_id": "pagos", "source": {"kind": "file", "file": "docs/openapi.json"},
                                          "scan": {"ignore": ["^GET /health$"]},
                                          "plan": {"agent": "Claude Code", "subtasks": [{"title": "Datos de {tag}"}, {"title": "Cliente: {endpoints}", "agent": "OpenCode"}]}})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    assert cid == "openapi-pagos" and r.json()["status"] == "active"
    pv = client.post(f"/api/openapi/{cid}/preview").json()
    assert pv["counts"] == {"total": 5, "implemented": 2, "planned": 0, "missing": 2, "ignored": 1}
    assert pv["api"] == {"title": "Pagos", "version": "1.2", "openapi": "3.0.1"}
    states = {e["signature"]: e["state"] for g in pv["groups"] for e in g["endpoints"]}
    assert states["GET /api/v1/payments"] == "missing" and states["POST /api/v1/payments"] == "implemented"

    out = client.post(f"/api/openapi/{cid}/apply", json={"sprint": "S1"}).json()
    assert len(out["created"]) == 2 and out["artifact"] == f"pag_spec_openapi-{cid}.md"
    tasks = client.get("/api/tasks?project_id=pagos").json()
    tasks = tasks.get("tasks", tasks) if isinstance(tasks, dict) else tasks
    parents = {t["title"]: t for t in tasks if not t.get("parent_id")}
    qr = parents["API «QR»: Imagen QR"]
    assert qr["agent"] == "Claude Code" and qr["sprint"] == "S1" and "`GET /api/v1/qr/{ref}/image`" in qr["description"]
    full = client.get(f"/api/tasks/{qr['id']}").json()
    subs = full.get("subtasks") or full.get("children") or []
    assert [s["title"] for s in subs] == ["Datos de QR", "Cliente: `GET /api/v1/qr/{ref}/image`"]
    assert subs[1]["agent"] == "OpenCode" and subs[0]["code"] == f"{qr['code']}.1"
    assert len({t["code"] for t in tasks}) == len(tasks)  # códigos únicos

    again = client.post(f"/api/openapi/{cid}/apply").json()
    assert again["created"] == [] and again["counts"]["planned"] == 2 and again["counts"]["missing"] == 0
    # Borrar la tarea devuelve sus endpoints a pendientes
    client.delete(f"/api/tasks/{qr['id']}")
    assert client.post(f"/api/openapi/{cid}/preview").json()["counts"]["missing"] == 1
    # «Probar» desde la lista de conectores = vista previa
    run = client.post(f"/api/mcps/{cid}/run", json={}).json()
    assert run["ok"] and "5 endpoints" in run["stdout"]


class FakeApi:
    """Servidor del contrato y WSO2 simulados; guarda (método, ruta, cabeceras) de cada petición."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, req, timeout=None, context=None):
        u = urllib.parse.urlparse(req.full_url)
        h = {k.lower(): v for k, v in req.header_items()}
        body = req.data.decode() if req.data else ""
        self.calls.append((req.get_method(), u.path, u.query, h, body))
        status, data = self.routes(req.get_method(), u.path, u.query, h, body)
        if status != 200:
            raise urllib.error.HTTPError(req.full_url, status, "x", {}, io.BytesIO(b"{}"))
        r = io.BytesIO(json.dumps(data).encode())
        r.status = 200
        r.__enter__ = lambda *_: r
        r.__exit__ = lambda *_: False
        return r


def test_url_with_bearer_keeps_the_token_secret(client, proj, monkeypatch):
    import urllib.request
    fake = FakeApi(lambda m, p, q, h, b: (200, SPEC) if h.get("authorization") == "Bearer TOK-API-1" else (401, {}))
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    cid = client.post("/api/openapi", json={"project_id": "pagos", "source": {"kind": "url", "url": "https://api.test/v3/api-docs"},
                                            "auth": {"mode": "bearer"}, "secrets": {"token": "TOK-API-1"}}).json()["id"]
    assert client.post(f"/api/openapi/{cid}/preview").json()["counts"]["total"] == 5
    pub = client.get(f"/api/openapi/{cid}").json()
    assert pub["secrets"]["token"] is True and pub["last_run"]["counts"]["missing"] == 3
    raw = json.dumps(pub) + json.dumps(client.get("/api/mcps").json()) + json.dumps(client.get("/api/settings").json())
    from app.core.config import MCPS_REGISTRY
    assert "TOK-API" not in raw + MCPS_REGISTRY.read_text()
    client.put(f"/api/openapi/{cid}", json={"clear_secrets": ["token"]})
    r = client.post(f"/api/openapi/{cid}/preview")
    assert r.status_code == 502 and "autenticación" in r.json()["detail"]
    assert client.put(f"/api/openapi/{cid}", json={"scan": {"dirs": ["../fuera"]}}).status_code == 400
    client.delete(f"/api/mcps/{cid}")
    from app.core import secrets
    assert not secrets.get(f"openapi_{cid}_token")


def test_wso2_gets_a_token_and_downloads_from_the_devportal(client, proj, monkeypatch):
    import urllib.request

    def routes(m, p, q, h, b):
        if p == "/oauth2/token":
            form = urllib.parse.parse_qs(b)
            ok = form.get("grant_type") == ["password"] and form.get("username") == ["ana"] and h.get("authorization", "").startswith("Basic ")
            return (200, {"access_token": "AT-123456"}) if ok else (400, {})
        if p.endswith("/swagger") and "accessToken=AT-123456" in q:
            return 200, SPEC
        return 401, {}
    fake = FakeApi(routes)
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    cid = client.post("/api/openapi", json={
        "project_id": "pagos", "source": {"kind": "wso2", "verify_tls": False},
        "wso2": {"am_url": "https://am.test", "is_url": "https://is.test", "api_id": "abc"},
        "secrets": {"username": "ana", "password": "pw", "client_id": "cli", "client_secret": "sec"}}).json()["id"]
    pv = client.post(f"/api/openapi/{cid}/preview").json()
    assert pv["counts"]["total"] == 5
    assert not any("/client-registration/" in c[1] for c in fake.calls)  # sin permiso no registra clientes DCR
    assert all("pw" not in line and "AT-123456" not in line for line in pv["attempts"])
    hosts_tried = {(c[1], urllib.parse.urlparse(c[1]).path) for c in fake.calls if c[1] == "/oauth2/token"}
    assert hosts_tried
