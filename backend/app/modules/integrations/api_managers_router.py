"""Capa HTTP (integrations · API Managers & Swaggers): delega en `api_managers_service`."""
from fastapi import APIRouter

from . import api_managers_service as _service

router = APIRouter(prefix="/api/api-managers", tags=["api-managers"])

router.get("")(_service.list_managers)
router.post("", status_code=201)(_service.create_manager)
router.post("/migrate-legacy")(_service.migrate_legacy)
router.get("/{mid}")(_service.get_manager)
router.put("/{mid}")(_service.update_manager)
router.delete("/{mid}")(_service.delete_manager)
router.post("/{mid}/test")(_service.test_manager)
router.post("/{mid}/sync")(_service.sync_manager)
router.post("/{mid}/plan")(_service.plan_manager)
router.post("/{mid}/probe-endpoint")(_service.probe_endpoint)
