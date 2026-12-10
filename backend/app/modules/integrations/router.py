"""Capa HTTP (integrations): define endpoints FastAPI y delega en `service`."""
from fastapi import APIRouter

from . import service as _service
from .service import (
    CATALOG,
    ConnectionIn,
    GIT_OPT_DEFAULTS,
    ImportBatchIn,
    ImportItemIn,
    IntegrationIn,
    PublishIn,
    UA,
    basecamp_credentials,
)

router = APIRouter(prefix="/api/integrations", tags=["integrations"])

router.get("")(_service.list_integrations)
router.get("/network/interfaces")(_service.list_network_interfaces)
router.get("/network/routes")(_service.network_routes)
router.post("/network/routes")(_service.allow_network_route)
router.delete("/network/routes")(_service.remove_network_routes)
router.put("/{iid}")(_service.save_integration)
router.post("", status_code=201)(_service.add_connection)
router.delete("/{iid}")(_service.remove_integration)
router.post("/{iid}/test")(_service.test_integration)
router.post("/{iid}/egress/test")(_service.test_egress)
router.post("/{iid}/tls/trust")(_service.trust_tls)
router.post("/{iid}/tls/import")(_service.import_tls)
router.delete("/{iid}/tls/trust")(_service.untrust_tls)
router.get("/{iid}/items")(_service.list_provider_items)
router.post("/{iid}/import", status_code=201)(_service.import_provider_items)
router.post("/{iid}/publish")(_service.publish_to_provider)

# Referencias a handlers del servicio
list_integrations = _service.list_integrations
save_integration = _service.save_integration
add_connection = _service.add_connection
remove_integration = _service.remove_integration
test_integration = _service.test_integration
test_egress = _service.test_egress
trust_tls = _service.trust_tls
import_tls = _service.import_tls
untrust_tls = _service.untrust_tls
list_network_interfaces = _service.list_network_interfaces
list_provider_items = _service.list_provider_items
import_provider_items = _service.import_provider_items
publish_to_provider = _service.publish_to_provider
