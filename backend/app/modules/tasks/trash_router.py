"""Capa HTTP (tasks): define endpoints FastAPI y delega en `trash_service`."""
from fastapi import APIRouter

from . import trash_service as _service
from .trash_service import (
    RETENTION_DAYS,
    RestoreIn,
    purge_expired,
)

router = APIRouter(prefix="/api/trash", tags=["trash"])

router.get("")(_service.list_trash)
router.post("/restore")(_service.restore_item)
router.delete("/task/{task_id}")(_service.purge_task)
router.delete("/artifact/{trash_name}")(_service.purge_artifact)
router.delete("")(_service.empty_trash)

# Referencias a handlers del servicio
list_trash = _service.list_trash
restore_item = _service.restore_item
purge_task = _service.purge_task
purge_artifact = _service.purge_artifact
empty_trash = _service.empty_trash
