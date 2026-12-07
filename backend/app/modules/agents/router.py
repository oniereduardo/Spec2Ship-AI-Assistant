"""Capa HTTP (agents): define endpoints FastAPI y delega en `service`."""
from fastapi import APIRouter

from . import service as _service
from .service import (
    AgentConfig,
    AgentConfigPatch,
    AgentPatch,
    AgentProfileIn,
    DELIVERY_FILES,
    HookIn,
    InstructionsIn,
    MessageEditIn,
    MessageIn,
    ReadIn,
    USER,
    configured,
    create_message,
    known_names,
    touch,
)

router = APIRouter(prefix="/api", tags=["agents"])

router.get("/agents")(_service.list_agents)
router.get("/agents/profiles")(_service.list_agent_profiles)
router.post("/agents/profiles", status_code=201)(_service.create_agent_profile)
router.delete("/agents/profiles/{profile_id}")(_service.delete_agent_profile)
router.get("/agents/config")(_service.get_agents_config)
router.post("/agents/config", status_code=201)(_service.add_agent)
router.put("/agents/config/{name}")(_service.edit_agent)
router.delete("/agents/config/{name}")(_service.remove_agent)
router.get("/agents/roles")(_service.list_agent_roles)
router.post("/agents/roles", status_code=201)(_service.create_agent_role)
router.put("/agents/roles/{role_id}")(_service.edit_agent_role)
router.delete("/agents/roles/{role_id}")(_service.remove_agent_role)
router.get("/agents/config/{name}/hook")(_service.preview_hook)
router.post("/agents/config/{name}/hook")(_service.apply_hook)
router.get("/agents/config/{name}/instructions")(_service.preview_instructions)
router.post("/agents/config/{name}/instructions")(_service.apply_instructions)
router.patch("/agents/{name}")(_service.patch_agent)
router.post("/messages", status_code=201)(_service.post_message)
router.patch("/messages/{message_id}")(_service.edit_message)
router.delete("/messages/{message_id}")(_service.delete_message)
router.get("/inbox")(_service.inbox)
router.get("/messages")(_service.conversation)
router.post("/inbox/read")(_service.mark_read)

# Referencias a handlers del servicio
list_agents = _service.list_agents
list_agent_profiles = _service.list_agent_profiles
create_agent_profile = _service.create_agent_profile
delete_agent_profile = _service.delete_agent_profile
get_agents_config = _service.get_agents_config
add_agent = _service.add_agent
edit_agent = _service.edit_agent
remove_agent = _service.remove_agent
list_agent_roles = _service.list_agent_roles
create_agent_role = _service.create_agent_role
edit_agent_role = _service.edit_agent_role
remove_agent_role = _service.remove_agent_role
preview_hook = _service.preview_hook
apply_hook = _service.apply_hook
preview_instructions = _service.preview_instructions
apply_instructions = _service.apply_instructions
patch_agent = _service.patch_agent
post_message = _service.post_message
edit_message = _service.edit_message
delete_message = _service.delete_message
inbox = _service.inbox
conversation = _service.conversation
mark_read = _service.mark_read
