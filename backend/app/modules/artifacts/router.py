"""Capa HTTP (artifacts): define endpoints FastAPI y delega en `service`."""
from fastapi import APIRouter

from . import service as _service
from .service import (
    ArtifactIn,
    ArtifactUpdate,
    DOWNLOADS,
    EXAMPLES,
    ExportIn,
    FRONT,
    GENERAL,
    GENERAL_DIR,
    MEDIA_EXTS,
    NAME_RE,
    media_dir,
    project_prefix,
    slug,
    upsert,
)

router = APIRouter(prefix="/api/artifacts", tags=["artifacts"])

router.post("/seed-examples")(_service.seed_examples)
router.delete("/seed-examples")(_service.remove_examples)
router.get("")(_service.list_artifacts)
router.get("/{project_id}/media/{media_path:path}")(_service.read_artifact_media)
router.get("/{project_id}/{name}")(_service.read_artifact)
router.post("", status_code=201)(_service.create_artifact)
router.put("/{project_id}/{name}")(_service.update_artifact)
router.delete("/{project_id}/{name}")(_service.delete_artifact)
router.post("/{project_id}/{name}/export")(_service.export_artifact)
router.post("/reveal")(_service.reveal)

# Referencias a handlers del servicio
seed_examples = _service.seed_examples
remove_examples = _service.remove_examples
list_artifacts = _service.list_artifacts
read_artifact_media = _service.read_artifact_media
read_artifact = _service.read_artifact
create_artifact = _service.create_artifact
update_artifact = _service.update_artifact
delete_artifact = _service.delete_artifact
export_artifact = _service.export_artifact
reveal = _service.reveal
