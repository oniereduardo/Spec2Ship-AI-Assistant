"""Capa HTTP (integrations): define endpoints FastAPI y delega en `repo_service`."""
from fastapi import APIRouter

from . import repo_service as _service
from .repo_service import (
    PR_STATUS,
    SEP,
    parse_remote,
    provider_of,
)

router = APIRouter(prefix="/api/repo", tags=["repo"])

router.get("/{project_id}")(_service.repo_status)
router.post("/{project_id}/fetch")(_service.repo_fetch)
router.get("/{project_id}/gitlab")(_service.repo_gitlab)
router.get("/{project_id}/github")(_service.repo_github)
router.get("/{project_id}/hosting")(_service.repo_hosting)

# Referencias a handlers del servicio
repo_status = _service.repo_status
repo_fetch = _service.repo_fetch
repo_gitlab = _service.repo_gitlab
repo_github = _service.repo_github
repo_hosting = _service.repo_hosting
