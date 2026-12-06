"""Capa HTTP (dashboard): define endpoints FastAPI y delega en `service`."""
from fastapi import APIRouter

from . import service as _service
from .service import (
    COLUMN,
    CREATED_STATUS_RE,
    MES_CORTO,
    PHASE_META,
    PRIO,
)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

router.get("")(_service.dashboard)

# Referencias a handlers del servicio
dashboard = _service.dashboard
