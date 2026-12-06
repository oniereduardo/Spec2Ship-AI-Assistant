"""Capa HTTP (rules): define endpoints FastAPI y delega en `templates_service`."""
from fastapi import APIRouter

from . import templates_service as _service
from .templates_service import (
    GenerateIn,
)

router = APIRouter(prefix="/api/templates", tags=["templates"])

router.get("")(_service.list_templates)
router.get("/{tid}/targets")(_service.targets)
router.post("/{tid}/preview")(_service.preview)
router.post("/{tid}/generate")(_service.generate)

# Referencias a handlers del servicio
list_templates = _service.list_templates
targets = _service.targets
preview = _service.preview
generate = _service.generate
