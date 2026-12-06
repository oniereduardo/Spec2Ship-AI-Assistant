"""Punto de entrada condicional para la edición Enterprise de Spec2Ship.

Solo se importa y ejecuta desde `app.main` cuando `ORCH_EDITION="enterprise"`.
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from app.core.edition import is_enterprise


def register_enterprise(app: FastAPI) -> dict[str, Any]:
    """Monta routers, middlewares y proveedores Enterprise solo si ORCH_EDITION='enterprise'."""
    if not is_enterprise():
        return {"enabled": False, "routers": []}

    from .licensing import router as licensing_router

    app.include_router(licensing_router)
    return {
        "enabled": True,
        "routers": ["/api/enterprise/status"],
    }


__all__ = ["register_enterprise"]
