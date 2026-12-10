"""Conexiones con servidores git (GitLab y GitHub) y qué conexión usa cada proyecto.

- Conexión principal de cada proveedor: la de siempre (`gitlab_url`/`github_url` + `gitlab_token`/`github_token`).
- Conexiones adicionales: `settings.git_connections = [{"id", "provider", "name", "url"}]`; el token de cada una se
  guarda con services.secrets bajo la clave `conn_<id>_token` (llavero del sistema; nunca sale por la API).
- Cada proyecto tiene `repo_connection`: '' = automática (la conexión cuyo servidor coincide con el remoto del
  repositorio, `origin` primero) o el id de una conexión concreta (dos cuentas en el mismo servidor, alias SSH…).

Un token solo se envía al servidor de su propia conexión.

S2S-126: cada conexión tiene su ruta de salida (`settings.git_egress[<id>]`): «system» (como siempre), una red
concreta del equipo («interface») o un proxy HTTP («proxy», sin autenticación, Basic o Digest, opcionalmente alcanzado
por una red concreta). La contraseña del proxy va en el llavero (`conn_<id>_proxy_password`) y nunca sale por la API.
"""
import ipaddress
import re
import urllib.parse

from app.core import settings
from app.core import secrets

PROVIDERS = {
    "gitlab": {"name": "GitLab", "url_key": "gitlab_url", "token_key": "gitlab_token", "url_example": "https://gitlab.com"},
    "github": {"name": "GitHub", "url_key": "github_url", "token_key": "github_token", "url_example": "https://api.github.com"},
}


def host_of(provider: str, url: str) -> str:
    """Servidor git que sirve una conexión. GitHub: api.github.com → github.com; Enterprise https://ghe/api/v3 → ghe."""
    host = (urllib.parse.urlparse(url or "").hostname or "").lower()
    if provider == "github" and host == "api.github.com":
        return "github.com"
    return host


def _extras() -> list[dict]:
    raw = settings.load().get("git_connections") or []
    return [c for c in raw if isinstance(c, dict) and c.get("id") and c.get("provider") in PROVIDERS]


def _shape(c: dict, primary: bool) -> dict:
    meta = PROVIDERS[c["provider"]]
    url = (c.get("url") or "").rstrip("/")
    return {"id": c["id"], "provider": c["provider"], "name": c.get("name") or meta["name"], "url": url,
            "host": host_of(c["provider"], url), "primary": primary,
            "token_key": meta["token_key"] if primary else f"conn_{c['id']}_token"}


def all_connections() -> list[dict]:
    """Conexiones principales y adicionales, en ese orden por proveedor."""
    cfg, out = settings.load(), []
    for prov, meta in PROVIDERS.items():
        out.append(_shape({"id": prov, "provider": prov, "name": meta["name"], "url": cfg.get(meta["url_key"]) or ""}, True))
        out += [_shape(c, False) for c in _extras() if c["provider"] == prov]
    return out


def get(conn_id: str) -> dict | None:
    return next((c for c in all_connections() if c["id"] == conn_id), None)


def is_extra(conn_id: str) -> bool:
    return any(c["id"] == conn_id for c in _extras())


def token(conn: dict) -> str:
    return secrets.get(conn["token_key"])


def configured(conn: dict) -> bool:
    return bool(conn["url"] and token(conn))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "conexion"


def create(provider: str, name: str, url: str) -> dict:
    if provider not in PROVIDERS:
        raise ValueError(f"Proveedor desconocido: {provider}")
    taken = {c["id"] for c in all_connections()}
    base = f"{provider}-{_slug(host_of(provider, url) or name)}"
    cid, n = base, 2
    while cid in taken:
        cid, n = f"{base}-{n}", n + 1
    settings.update({"git_connections": [*_extras(), {"id": cid, "provider": provider, "name": name.strip(), "url": url.rstrip("/")}]})
    return get(cid)


def update(conn_id: str, **fields) -> dict:
    """Cambia nombre o dirección. En la principal, la dirección es la de siempre (gitlab_url / github_url)."""
    conn = get(conn_id)
    if conn is None:
        raise KeyError(conn_id)
    if conn["primary"]:
        if fields.get("url") is not None:
            settings.update({PROVIDERS[conn["provider"]]["url_key"]: fields["url"].rstrip("/")})
    else:
        items = _extras()
        for c in items:
            if c["id"] == conn_id:
                if fields.get("url") is not None:
                    c["url"] = fields["url"].rstrip("/")
                if fields.get("name"):
                    c["name"] = fields["name"].strip()
        settings.update({"git_connections": items})
    return get(conn_id)


