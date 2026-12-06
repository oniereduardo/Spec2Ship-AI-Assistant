"""Capa HTTP (projects): define endpoints FastAPI y delega en `analyzers_service`."""
from fastapi import APIRouter

from . import analyzers_service as _service
from .analyzers_service import (
    SpecIn,
    TEMPLATE,
    TestIn,
)

router = APIRouter(prefix="/api/analyzers", tags=["analyzers"])

router.get("")(_service.list_analyzers)
router.get("/{aid}")(_service.get_analyzer)
router.post("", status_code=201)(_service.create_analyzer)
router.put("/{aid}")(_service.update_analyzer)
router.delete("/{aid}")(_service.delete_analyzer)
router.post("/test")(_service.test_analyzer)

# Referencias a handlers del servicio
list_analyzers = _service.list_analyzers
get_analyzer = _service.get_analyzer
create_analyzer = _service.create_analyzer
update_analyzer = _service.update_analyzer
delete_analyzer = _service.delete_analyzer
test_analyzer = _service.test_analyzer
