"""Pruebas de integración S2S-082: Gate AGE/pgvector, búsqueda híbrida RRF, SSO/JWT, retención y exportación."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.context import reset_workspace_context_provider
from app.db import get_conn
from app.main import create_app


def _enterprise_client(monkeypatch, headers: dict[str, str]):
    monkeypatch.setenv("ORCH_EDITION", "enterprise")
    app = create_app()
    tc = TestClient(app, base_url="http://127.0.0.1:8000", headers=headers)
    return tc


def test_community_mode_does_not_mount_s2s_082_enterprise_routes(client):
    """CA-06: En modo Community ninguna ruta /api/enterprise/* debe estar expuesta."""
    for path in (
        "/api/enterprise/federation/extensions-gate",
        "/api/enterprise/auth/sso",
        "/api/enterprise/retention/policy",
        "/api/enterprise/export",
    ):
        assert client.get(path).status_code == 404


def test_hybrid_search_and_context_builder_query_boost(client, tmp_path: Path):
    """CA-02: Búsqueda híbrida RRF (léxica + vectorial + relacional) y boost por query en ContextBuilder."""
    repo = tmp_path / "payments_api"
    (repo / "app").mkdir(parents=True)
    (repo / "app" / "router.py").write_text(
        'from fastapi import APIRouter\nrouter = APIRouter(prefix="/api/v1")\n'
        '@router.post("/transfers")\ndef create_transfer(): return {}\n'
        '@router.get("/health-check")\ndef hc(): return {}\n',
        encoding="utf-8",
    )
    assert client.post("/api/projects", json={"id": "pay-api", "name": "Pay API", "path": str(repo)}).status_code == 201
    assert client.post("/api/graph/ingest", json={"project_id": "pay-api", "scan_repo": True}).status_code == 200

    r = client.get("/api/graph/hybrid-search?q=transfers&project_id=pay-api&role=backend_dev")
    assert r.status_code == 200
    body = r.json()
    assert body["vector_backend"] == "hashed_cosine_256d"
    assert body["dimensions"] == 256
    assert body["items"]
    top = body["items"][0]
    assert "transfers" in top["canonical_key"]
    assert top["signals"]["lexical"] > 0
    assert top["signals"]["semantic"] > 0

    # ContextBuilder con parámetro opcional `query` prioriza el nodo coincidente
    ctx = client.get("/api/graph/context?project_id=pay-api&role=backend_dev&query=transfers").json()
    assert any("transfers" in (it["node"].get("canonical_key") or "") for it in ctx["items"])

    # Búsqueda global /api/search incluye contratos del grafo
    sr = client.get("/api/search?q=transfers&project_id=pay-api").json()
    assert any(res["kind"] == "contract" for res in sr["results"])


def test_enterprise_preview_fails_closed_without_explicit_flag(client, monkeypatch):
    """Fase 0 (S2S-082, auditoría QA Hallazgo 2): sin validación OIDC real no se emiten sesiones a petición."""
    monkeypatch.delenv("ORCH_ENTERPRISE_PREVIEW", raising=False)
    try:
        ec = _enterprise_client(monkeypatch, dict(client.headers))
        r = ec.post(
            "/api/enterprise/auth/session",
            json={"user_id": "intruso", "email": "x@acme.example", "workspace_id": "ws-otro", "role": "devops"},
        )
        assert r.status_code == 503
        assert "vista previa" in r.json()["detail"]
        me = ec.get("/api/enterprise/auth/me", headers={"X-Orchestrator-Workspace": "ws-otro"}).json()
        assert me["workspace_id"] == "default"
        st = ec.get("/api/enterprise/status").json()
        assert st["maturity"] == "preview" and st["multi_tenant_isolation"] is False
    finally:
        reset_workspace_context_provider()


def test_enterprise_gate_sso_retention_and_multitenant_export(client, monkeypatch, tmp_path: Path):
    """CA-01, CA-03, CA-05: Gate AGE/pgvector, consultas acotadas, SSO/JWT, retención y exportación multi-tenant."""
    monkeypatch.setenv("ORCH_ENTERPRISE_PREVIEW", "1")  # emisión de sesiones solo en vista previa explícita
    try:
        ec = _enterprise_client(monkeypatch, dict(client.headers))

        # 1. CA-01: Gate Apache AGE + pgvector y consulta acotada
        gate = ec.get("/api/enterprise/federation/extensions-gate")
        assert gate.status_code == 200
        gdata = gate.json()
        assert "extensions" in gdata and "vector" in gdata["extensions"] and "age" in gdata["extensions"]
        assert gdata["bounded_query_policy"]["raw_cypher_allowed"] is False
        assert gdata["bounded_query_policy"]["max_depth"] == 3
        assert len(gdata["platform_matrix"]) >= 3
        assert len(gdata["embedding_profiles"]) >= 3
        assert gdata["benchmarks"]["hybrid_search_ms"] >= 0

        # Rechaza mutación Cypher/SQL
        bad_q = ec.post(
            "/api/enterprise/federation/query",
            json={"operation": "hybrid_search", "query": "MATCH (n) DELETE n"},
        )
        assert bad_q.status_code == 400

        # Regresión auditoría QA (Hallazgo 4): se rechazan sentencias de escritura, no palabras sueltas
        for stmt in ("MATCH (n) DETACH DELETE n", "CREATE (n:Contract)", "DROP TABLE users",
                     "update tasks set status='done'", "INSERT INTO users VALUES (1)", "CALL db.labels()"):
            r_stmt = ec.post("/api/enterprise/federation/query", json={"operation": "hybrid_search", "query": stmt})
            assert r_stmt.status_code == 400, stmt
        for natural in ("update user profile", "create order", "delete account", "set budget limit", "drop shipping"):
            r_nat = ec.post("/api/enterprise/federation/query", json={"operation": "hybrid_search", "query": natural})
            assert r_nat.status_code == 200, (natural, r_nat.text)
        assert "ms búsqueda híbrida" in gdata["decision"]["verdict"] or gdata["decision"]["activate_pgvector"]

        # 2. CA-03: SSO/OIDC + sesión JWT HS256
        sso_put = ec.put(
            "/api/enterprise/auth/sso",
            json={
                "enabled": True,
                "provider": "oidc",
                "issuer": "https://sso.acme.example",
                "client_id": "spec2ship-ent",
                "allowed_domains": ["acme.example"],
                "default_workspace_id": "ws-acme",
                "default_role": "architect",
            },
        )
        assert sso_put.status_code == 200
        assert sso_put.json()["enabled"] is True

        # Dominio no autorizado -> 403
        denied = ec.post(
            "/api/enterprise/auth/session",
            json={"user_id": "u-bad", "email": "x@evil.test", "workspace_id": "ws-acme", "role": "architect"},
        )
        assert denied.status_code == 403

        # Dominio válido -> JWT HS256 válido resuelto en /me
        issued = ec.post(
            "/api/enterprise/auth/session",
            json={
                "user_id": "u-alice",
                "name": "Alice",
                "email": "alice@acme.example",
                "workspace_id": "ws-acme",
                "role": "backend_dev",
            },
        )
        assert issued.status_code == 200
        jwt_tok = issued.json()["token"]
        me = ec.get("/api/enterprise/auth/me", headers={"Authorization": f"Bearer {jwt_tok}"})
        assert me.status_code == 200
        assert me.json()["workspace_id"] == "ws-acme"
        assert me.json()["user_id"] == "u-alice"
        assert me.json()["role"] == "backend_dev"

        # 3. CA-05: Retención avanzada (dry_run y purga real) + exportación/importación multi-tenant sin secretos
        pdir = tmp_path / "ent_proj"
        pdir.mkdir()
        assert ec.post("/api/projects", json={"id": "ent-p", "name": "Ent Proj", "path": str(pdir)}).status_code == 201
        old_ts = (datetime.now(timezone.utc) - timedelta(days=120)).isoformat()
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO task_logs(project_id,task_id,kind,level,agent,message,data,source,created_at) "
                "VALUES('ent-p',NULL,'log','info','Antigravity','old log','{}','api',?)",
                (old_ts,),
            )

        assert ec.put(
            "/api/enterprise/retention/policy",
            json={"log_retention_days": 30, "trash_retention_days": 15, "notification_retention_days": 30, "backup_keep_count": 7},
        ).status_code == 200

        dry = ec.post("/api/enterprise/retention/run", json={"workspace_id": "default", "dry_run": True}).json()
        assert dry["dry_run"] is True
        assert dry["affected"]["task_logs"] >= 1

        real = ec.post("/api/enterprise/retention/run", json={"workspace_id": "default", "dry_run": False}).json()
        assert real["dry_run"] is False
        assert real["affected"]["task_logs"] >= 1

        after = ec.post("/api/enterprise/retention/run", json={"workspace_id": "default", "dry_run": True}).json()
        assert after["affected"]["task_logs"] == 0

        # Exportación sin secretos + reimportación idempotente
        exp = ec.get("/api/enterprise/export?workspace_id=default").json()
        assert exp["secrets_included"] is False
        assert exp["counts"]["projects"] >= 1
        assert "token" not in str(exp["data"])

        imp_dry = ec.post(
            "/api/enterprise/import",
            json={"schema_version": "1.0", "target_workspace_id": "default", "dry_run": True, "data": exp["data"]},
        ).json()
        assert imp_dry["dry_run"] is True

        imp_real = ec.post(
            "/api/enterprise/import",
            json={"schema_version": "1.0", "target_workspace_id": "default", "dry_run": False, "data": exp["data"]},
        ).json()
        assert imp_real["dry_run"] is False
        assert imp_real["skipped"]["projects"] >= 1  # idempotente, no duplica
    finally:
        reset_workspace_context_provider()
