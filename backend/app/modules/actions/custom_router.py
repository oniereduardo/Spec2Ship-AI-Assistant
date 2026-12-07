"""Capa HTTP (actions): define endpoints FastAPI y delega en `custom_service`."""
from fastapi import APIRouter

from . import custom_service as _service
from .custom_service import (
    ExportToRepoIn,
    ImportActionsIn,
    RunIn,
)

router = APIRouter(prefix="/api/custom-actions", tags=["custom-actions"])

router.get("")(_service.list_actions)
router.get("/presets")(_service.get_presets)
router.post("/import", status_code=201)(_service.import_actions)
router.post("", status_code=201)(_service.create_action)
router.put("/{aid}")(_service.edit_action)
router.delete("/{aid}")(_service.delete_action)
router.post("/{aid}/export-to-repo")(_service.export_to_repo)
router.post("/{aid}/run")(_service.run_action)

# Referencias a handlers del servicio
list_actions = _service.list_actions
get_presets = _service.get_presets
import_actions = _service.import_actions
create_action = _service.create_action
edit_action = _service.edit_action
delete_action = _service.delete_action
export_to_repo = _service.export_to_repo
run_action = _service.run_action
