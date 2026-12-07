"""Capa HTTP (rules): define endpoints FastAPI y delega en `skills_service`."""
from fastapi import APIRouter

from . import skills_service as _service
from .skills_service import (
    FRONTMATTER,
    ImportCommandSkillIn,
    ImportLocalSkillsIn,
    ImportUrlSkillIn,
    TRIGGER_PATTERNS,
)

router = APIRouter(prefix="/api/skills", tags=["skills"])

router.get("/sources")(_service.list_skill_sources)
router.post("/import-local", status_code=201)(_service.import_local_skills)
router.post("/import-url", status_code=201)(_service.import_skill_from_url)
router.post("/import-command", status_code=201)(_service.import_skill_from_command)
router.get("")(_service.list_skills)
router.get("/detail")(_service.skill_detail)

# Referencias a handlers del servicio
list_skill_sources = _service.list_skill_sources
import_local_skills = _service.import_local_skills
import_skill_from_url = _service.import_skill_from_url
import_skill_from_command = _service.import_skill_from_command
list_skills = _service.list_skills
skill_detail = _service.skill_detail