def remove(conn_id: str) -> None:
    """Borra el token, la ruta de salida, la contraseña de su proxy y su certificado de confianza; una conexión adicional
    desaparece por completo (la principal solo se queda sin token)."""
    conn = get(conn_id)
    if conn is None:
        return
    secrets.put(conn["token_key"], "")
    clear_egress(conn_id)
    from app.modules.integrations import tls_trust  # tls_trust importa este módulo: aquí, no arriba

    tls_trust.forget(conn_id)
    if not conn["primary"]:
        settings.update({"git_connections": [c for c in _extras() if c["id"] != conn_id]})


def resolve(choice: str, remotes: list[dict]) -> tuple[dict | None, dict | None]:
    """(conexión, remoto) que usa un proyecto.

    - `choice` = id de una conexión: esa conexión, con el remoto de su servidor (o `origin` si ninguno coincide,
      p. ej. con un alias SSH).
    - `choice` vacío (automática): la primera conexión configurada cuyo servidor coincide con un remoto (`origin` primero).
    """
    if choice:
        conn = get(choice)
        if conn is None:
            return None, None
        remote = next((r for r in remotes if r.get("host") == conn["host"]), None) or (remotes[0] if remotes else None)
        return conn, remote
    conns = [c for c in all_connections() if c["host"] and configured(c)]
    for r in remotes:
        for c in conns:
            if r.get("host") and r["host"].lower() == c["host"]:
                return c, r
    return None, None


def guess_provider(remotes: list[dict]) -> str | None:
    """Proveedor probable cuando ninguna conexión coincide (para orientar el mensaje)."""
    for r in remotes:
        h = (r.get("host") or "").lower()
        if h == "github.com" or "github" in h:
            return "github"
        if "gitlab" in h:
            return "gitlab"
    return None


# ── S2S-126: ruta de salida por conexión ────────────────────────────────────────────────────────────────────────

EGRESS_MODES = ("system", "interface", "proxy")
PROXY_AUTH = ("none", "basic", "digest", "ntlm")  # ntlm: S2S-127, solo NTLMv2
_HOST = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
_IFACE = re.compile(r"^[^\x00-\x1f\x7f]{1,128}$")


