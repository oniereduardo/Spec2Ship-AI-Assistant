"""Capa HTTP (actions): define endpoints FastAPI y delega en `handlers_service`."""
from fastapi import APIRouter

from . import handlers_service as _service
from .handlers_service import (
    CATALOG,
    EXAMPLES,
    MESES,
    MONTHS_EN,
    notify_desktop,
    notify_if_closed,
)

router = APIRouter(prefix="/api/actions", tags=["actions"])

router.get("")(_service.catalog)
router.get("/workflow-status")(_service.workflow_status)
router.post("/claim")(_service.claim)
router.post("/handoff")(_service.handoff)
router.post("/project-map")(_service.regenerate_project_map)
router.post("/monthly-report")(_service.monthly_report)
router.post("/seed-examples")(_service.seed_examples)
router.delete("/seed-examples")(_service.remove_examples)
router.post("/notify")(_service.notify)
router.post("/selftest")(_service.selftest)

# Referencias a handlers del servicio
catalog = _service.catalog
workflow_status = _service.workflow_status
claim = _service.claim
handoff = _service.handoff
regenerate_project_map = _service.regenerate_project_map
monthly_report = _service.monthly_report
seed_examples = _service.seed_examples
remove_examples = _service.remove_examples
notify = _service.notify
selftest = _service.selftest
