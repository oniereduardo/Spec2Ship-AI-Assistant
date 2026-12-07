"""Pruebas de integración del Integrador de API Managers & Swaggers conectado al Grafo Neuronal y MCP (S2S-087)."""
from __future__ import annotations

import io
import json
import urllib.parse
from pathlib import Path

from app.modules.integrations import api_managers_service as apim
from app.modules.integrations import openapi_sync as oas

SAMPLE_SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Payments Gateway", "version": "2.1.0"},
    "servers": [{"url": "https://gw.demo.local/v2"}],
    "components": {
        "schemas": {
            "TransferIn": {
                "type": "object",
                "required": ["amount", "toAccount"],
                "properties": {
                    "amount": {"type": "number"},
                    "toAccount": {"type": "string"},
                },
            },
            "TransferOut": {
                "type": "object",
                "properties": {
                    "txId": {"type": "string"},
                    "status": {"type": "string"},
                },
            },
        }
    },
    "paths": {
        "/api/v2/apim-transfers": {
            "post": {
                "tags": ["Transfers"],
                "summary": "Ejecutar transferencia",
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/TransferIn"},
                            "example": {"amount": 25.5, "toAccount": "ACC-9"},
                        }
                    }
                },
                "responses": {
                    "201": {
                        "description": "Creada",
                        "content": {
                            "application/json": {"schema": {"$ref": "#/components/schemas/TransferOut"}}
                        },
                    },
                    "422": {"description": "Saldo insuficiente"},
                },
            },
            "get": {
                "tags": ["Transfers"],
                "summary": "Listar transferencias",
                "parameters": [
                    {"name": "limit", "in": "query", "required": False, "schema": {"type": "integer"}},
                ],
                "responses": {"200": {"description": "OK"}},
            },
        },
        "/api/v2/apim-cards/{cardId}": {
            "get": {
                "tags": ["Cards"],
                "summary": "Detalle de tarjeta",
                "parameters": [
                    {"name": "cardId", "in": "path", "required": True, "schema": {"type": "string"}},
                ],
                "responses": {"200": {"description": "OK"}},
            }
        },
    },
}


class _FakeHttpResponse:
    def __init__(self, status: int, body: bytes, headers: dict[str, str] | None = None):
        self.status = status
        self._buf = io.BytesIO(body)
        self.headers = headers or {"Content-Type": "application/json", "Set-Cookie": "SESSION=secret"}

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _create_flutter_project(client, tmp_path: Path, pid: str = "wallet-app") -> Path:
    repo = tmp_path / pid
    (repo / "lib" / "features" / "transfers").mkdir(parents=True)
    (repo / "pubspec.yaml").write_text(f"name: {pid.replace('-', '_')}\n", encoding="utf-8")
    (repo / "lib" / "features" / "transfers" / "ds.dart").write_text(
        "class Ds { Future<void> run(dio) => dio.post('/api/v2/apim-transfers'); }\n",
        encoding="utf-8",
    )
    assert client.post("/api/projects", json={"id": pid, "name": "Wallet App", "stack": "Flutter", "path": str(repo)}).status_code == 201
    return repo


