"""Bus de eventos en memoria para Server-Sent Events (actualización en vivo de la web)."""
import asyncio
import json
from contextvars import ContextVar
from typing import Any

from ..db import now

_subscribers: set[asyncio.Queue] = set()
_loop: asyncio.AbstractEventLoop | None = None


def bind_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _loop
    _loop = loop


def publish(event: str, payload: dict[str, Any] | None = None) -> None:
    """Se puede llamar desde endpoints síncronos (hilo del threadpool) o asíncronos."""
    message = json.dumps({"event": event, "at": now(), "payload": payload or {}}, ensure_ascii=False)
    for q in list(_subscribers):
        if _loop is None:
            continue
        try:
            _loop.call_soon_threadsafe(q.put_nowait, message)
        except (RuntimeError, asyncio.QueueFull):
            pass


# Quién hace la petición en curso (cabeceras X-Orchestrator-Client / X-Orchestrator-Agent). Lo fija
# LocalOnlyMiddleware en cada petición HTTP y run_stdio en el servidor MCP por stdio.
_caller: ContextVar[tuple[str, str]] = ContextVar("orch_caller", default=("", ""))
PANEL_CLIENT = "mission-control"
AGENT_CLIENTS = {"orch-cli", "mcp"}


def set_caller(client: str | None, agent: str | None):
    return _caller.set(((client or "").strip(), (agent or "").strip()))


def reset_caller(token) -> None:
    _caller.reset(token)


def calling_agent() -> str:
    """Nombre del agente que hace la petición en curso, o "" si la hace el panel u otro cliente que no es un agente."""
    client, agent = _caller.get()
    if client == PANEL_CLIENT:
        return ""
    if agent:
        return agent
    return client if client in AGENT_CLIENTS else ""


def publish_agent_activity(payload: dict[str, Any]) -> bool:
    """Publica `graph.activity` solo si quien llama es un agente (S2S-089).

    La Red Neuronal anima las conexiones de cada evento `graph.activity`: si el panel consulta el contexto, lee una
    regla o prueba un endpoint, no hay ningún agente usando esas conexiones y no se publica nada.
    """
    agent = calling_agent()
    if not agent:
        return False
    publish("graph.activity", {**payload, "agent": agent})
    return True


def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=500)
    _subscribers.add(q)
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subscribers.discard(q)


def has_subscribers() -> bool:
    return bool(_subscribers)
