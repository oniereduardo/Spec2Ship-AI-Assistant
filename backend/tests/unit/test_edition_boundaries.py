"""Tests unitarios de frontera Community vs Enterprise (S2S-083)."""
from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.core import config, context, edition, settings
from app.enterprise.auth import EnterpriseWorkspaceContextProvider
from app.main import create_app


def test_community_edition_is_default_and_blocks_enterprise_routes(monkeypatch):
    monkeypatch.delenv("ORCH_EDITION", raising=False)
    context.reset_workspace_context_provider()

    assert config.edition() == "community"
    assert settings.edition() == "community"
    assert settings.is_enterprise() is False

    caps = edition.capabilities()
    assert caps.is_enterprise() is False
    assert caps.supports_multi_workspace() is False
    assert caps.supports_remote_mcp() is False
    assert caps.supports_sso() is False
    assert caps.supports_webhooks() is False

    # Proveedor de contexto siempre retorna 'default' sin SSO/tokens
    ctx = context.current_workspace_context()
    assert ctx.workspace_id == "default"
    assert ctx.user_id == "default"
    assert context.current_workspace_id() == "default"
    assert context.current_user_id() == "default"

    # En modo community, /api/enterprise/status NO está montado (404)
    community_app = create_app()
    c = TestClient(community_app, base_url="http://127.0.0.1:8000")
    health = c.get("/api/health")
    assert health.status_code == 200
    assert health.json()["edition"] == "community"
    assert health.json()["capabilities"]["enterprise"] is False

    sys_info = c.get("/api/system/info")
    assert sys_info.status_code == 200
    assert sys_info.json()["edition"] == "community"

    ent = c.get("/api/enterprise/status")
    assert ent.status_code == 404


def test_enterprise_edition_activates_hooks_and_injectable_context(monkeypatch):
    monkeypatch.setenv("ORCH_EDITION", "enterprise")
    try:
        assert config.edition() == "enterprise"
        assert settings.is_enterprise() is True
        caps = edition.capabilities()
        assert caps.supports_multi_workspace() is True
        assert caps.supports_remote_mcp() is True
        assert caps.supports_sso() is True
        assert caps.supports_webhooks() is True

        # Factory monta rutas Enterprise sin errores de importación
        enterprise_app = create_app()
        c = TestClient(enterprise_app, base_url="http://127.0.0.1:8000")
        ent = c.get("/api/enterprise/status")
        assert ent.status_code == 200
        body = ent.json()
        assert body["edition"] == "enterprise"
        assert body["capabilities"]["multi_workspace"] is True
        assert body["maturity"] == "preview" and body["multi_tenant_isolation"] is False

        # Inyección del WorkspaceContextProvider Enterprise
        context.set_workspace_context_provider(EnterpriseWorkspaceContextProvider())
        fake_req = SimpleNamespace(
            headers={
                "x-orchestrator-workspace": "acme-corp",
                "x-orchestrator-user": "u-42",
                "x-orchestrator-role": "architect",
            }
        )
        # Fase 0 (S2S-082): sin vista previa explícita, las cabeceras sin firmar se ignoran
        monkeypatch.delenv("ORCH_ENTERPRISE_PREVIEW", raising=False)
        assert context.current_workspace_context(fake_req).workspace_id == "default"
        monkeypatch.setenv("ORCH_ENTERPRISE_PREVIEW", "1")
        resolved = context.current_workspace_context(fake_req)
        assert resolved.workspace_id == "acme-corp"
        assert resolved.user_id == "u-42"
        assert resolved.role == "architect"
    finally:
        context.reset_workspace_context_provider()


def test_no_reverse_imports_from_community_modules_to_enterprise():
    """Regla estricta: ningún módulo de app/modules/ puede importar app/enterprise/."""
    modules_dir = Path(__file__).resolve().parents[2] / "app" / "modules"
    violations: list[str] = []

    for py_file in sorted(modules_dir.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "app.enterprise" or alias.name.startswith("app.enterprise."):
                        violations.append(f"{py_file.relative_to(modules_dir)}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "app.enterprise" or mod.startswith("app.enterprise.") or mod.startswith("enterprise"):
                    violations.append(f"{py_file.relative_to(modules_dir)}: from {mod} import ...")

    assert violations == [], f"Imports inversos prohibidos hacia app/enterprise: {violations}"
