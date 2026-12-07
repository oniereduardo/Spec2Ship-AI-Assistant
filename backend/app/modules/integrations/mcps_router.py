"""Capa HTTP (integrations): define endpoints FastAPI y delega en `mcps_service`."""
from fastapi import APIRouter

from . import mcps_service as _service
from .mcps_service import (
    BootstrapMemoryMcpIn,
    ImportAgentMcpsIn,
    InstallAgentMcpIn,
    MCP_INIT,
    McpEdit,
    McpNew,
    RUN_LOG,
    SECRET_KEY,
    probe_http,
    probe_stdio,
    redact,
    run_external,
)

router = APIRouter(prefix="/api/mcps", tags=["mcps"])

router.get("")(_service.list_mcps)
router.get("/agent-sources")(_service.list_agent_mcp_sources)
router.post("/import-from-agent", status_code=201)(_service.import_mcps_from_agent)
router.post("/bootstrap-memory-graph")(_service.ensure_memory_graph_mcp)
router.get("/{mcp_id}")(_service.get_mcp)
router.patch("/{mcp_id}")(_service.toggle_mcp)
router.put("/{mcp_id}")(_service.edit_mcp)
router.post("", status_code=201)(_service.create_mcp)
router.delete("/{mcp_id}")(_service.delete_mcp)
router.post("/{mcp_id}/run")(_service.run_mcp)
router.post("/{mcp_id}/install-agent")(_service.install_mcp_to_agent)
router.delete("/{mcp_id}/install-agent/{agent}")(_service.uninstall_mcp_from_agent)

# Referencias a handlers del servicio
list_mcps = _service.list_mcps
list_agent_mcp_sources = _service.list_agent_mcp_sources
import_mcps_from_agent = _service.import_mcps_from_agent
ensure_memory_graph_mcp = _service.ensure_memory_graph_mcp
install_mcp_to_agent = _service.install_mcp_to_agent
uninstall_mcp_from_agent = _service.uninstall_mcp_from_agent
get_mcp = _service.get_mcp
toggle_mcp = _service.toggle_mcp
edit_mcp = _service.edit_mcp
create_mcp = _service.create_mcp
delete_mcp = _service.delete_mcp
run_mcp = _service.run_mcp
