"""Conexiones con servidores git (GitLab y GitHub) y qué conexión usa cada proyecto.

- Conexión principal de cada proveedor: la de siempre (`gitlab_url`/`github_url` + `gitlab_token`/`github_token`).
- Conexiones adicionales: `settings.git_connections = [{"id", "provider", "name", "url"}]`; el token de cada una se
  guarda con services.secrets bajo la clave `conn_<id>_token` (llavero del sistema; nunca sale por la API).
- Cada proyecto tiene `repo_connection`: '' = automática (la conexión cuyo servidor coincide con el remoto del
  repositorio, `origin` primero) o el id de una conexión concreta (dos cuentas en el mismo servidor, alias SSH…).

Un token solo se envía al servidor de su propia conexión.
"""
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
    """Borra el token; una conexión adicional desaparece por completo (la principal solo se queda sin token)."""
    conn = get(conn_id)
    if conn is None:
        return
    secrets.put(conn["token_key"], "")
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