class EgressInvalid(ValueError):
    """Ruta de salida no válida: `field` es el campo del formulario (mode, interface, proxy.host…)."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


def proxy_password_key(conn_id: str) -> str:
    return f"conn_{conn_id}_proxy_password"


def egress(conn_id: str) -> dict:
    """Ruta de salida guardada, normalizada. Sin configuración: {"mode": "system"} (como hasta ahora)."""
    raw = (settings.load().get("git_egress") or {}).get(conn_id)
    if not isinstance(raw, dict) or raw.get("mode") not in EGRESS_MODES or raw.get("mode") == "system":
        return {"mode": "system"}
    if raw["mode"] == "interface":
        out = {"mode": "interface", "interface": str(raw.get("interface") or "")}
        if raw.get("server_ip"):  # S2S-135: IP fija del servidor (la VPN bloquea el DNS fuera de su túnel)
            out["server_ip"] = str(raw["server_ip"])
        return out
    p = raw.get("proxy") if isinstance(raw.get("proxy"), dict) else {}
    return {"mode": "proxy", "proxy": {"host": str(p.get("host") or ""), "port": int(p.get("port") or 0),
                                       "auth": p.get("auth") if p.get("auth") in PROXY_AUTH else "none",
                                       "user": str(p.get("user") or ""),
                                       "via_interface": str(p.get("via_interface") or "")}}


def egress_public(conn_id: str) -> dict:
    """La ruta para la API y el panel: sin la contraseña, solo si hay una guardada."""
    e = egress(conn_id)
    if e["mode"] == "proxy":
        e["proxy"]["has_password"] = bool(secrets.get(proxy_password_key(conn_id)))
    return e


def proxy_password(conn_id: str) -> str:
    return secrets.get(proxy_password_key(conn_id))


def _valid_host(host: str) -> bool:
    h = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        return bool(_HOST.match(host))


def _check_server_ip(value: object) -> str:
    """S2S-135: IP fija del servidor, opcional. Solo una IP literal: el nombre sigue siendo el de la conexión (TLS)."""
    v = str(value or "").strip()
    if not v:
        return ""
    try:
        return str(ipaddress.ip_address(v[1:-1] if v.startswith("[") and v.endswith("]") else v))
    except ValueError:
        raise EgressInvalid("server_ip", "Escribe solo una IP (por ejemplo 10.50.0.204), sin nombre ni puerto") from None


def _check_interface(value: str, field: str, known: set[str] | None) -> str:
    v = (value or "").strip()
    if not v or not _IFACE.match(v):
        raise EgressInvalid(field, "Elige una red del equipo")
    if known is not None and v not in known:
        raise EgressInvalid(field, f"La red «{v}» no está en este equipo (¿VPN desconectada?)")
    return v


def validate_egress(conn_id: str, data: dict, password: str | None, known_interfaces: set[str] | None) -> dict:
    """Normaliza y valida la ruta que llega del panel. `password` None = conservar la guardada.
    `known_interfaces` None = no comprobar que la red exista (pruebas)."""
    if not isinstance(data, dict):
        raise EgressInvalid("mode", "Ruta de salida no válida")
    mode = data.get("mode") or "system"
    if mode not in EGRESS_MODES:
        raise EgressInvalid("mode", f"Modo de salida desconocido: {mode}")
    if mode == "system":
        return {"mode": "system"}
    if mode == "interface":
        out = {"mode": "interface", "interface": _check_interface(data.get("interface", ""), "interface", known_interfaces)}
        server_ip = _check_server_ip(data.get("server_ip"))
        if server_ip:
            out["server_ip"] = server_ip
        return out
    p = data.get("proxy") if isinstance(data.get("proxy"), dict) else {}
    host = str(p.get("host") or "").strip()
    if not host or "://" in host or "/" in host or "@" in host or not _valid_host(host):
        raise EgressInvalid("proxy.host", "Escribe solo el nombre o la IP del proxy, sin http://, ruta ni usuario")
    try:
        port = int(p.get("port"))
    except (TypeError, ValueError):
        port = 0
    if not 1 <= port <= 65535:
        raise EgressInvalid("proxy.port", "El puerto del proxy va de 1 a 65535")
    auth = p.get("auth") or "none"
    if auth not in PROXY_AUTH:
        raise EgressInvalid("proxy.auth", f"Autenticación desconocida: {auth}")
    user = str(p.get("user") or "").strip() if auth != "none" else ""
    if auth != "none":
        if not user or len(user) > 256 or any(ord(ch) < 32 for ch in user) or (auth == "basic" and ":" in user):
            raise EgressInvalid("proxy.user", "Escribe el usuario del proxy" + (" (sin «:»)" if ":" in user else ""))
        if auth == "ntlm" and (user.endswith("\\") or user.startswith("@") or user.endswith("@")):
            raise EgressInvalid("proxy.user", "Escribe el usuario como DOMINIO\\usuario o usuario@dominio")
        if not (password or (password is None and proxy_password(conn_id))):
            raise EgressInvalid("proxy.password", "Escribe la contraseña del proxy")
        if password is not None and any(ord(ch) < 32 for ch in password):
            raise EgressInvalid("proxy.password", "La contraseña del proxy tiene caracteres no válidos")
    via = str(p.get("via_interface") or "").strip()
    if via:
        via = _check_interface(via, "proxy.via_interface", known_interfaces)
    return {"mode": "proxy", "proxy": {"host": host, "port": port, "auth": auth, "user": user, "via_interface": via}}


def set_egress(conn_id: str, data: dict, password: str | None = None,
               known_interfaces: set[str] | None = None) -> dict:
    """Valida y guarda la ruta; no cambia nada si no es válida. La contraseña: None = conservar, otra = sustituir; se
    borra si el proxy deja de pedir autenticación o la ruta deja de ser un proxy."""
    if get(conn_id) is None:
        raise KeyError(conn_id)
    clean = validate_egress(conn_id, data, password, known_interfaces)
    routes = dict(settings.load().get("git_egress") or {})
    if clean["mode"] == "system":
        routes.pop(conn_id, None)
    else:
        routes[conn_id] = clean
    settings.update({"git_egress": routes})
    if clean["mode"] != "proxy" or clean["proxy"]["auth"] == "none":
        secrets.put(proxy_password_key(conn_id), "")
    elif password is not None:
        secrets.put(proxy_password_key(conn_id), password)
    _sync_route_service()
    return egress_public(conn_id)


def _sync_route_service() -> None:
    """S2S-134: el servicio de rutas propias de macOS sigue las redes que usan ahora las conexiones."""
    from app.modules.integrations import egress_routes  # importa este módulo: aquí, no arriba

    egress_routes.sync_wanted()


def clear_egress(conn_id: str) -> None:
    routes = dict(settings.load().get("git_egress") or {})
    if routes.pop(conn_id, None) is not None:
        settings.update({"git_egress": routes})
        _sync_route_service()
    secrets.put(proxy_password_key(conn_id), "")
