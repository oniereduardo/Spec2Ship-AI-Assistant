"""Protección de la API local: el panel puede lanzar comandos en la máquina.

- Host y Origin deben ser locales (evita DNS rebinding y peticiones desde otras webs).
- Las peticiones que modifican o ejecutan (POST/PUT/PATCH/DELETE) exigen la cabecera
  X-Orchestrator-Client (fuerza un preflight CORS que otras webs no superan) y el token
  Bearer de config.json, o la cookie de un navegador emparejado (services/panel_session.py). Las lecturas GET
  siguen abiertas para curl. Pedir y canjear el código de emparejamiento no exige token: un navegador nuevo no lo
  tiene una vez que hay sesiones (GET /api/settings deja de darlo).
"""
import re
import secrets

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from . import settings
from .events import publish

LOCAL = re.compile(r"^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")
LOCAL_ORIGIN = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")
SAFE = {"GET", "HEAD", "OPTIONS"}
OPEN_PATHS = {"/api/health"}
PAIRING_PATHS = {"/api/panel/pair/start", "/api/panel/pair/complete"}


def _deny(status: int, detail: str, request=None) -> JSONResponse:
    from ..shared.errors_i18n import localize
    return JSONResponse({"detail": localize(detail, request.headers) if request is not None else detail}, status_code=status)


class LocalOnlyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        from .events import reset_caller, set_caller
        caller = set_caller(request.headers.get("x-orchestrator-client"), request.headers.get("x-orchestrator-agent"))
        try:
            return await self._dispatch(request, call_next)
        finally:
            reset_caller(caller)

    async def _dispatch(self, request, call_next):
        host = request.headers.get("host", "")
        if host and not LOCAL.match(host):
            return _deny(403, f"Host no local rechazado: {host}", request)
        origin = request.headers.get("origin")
        if origin and origin != "null" and not LOCAL_ORIGIN.match(origin):
            return _deny(403, f"Origen no permitido: {origin}", request)
        if request.method not in SAFE and request.url.path.startswith("/api/") and request.url.path not in OPEN_PATHS:
            from . import panel_session  # import diferido: config antes que el servicio
            auth = request.headers.get("authorization", "")
            token = settings.load()["token"]
            bearer_ok = secrets.compare_digest(auth, f"Bearer {token}")
            # La cabecera propia frena peticiones de otras webs; en el endpoint MCP, con el token válido (que una web no
            # puede conocer) no hace falta: hay clientes MCP que no envían cabeceras personalizadas en todas las peticiones
            mcp_ok = bearer_ok and request.url.path.rstrip("/") == "/api/mcp"
            if not request.headers.get("x-orchestrator-client") and not mcp_ok:
                return _deny(403, "Falta la cabecera X-Orchestrator-Client", request)
            if (request.url.path not in PAIRING_PATHS and not panel_session.valid(request.cookies.get(panel_session.COOKIE))
                    and not bearer_ok):
                return _deny(401, "Token inválido o ausente (Authorization: Bearer …). Ver ~/.ai-orchestrator/config.json", request)
        agent = request.headers.get("x-orchestrator-agent")
        if agent:
            first = agent not in settings.agents_seen
            settings.seen(agent)
            from app.modules.agents.router import touch  # import diferido: evita ciclo al arrancar
            touch(agent)
            if first:
                publish("agent.seen", {"agent": agent})
        return await call_next(request)
