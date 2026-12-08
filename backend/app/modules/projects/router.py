"""Capa HTTP (projects): define endpoints FastAPI y delega en `service`."""
from fastapi import APIRouter

from . import members_service as _members
from . import service as _service
from .service import (
    BootstrapIn,
    ProjectIconIn,
    find_project_icon,
    find_project_report_icon,
    get_project_or_404,
    slugify,
)

from app.modules.tasks import git_guard as _git_guard  # S2S-108

router = APIRouter(prefix="/api/projects", tags=["projects"])

router.get("")(_service.list_projects)
router.get("/methodologies")(_service.list_methodologies)
router.get("/roles")(_members.list_role_profiles)
router.get("/users")(_members.list_users)
router.post("/users", status_code=201)(_members.create_user)
router.post("", status_code=201)(_service.create_project)
router.get("/{project_id}/icon")(_service.get_project_icon)
router.get("/{project_id}/report-icon")(_service.get_project_report_icon)
router.get("/{project_id}/images")(_service.list_project_images)
router.get("/{project_id}/image")(_service.get_project_image)
router.put("/{project_id}/icon")(_service.set_project_icon)
router.delete("/{project_id}/icon")(_service.reset_project_icon)
router.put("/{project_id}/report-icon")(_service.set_project_report_icon)
router.delete("/{project_id}/report-icon")(_service.reset_project_report_icon)
router.get("/{project_id}/members")(_members.list_project_members)
router.put("/{project_id}/members")(_members.upsert_project_member)
router.get("/{project_id}/profile")(_members.get_active_project_profile)
router.get("/{project_id}/git-guard")(_git_guard.get_git_guard)
router.put("/{project_id}/git-guard")(_git_guard.set_git_guard)
router.get("/{project_id}")(_service.get_project)
router.patch("/{project_id}")(_service.update_project)
router.delete("/{project_id}")(_service.delete_project)
router.post("/{project_id}/bootstrap")(_service.bootstrap_project)

# Referencias a handlers del servicio
list_projects = _service.list_projects
create_project = _service.create_project
get_project_icon = _service.get_project_icon
get_project_report_icon = _service.get_project_report_icon
list_project_images = _service.list_project_images
get_project_image = _service.get_project_image
set_project_icon = _service.set_project_icon
reset_project_icon = _service.reset_project_icon
set_project_report_icon = _service.set_project_report_icon
reset_project_report_icon = _service.reset_project_report_icon
get_project = _service.get_project
update_project = _service.update_project
delete_project = _service.delete_project
bootstrap_project = _service.bootstrap_project
