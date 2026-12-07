"""Esqueleto Enterprise Auth (SSO, RBAC y proveedor de contexto multi-tenant)."""
from __future__ import annotations

from typing import Any

from app.core.config import DEFAULT_USER_ID, DEFAULT_WORKSPACE_ID
from app.core.context import WorkspaceContext


class EnterpriseWorkspaceContextProvider:
    """Resolutor de contexto autenticado (esqueleto para futura integración SSO/JWT)."""

    def resolve(self, request: Any | None = None) -> WorkspaceContext:
        if request is not None and hasattr(request, "headers"):
            ws = request.headers.get("x-orchestrator-workspace") or DEFAULT_WORKSPACE_ID
            uid = request.headers.get("x-orchestrator-user") or DEFAULT_USER_ID
            role = request.headers.get("x-orchestrator-role") or None
            return WorkspaceContext(workspace_id=ws, user_id=uid, role=role)
        return WorkspaceContext(workspace_id=DEFAULT_WORKSPACE_ID, user_id=DEFAULT_USER_ID, role=None)


__all__ = ["EnterpriseWorkspaceContextProvider"]
