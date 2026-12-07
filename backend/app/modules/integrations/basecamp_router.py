"""Capa HTTP (integrations): define endpoints FastAPI y delega en `basecamp_service`."""
from fastapi import APIRouter

from . import basecamp_service as _service
from .basecamp_service import (
    ConfigIn,
    DraftIn,
    GroupRule,
    Lista,
    MESES,
    OUT_DIR,
    ProjectBasecampCfg,
    RunIn,
    SECTION,
    SUB,
    TASK,
    Task,
    parse_report,
)

router = APIRouter(prefix="/api/basecamp", tags=["basecamp"])

router.get("/status")(_service.status)
router.patch("/config")(_service.set_config)
router.post("/draft")(_service.draft)
router.post("/run")(_service.run)

# Referencias a handlers del servicio
status = _service.status
set_config = _service.set_config
draft = _service.draft
run = _service.run
