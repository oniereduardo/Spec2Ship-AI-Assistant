"""Bus de eventos en memoria para Server-Sent Events (actualización en vivo de la web)."""
import asyncio
import json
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


def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=500)
    _subscribers.add(q)
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subscribers.discard(q)


def has_subscribers() -> bool:
    return bool(_subscribers)
