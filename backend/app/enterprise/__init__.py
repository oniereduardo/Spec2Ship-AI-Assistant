# Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved. Commercial Enterprise License required.
"""Punto de entrada condicional para la edición Enterprise de Spec2Ship.

Solo se importa y ejecuta desde `app.main` cuando `ORCH_EDITION="enterprise"`.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI

from app.core.context import set_workspace_context_provider
from app.core.edition import is_enterprise


def register_enterprise(app: FastAPI) -> dict[str, Any]:
    """Monta routers, middlewares y proveedores Enterprise solo si ORCH_EDITION='enterprise'."""
    if not is_enterprise():
        return {"enabled": False, "routers": []}

    from .analytics import export_router, retention_router
    from .auth import EnterpriseWorkspaceContextProvider
    from .auth import router as auth_router
    from .federation import router as federation_router
    from .licensing import router as licensing_router

    set_workspace_context_provider(EnterpriseWorkspaceContextProvider())
    logging.getLogger("spec2ship.enterprise").warning(
        "Edición Enterprise en VISTA PREVIA: sin aislamiento multi-tenant de datos ni validación OIDC; "
        "no la uses con varios clientes (ver docs/ENTERPRISE.md)."
    )

    for r in (licensing_router, auth_router, federation_router, retention_router, export_router):
        app.include_router(r)

    return {
        "enabled": True,
        "routers": [
            "/api/enterprise/status",
            "/api/enterprise/auth",
            "/api/enterprise/federation",
            "/api/enterprise/retention",
            "/api/enterprise/export",
            "/api/enterprise/import",
        ],
    }


__all__ = ["register_enterprise"]
