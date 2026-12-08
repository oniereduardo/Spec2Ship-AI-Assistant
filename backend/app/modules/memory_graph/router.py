"""Capa HTTP (memory_graph): define endpoints FastAPI y delega en `service`."""
from fastapi import APIRouter

from . import ingest as _ingest
from . import mcp_server as _mcp
from . import service as _service
from . import task_context as _task_context

router = APIRouter(prefix="/api/graph", tags=["graph"])
topology_router = APIRouter(prefix="/api/memory-graph", tags=["graph"])

router.get("")(_service.get_graph)
router.get("/topology")(_service.get_topology)
topology_router.get("/topology")(_service.get_topology)
router.get("/context")(_service.get_context)
router.get("/task-context")(_task_context.get_task_context)
router.get("/task-context/delivered")(_task_context.task_context_delivered)  # S2S-099
router.get("/hybrid-search")(_service.get_hybrid_search)
router.get("/neighbors/{project_id}")(_mcp.get_ecosystem_neighbors)
router.get("/contracts/{canonical_key:path}")(_mcp.inspect_contract)
router.get("/node-content/{node_id:path}")(_mcp.read_memory_node)
router.get("/compatibility/{project_id}")(_mcp.check_integration_compatibility)
router.post("/sync")(_service.sync_graph)
router.post("/ingest")(_ingest.ingest_contracts)
router.post("/webhooks/push")(_ingest.webhook_push)
router.post("/nodes", status_code=201)(_service.upsert_node)
router.patch("/nodes/{node_id:path}")(_service.patch_node)
router.delete("/nodes/{node_id:path}")(_service.delete_node)
router.post("/edges", status_code=201)(_service.upsert_edge)
router.delete("/edges/{edge_id}")(_service.delete_edge)

# Referencias a handlers del servicio
get_graph = _service.get_graph
get_context = _service.get_context
sync_graph = _service.sync_graph
upsert_node = _service.upsert_node
patch_node = _service.patch_node
delete_node = _service.delete_node
upsert_edge = _service.upsert_edge
delete_edge = _service.delete_edge
