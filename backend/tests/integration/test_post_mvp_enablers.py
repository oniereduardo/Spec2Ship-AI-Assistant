"""Pruebas integrales de las 4 habilitadoras de S2S-082 (S2S-078, S2S-079, S2S-080, S2S-081)."""
from __future__ import annotations

from pathlib import Path

from app.core.config import APP_ROOT


def test_s2s_078_methodology_catalog_project_creation_and_bootstrap(client, tmp_path):
    """S2S-078: catálogo de metodologías, alta/edición con methodology_key y autoconfiguración de rules/00-methodology.md."""
    cat = client.get("/api/projects/methodologies")
    assert cat.status_code == 200
    keys = {m["key"] for m in cat.json()["methodologies"]}
    assert {"spec_driven", "scrum", "kanban", "enterprise_hybrid"} <= keys

    repo = tmp_path / "scrum-service"
    repo.mkdir()
    (repo / "README.md").write_text("# Scrum Service\n", encoding="utf-8")

    created = client.post(
        "/api/projects",
        json={
            "id": "scrum-svc",
            "name": "Scrum Service",
            "path": str(repo),
            "methodology_key": "scrum",
            "methodology_config": {"sprint_days": 14},
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["methodology_key"] == "scrum"

    boot = client.post("/api/projects/scrum-svc/bootstrap", json={"install_agents": False})
    assert boot.status_code == 200, boot.text
    bdata = boot.json()
    assert bdata["methodology"]["key"] == "scrum"
    assert bdata["methodology_rule_created"] is True

    # Limpieza
    client.delete("/api/projects/scrum-svc", params={"purge_files": True})


def test_s2s_079_users_project_members_roles_and_dynamic_profile(client):
    """S2S-079: registro de usuarios, asignación de rol por proyecto y perfil dinámico de vistas/skills."""
    roles = client.get("/api/projects/roles")
    assert roles.status_code == 200
    role_ids = {r["role"] for r in roles.json()["roles"]}
    assert {"architect", "pm", "backend_dev", "frontend_dev", "mobile_dev", "qa_engineer", "devops"} <= role_ids

    u = client.post("/api/projects/users", json={"id": "ana.qa", "name": "Ana QA", "email": "ana@example.com"})
    assert u.status_code == 201, u.text
    assert u.json()["id"] == "ana.qa"

    m = client.put(
        "/api/projects/alpha/members",
        json={"user_id": "ana.qa", "role": "qa_engineer", "role_preferences": {"auto_screenshots": True}},
    )
    assert m.status_code == 200, m.text
    assert m.json()["role"] == "qa_engineer"
    assert "artifacts" in m.json()["profile"]["recommended_views"]

    members = client.get("/api/projects/alpha/members").json()["members"]
    assert any(x["user_id"] == "ana.qa" and x["role"] == "qa_engineer" for x in members)

    prof = client.get("/api/projects/alpha/profile", params={"user_id": "ana.qa"})
    assert prof.status_code == 200
    assert prof.json()["role"] == "qa_engineer"
    assert prof.json()["role_preferences"]["auto_screenshots"] is True


def test_s2s_080_ast_openapi_ingestion_and_cross_project_canonical_resolution(client, tmp_path):
    """S2S-080: extracción AST/OpenAPI y webhook push resolviendo al MISMO nodo canónico cross-project."""
    be_repo = tmp_path / "orders-be"
    fe_repo = tmp_path / "orders-fe"
    be_repo.mkdir()
    fe_repo.mkdir()
    (be_repo / "router.py").write_text(
        'from fastapi import APIRouter\n'
        'router = APIRouter(prefix="/api/v1/orders")\n'
        '@router.post("")\n'
        'def create_order(): pass\n',
        encoding="utf-8",
    )
    (fe_repo / "ordersApi.js").write_text(
        "export const createOrder = (body) => api.post('/api/v1/orders', body)\n",
        encoding="utf-8",
    )

    assert client.post("/api/projects", json={"id": "orders-be", "name": "Orders BE", "path": str(be_repo)}).status_code == 201
    assert client.post("/api/projects", json={"id": "orders-fe", "name": "Orders FE", "path": str(fe_repo)}).status_code == 201

    try:
        # 1. Ingesta vía webhook push para backend (EXPOSES) y frontend (CONSUMES)
        w1 = client.post("/api/graph/webhooks/push", json={"project_id": "orders-be", "ref": "refs/heads/main"})
        assert w1.status_code == 200, w1.text
        assert w1.json()["contracts_detected"] >= 1
        assert w1.json()["nodes_created"] == 1

        w2 = client.post("/api/graph/webhooks/push", json={"project_id": "orders-fe", "ref": "refs/heads/main"})
        assert w2.status_code == 200, w2.text
        assert w2.json()["contracts_detected"] >= 1
        # Debe reutilizar el MISMO nodo canónico sin duplicarlo!
        assert w2.json()["nodes_created"] == 0

        # 2. Ingesta OpenAPI adicional
        oa = client.post(
            "/api/graph/ingest",
            json={
                "project_id": "orders-be",
                "openapi_spec": {"paths": {"/api/v1/orders/{order_id}": {"get": {"summary": "Obtener orden"}}}},
                "direction": "exposes",
                "env": "prod",
            },
        )
        assert oa.status_code == 200 and oa.json()["nodes_created"] == 1

        # 3. ContextBuilder de orders-fe debe ver a orders-be a través del contrato canónico compartido
        ctx = client.get("/api/graph/context", params={"project_id": "orders-fe", "role": "frontend_dev", "max_depth": 2})
        assert ctx.status_code == 200, ctx.text
        data = ctx.json()
        assert "orders-be" in data["cross_project_links"]
        ckeys = {it["node"]["canonical_key"] for it in data["items"] if it["node"].get("canonical_key")}
        assert "api:rest:POST:/api/v1/orders" in ckeys
    finally:
        client.delete("/api/projects/orders-be", params={"purge_files": True})
        client.delete("/api/projects/orders-fe", params={"purge_files": True})


def test_s2s_081_windows_powershell_postgresql_detection_and_docs():
    """S2S-081: start.ps1 autodetecta PostgreSQL 16 en Windows/WSL2 y existe guía operativa."""
    ps1 = (APP_ROOT / "start.ps1").read_text(encoding="utf-8")
    assert "ORCH_DATABASE_URL" in ps1 and "pg_isready" in ps1 and "ORCH_USE_SQLITE" in ps1
    doc = APP_ROOT / "docs" / "windows-postgresql-wsl2.md"
    assert doc.is_file() and "PostgreSQL 16" in doc.read_text(encoding="utf-8")
