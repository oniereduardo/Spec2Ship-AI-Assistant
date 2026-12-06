"""Capa HTTP (projects): define endpoints FastAPI y delega en `onboarding_service`."""
from fastapi import APIRouter

from . import onboarding_service as _service
from .onboarding_service import (
    MARKERS,
    PACKS_DIR,
    PALETTE,
    PackIn,
    RegisterIn,
    RegisterItem,
    SKIP,
    ScanIn,
    slugify,
)

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])

router.get("/detect-agents")(_service.detect_agents)
router.post("/scan")(_service.scan)
router.get("/icon")(_service.onboarding_icon)
router.post("/register")(_service.register)
router.get("/rule-packs")(_service.rule_packs)
router.post("/rule-packs/apply")(_service.apply_rule_pack)

# Referencias a handlers del servicio
detect_agents = _service.detect_agents
scan = _service.scan
onboarding_icon = _service.onboarding_icon
register = _service.register
rule_packs = _service.rule_packs
apply_rule_pack = _service.apply_rule_pack
