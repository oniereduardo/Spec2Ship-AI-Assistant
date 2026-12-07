"""Capa HTTP (dashboard): define endpoints FastAPI y delega en `search_service`."""
from fastapi import APIRouter

from . import search_service as _service
from .search_service import (
    MAX_FILE,
    fold,
    snippet,
)

router = APIRouter(prefix="/api/search", tags=["search"])

router.get("")(_service.search)

# Referencias a handlers del servicio
search = _service.search
