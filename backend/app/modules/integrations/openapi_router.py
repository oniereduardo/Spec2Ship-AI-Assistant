"""Capa HTTP (integrations): define endpoints FastAPI y delega en `openapi_service`."""
from fastapi import APIRouter

from . import openapi_service as _service
from .openapi_service import (
    ApplyIn,
    Auth,
    OpenApiIn,
    Plan,
    PreviewIn,
    Scan,
    Source,
    SubtaskTmpl,
    Wso2,
    public,
)

router = APIRouter(prefix="/api/openapi", tags=["openapi"])

router.post("", status_code=201)(_service.create)
router.get("/{cid}")(_service.get)
router.put("/{cid}")(_service.update)
router.post("/{cid}/preview")(_service.preview)
router.post("/{cid}/apply")(_service.apply)

# Referencias a handlers del servicio
create = _service.create
get = _service.get
update = _service.update
preview = _service.preview
apply = _service.apply
