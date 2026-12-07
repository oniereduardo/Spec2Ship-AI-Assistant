# Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved. Commercial Enterprise License required.
"""Esqueleto Enterprise Licensing: estado de edición y verificación de capacidades."""
from __future__ import annotations

from fastapi import APIRouter

from app.core.edition import capabilities, get_edition

router = APIRouter(prefix="/api/enterprise", tags=["enterprise"])


@router.get("/status")
def enterprise_status() -> dict:
    return {
        "edition": get_edition(),
        "capabilities": capabilities().as_dict(),
        "license_state": "unconfigured",
        # Fase 0 (S2S-082): el aislamiento multi-tenant aún no es funcional
        "maturity": "preview",
        "multi_tenant_isolation": False,
    }


__all__ = ["router", "enterprise_status"]