def test_api_manager_oauth2_password_sync_neural_graph_probe_and_mcp(client, tmp_path, monkeypatch):
    """CRUD + OAuth2 Password IdP + sync al Grafo Neuronal + live probe sin fugas + herramientas MCP."""
    _create_flutter_project(client, tmp_path, "wallet-app")
    seen_calls: list[tuple[str, str, dict[str, str], str]] = []

    def fake_urlopen(req, timeout=None, context=None):
        u = urllib.parse.urlparse(req.full_url)
        hdrs = {k.lower(): v for k, v in req.header_items()}
        body = req.data.decode("utf-8", "replace") if req.data else ""
        seen_calls.append((req.get_method(), req.full_url, hdrs, body))
        if u.path == "/idp/token":
            assert "grant_type=password" in body
            assert "username=alice" in body
            return _FakeHttpResponse(200, json.dumps({"access_token": "tok-idp-123"}).encode())
        if u.path == "/v3/api-docs":
            assert hdrs.get("authorization") == "Bearer tok-idp-123"
            return _FakeHttpResponse(200, json.dumps(SAMPLE_SPEC).encode())
        if u.path == "/v2/api/v2/apim-cards/card-77":
            assert hdrs.get("authorization") == "Bearer tok-idp-123"
            return _FakeHttpResponse(200, json.dumps({"cardId": "card-77", "active": True}).encode())
        return _FakeHttpResponse(404, b'{"detail":"not found"}')

    monkeypatch.setattr(oas.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(apim.urllib.request, "urlopen", fake_urlopen)

    # 1. Crear integración API Manager con seguridad OAuth2 Password (Keycloak/WSO2 IS)
    created = client.post(
        "/api/api-managers",
        json={
            "project_id": "wallet-app",
            "name": "Payments Gateway (Keycloak)",
            "platform": "api_gateway",
            "graph_role": "consumer",
            "spec_url": "https://gw.demo.local/v3/api-docs",
            "base_url": "https://gw.demo.local/v2",
            "security": {
                "type": "oauth2_password",
                "idp_name": "Keycloak",
                "token_url": "https://gw.demo.local/idp/token",
                "scope": "openid payments:read",
            },
            "secrets": {"username": "alice", "password": "secret-password", "client_id": "web-cli"},
        },
    )
    assert created.status_code == 201, created.text
    mid = created.json()["id"]
    assert created.json()["secrets"]["password"] is True
    assert "secret-password" not in created.text  # Secretos nunca salen por la API

    # 2. Probar conexión
    t_res = client.post(f"/api/api-managers/{mid}/test", json={}).json()
    assert t_res["ok"] is True
    assert t_res["endpoints_count"] == 3

    # 3. Sincronizar al Grafo Neuronal vía herramienta MCP `sync_api_contracts`
    mcp_sync = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "sync_api_contracts", "arguments": {"project_id": "wallet-app", "auto_plan": False}},
        },
    ).json()
    assert mcp_sync["result"]["isError"] is False
    sync_payload = mcp_sync["result"]["structuredContent"]["results"][0]
    assert sync_payload["counts"]["total"] == 3
    assert sync_payload["counts"]["implemented"] == 1
    assert sync_payload["counts"]["missing"] == 2
    assert sync_payload["graph"]["contracts_detected"] == 3

    # 4. Inspeccionar contrato vía MCP `inspect_contract`: contiene URL completa, request/response y params
    insp = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "inspect_contract", "arguments": {"canonical_key": "api:rest:POST:/api/v2/apim-transfers"}},
        },
    ).json()["result"]["structuredContent"]
    assert insp["base_url"] == "https://gw.demo.local/v2"
    assert insp["full_url"] == "https://gw.demo.local/v2/api/v2/apim-transfers"
    assert insp["security_type"] == "oauth2_password"
    assert insp["idp_name"] == "Keycloak"
    assert insp["implementation_state"] == "implemented"
    assert "amount" in (insp["json_schema"].get("request") or {}).get("properties", {})
    assert "txId" in (insp["json_schema"].get("response") or {}).get("properties", {})

    # 5. Probar endpoint en vivo vía herramienta MCP `test_api_endpoint`
    probe = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "test_api_endpoint",
                "arguments": {
                    "project_id": "wallet-app",
                    "method": "GET",
                    "path": "/api/v2/apim-cards/{cardId}",
                    "path_params": {"cardId": "card-77"},
                },
            },
        },
    ).json()["result"]["structuredContent"]
    assert probe["ok"] is True
    assert probe["status_code"] == 200
    assert probe["response_json"] == {"cardId": "card-77", "active": True}
    assert probe["response_headers"]["Set-Cookie"] == "••••"

    # 6. Planificar endpoints faltantes vía MCP `plan_missing_api_endpoints` (idempotente sin duplicados)
    plan1 = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "plan_missing_api_endpoints", "arguments": {"project_id": "wallet-app", "sprint": "S9"}},
        },
    ).json()["result"]["structuredContent"]["results"][0]
    assert len(plan1["created"]) == 2

    plan2 = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "plan_missing_api_endpoints", "arguments": {"project_id": "wallet-app"}},
        },
    ).json()["result"]["structuredContent"]["results"][0]
    assert plan2["created"] == []


def test_api_manager_apikey_query_redaction_and_legacy_migration(client, tmp_path, monkeypatch):
    """API Key en query redacta el secreto en respuesta y migrate-legacy migra conectores openapi de mcps.json."""
    repo = _create_flutter_project(client, tmp_path, "legacy-app")
    (repo / "docs").mkdir()
    (repo / "docs" / "openapi.json").write_text(json.dumps(SAMPLE_SPEC), encoding="utf-8")

    # 1. Crear conector OpenAPI heredado en /api/openapi (mcps.json) con secreto guardado
    r_leg = client.post(
        "/api/openapi",
        json={
            "project_id": "legacy-app",
            "name": "Legacy Swagger",
            "source": {"kind": "file", "file": "docs/openapi.json"},
            "secrets": {"token": "legacy-tok-999"},
        },
    )
    assert r_leg.status_code == 201
    leg_id = r_leg.json()["id"]

    listed_before = client.get("/api/api-managers").json()
    assert listed_before["legacy_count"] == 1
    assert leg_id in listed_before["legacy_ids"]

    # 2. Migrar a api_managers.json preservando secretos del llavero y limpiando mcps.json
    mig = client.post("/api/api-managers/migrate-legacy", json={}).json()
    assert leg_id in mig["migrated"]
    assert leg_id in mig["removed_from_mcps"]

    listed_after = client.get("/api/api-managers").json()
    assert listed_after["legacy_count"] == 0
    mgr = next(m for m in listed_after["managers"] if m["id"] == leg_id)
    assert mgr["secrets"]["token"] is True  # Secreto conservado intacto

    # 3. Configurar API Key en query y probar redacción de URL al hacer probe
    def fake_urlopen(req, timeout=None, context=None):
        assert "api_key=super-secret-key" in req.full_url
        return _FakeHttpResponse(200, b'{"ok":true}')

    monkeypatch.setattr(apim.urllib.request, "urlopen", fake_urlopen)
    upd = client.put(
        f"/api/api-managers/{leg_id}",
        json={
            "base_url": "https://api.example.test",
            "security": {"type": "api_key", "api_key_name": "api_key", "api_key_in": "query"},
            "secrets": {"api_key": "super-secret-key"},
        },
    )
    assert upd.status_code == 200
    pr = client.post(
        f"/api/api-managers/{leg_id}/probe-endpoint",
        json={"method": "GET", "path": "/api/v2/apim-transfers"},
    ).json()
    assert pr["ok"] is True
    assert "super-secret-key" not in pr["url"]
    assert "api_key=%E2%80%A2%E2%80%A2%E2%80%A2%E2%80%A2" in pr["url"] or "••••" in pr["url"]
