"""Interfaz común de proveedores plug-and-play (Jira, Linear, Bitbucket, Slack).

Cada proveedor declara sus capacidades (`git`, `issues`, `publish`, `notify`), sus campos de
configuración y secretos (guardados en `services.secrets`), y ofrece métodos uniformes:
  - `test()` -> (ok: bool, detail: str)
  - `fetch_items(query, limit)` -> list[dict]   (solo proveedores con capacidad `issues`)
  - `publish_item(title, body, target)` -> dict (solo proveedores con capacidad `publish`)
"""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from app.core import settings
from app.core import secrets

UA = "Spec2Ship Project Assistant (local)"

PROVIDER_SPECS: dict[str, dict[str, Any]] = {
    "jira": {
        "name": "Jira",
        "desc": "Incidencias, sprints y planificación desde Jira",
        "capabilities": ["issues", "publish"],
        "url_example": "https://tu-equipo.atlassian.net",
        "fields": ["url", "email", "token", "project_key"],
        "secrets": {"token": "jira_token"},
    },
    "linear": {
        "name": "Linear",
        "desc": "Ciclos e incidencias de producto en Linear",
        "capabilities": ["issues", "publish"],
        "url_example": "https://api.linear.app/graphql",
        "fields": ["token", "team_id"],
        "secrets": {"token": "linear_token"},
    },
    "bitbucket": {
        "name": "Bitbucket",
        "desc": "Repositorios y pull requests en Bitbucket",
        "capabilities": ["git"],
        "url_example": "https://api.bitbucket.org/2.0",
        "fields": ["url", "email", "token"],
        "secrets": {"token": "bitbucket_token"},
    },
    "slack": {
        "name": "Slack",
        "desc": "Avisos y publicación de resúmenes vía Incoming Webhook",
        "capabilities": ["notify", "publish"],
        "url_example": "https://hooks.slack.com/services/...",
        "fields": ["token"],
        "secrets": {"token": "slack_webhook_url"},
    },
}


def _http_json(url: str, headers: dict[str, str], payload: dict | None = None, method: str | None = None) -> Any:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    hdrs = {"User-Agent": UA, **headers}
    if data is not None:
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method or ("POST" if data is not None else "GET"))
    with urllib.request.urlopen(req, timeout=10) as r:
        raw = r.read().decode("utf-8", errors="replace").strip()
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"raw": raw}


def _basic_auth(user: str, token: str) -> str:
    raw = base64.b64encode(f"{user}:{token}".encode("utf-8")).decode("ascii")
    return f"Basic {raw}"


def provider_cfg(iid: str) -> dict[str, Any]:
    return dict(settings.load().get(iid) or {})


def is_configured(iid: str) -> bool:
    spec = PROVIDER_SPECS.get(iid)
    if not spec:
        return False
    cfg = provider_cfg(iid)
    has_secrets = all(bool(secrets.get(k)) for k in spec["secrets"].values())
    if not has_secrets:
        return False
    if iid == "jira":
        return bool(cfg.get("url")) and bool(cfg.get("email"))
    if iid == "bitbucket":
        return bool(cfg.get("url")) and bool(cfg.get("email"))
    return True


def test_provider(iid: str) -> tuple[bool, str]:
    cfg = provider_cfg(iid)
    try:
        if iid == "jira":
            url = cfg.get("url", "").rstrip("/")
            hdrs = {"Authorization": _basic_auth(cfg.get("email", ""), secrets.get("jira_token")), "Accept": "application/json"}
            me = _http_json(f"{url}/rest/api/3/myself", hdrs)
            return True, f"Conectado como {me.get('displayName') or me.get('emailAddress') or 'Jira'}"
        if iid == "linear":
            hdrs = {"Authorization": secrets.get("linear_token")}
            res = _http_json("https://api.linear.app/graphql", hdrs, {"query": "{ viewer { id name email } }"})
            viewer = (res.get("data") or {}).get("viewer") or {}
            if not viewer:
                return False, "Linear no devolvió un usuario válido"
            return True, f"Conectado como {viewer.get('name') or viewer.get('email')}"
        if iid == "bitbucket":
            url = (cfg.get("url") or "https://api.bitbucket.org/2.0").rstrip("/")
            hdrs = {"Authorization": _basic_auth(cfg.get("email", ""), secrets.get("bitbucket_token"))}
            me = _http_json(f"{url}/user", hdrs)
            return True, f"Conectado como {me.get('display_name') or me.get('username')}"
        if iid == "slack":
            hook = secrets.get("slack_webhook_url")
            if not hook.startswith("https://"):
                return False, "La URL del webhook debe empezar por https://"
            _http_json(hook, {}, {"text": "Spec2Ship: prueba de conexión exitosa."})
            return True, "Webhook de Slack verificado"
    except urllib.error.HTTPError as e:
        return False, {
            401: "Credenciales no válidas o caducadas",
            403: "Permisos insuficientes para esta operación",
            404: "No se encontró el servidor o recurso indicado",
        }.get(e.code, f"El servicio respondió {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as e:
        return False, f"No se pudo conectar con {PROVIDER_SPECS[iid]['name']}: {e}"
    return False, "Proveedor desconocido"


def fetch_items(iid: str, query: str = "", limit: int = 20) -> list[dict[str, Any]]:
    cfg = provider_cfg(iid)
    limit = max(1, min(limit, 50))
    if iid == "jira":
        url = cfg.get("url", "").rstrip("/")
        hdrs = {"Authorization": _basic_auth(cfg.get("email", ""), secrets.get("jira_token")), "Accept": "application/json"}
        jql = query.strip()
        if not jql:
            pk = cfg.get("project_key", "").strip()
            jql = f"project = {pk} ORDER BY updated DESC" if pk else "ORDER BY updated DESC"
        qs = urllib.parse.urlencode({"jql": jql, "maxResults": limit, "fields": "summary,description,status,priority,labels"})
        res = _http_json(f"{url}/rest/api/3/search/jql?{qs}", hdrs)
        items = []
        for issue in res.get("issues") or []:
            f = issue.get("fields") or {}
            key = issue.get("key", "")
            prio_raw = ((f.get("priority") or {}).get("name") or "").lower()
            prio = "critical" if "highest" in prio_raw or "crit" in prio_raw else (
                "high" if "high" in prio_raw else ("low" if "low" in prio_raw else "medium")
            )
            desc = f.get("description")
            if isinstance(desc, dict):
                # Atlassian Document Format (ADF) -> plain text extraction
                parts = []
                for blk in desc.get("content") or []:
                    for node in blk.get("content") or []:
                        if node.get("text"):
                            parts.append(node["text"])
                desc = "\n".join(parts)
            items.append({
                "external_id": key,
                "title": f.get("summary") or key,
                "description": str(desc or ""),
                "status": (f.get("status") or {}).get("name") or "",
                "priority": prio,
                "labels": list(f.get("labels") or []),
                "url": f"{url}/browse/{key}" if key else "",
            })
        return items

    if iid == "linear":
        hdrs = {"Authorization": secrets.get("linear_token")}
        gql = {
            "query": """query($first: Int!) {
              issues(first: $first) {
                nodes { id identifier title description priority url state { name } labels { nodes { name } } }
              }
            }""",
            "variables": {"first": limit},
        }
        res = _http_json("https://api.linear.app/graphql", hdrs, gql)
        nodes = (((res.get("data") or {}).get("issues") or {}).get("nodes")) or []
        prio_map = {1: "critical", 2: "high", 3: "medium", 4: "low"}
        return [
            {
                "external_id": n.get("identifier") or n.get("id", ""),
                "title": n.get("title") or "",
                "description": n.get("description") or "",
                "status": (n.get("state") or {}).get("name") or "",
                "priority": prio_map.get(n.get("priority"), "medium"),
                "labels": [lb.get("name") for lb in ((n.get("labels") or {}).get("nodes") or []) if lb.get("name")],
                "url": n.get("url") or "",
            }
            for n in nodes
        ]

    raise ValueError(f"El proveedor «{iid}» no soporta importar elementos")


def publish_item(iid: str, title: str, body: str = "", target: str = "") -> dict[str, Any]:
    cfg = provider_cfg(iid)
    if iid == "jira":
        url = cfg.get("url", "").rstrip("/")
        project_key = (target or cfg.get("project_key") or "").strip()
        if not project_key:
            raise ValueError("Indica una clave de proyecto Jira (project_key) para publicar")
        hdrs = {"Authorization": _basic_auth(cfg.get("email", ""), secrets.get("jira_token")), "Accept": "application/json"}
        adf = {
            "type": "doc",
            "version": 1,
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": (body or title)[:2000]}]}],
        }
        payload = {
            "fields": {
                "project": {"key": project_key},
                "summary": title[:250],
                "description": adf,
                "issuetype": {"name": "Task"},
            }
        }
        res = _http_json(f"{url}/rest/api/3/issue", hdrs, payload)
        key = res.get("key", "")
        return {"provider": "jira", "id": key, "url": f"{url}/browse/{key}" if key else ""}

    if iid == "linear":
        team_id = (target or cfg.get("team_id") or "").strip()
        if not team_id:
            raise ValueError("Indica un Team ID de Linear para publicar")
        hdrs = {"Authorization": secrets.get("linear_token")}
        gql = {
            "query": """mutation($teamId: String!, $title: String!, $desc: String) {
              issueCreate(input: { teamId: $teamId, title: $title, description: $desc }) {
                success issue { id identifier url }
              }
            }""",
            "variables": {"teamId": team_id, "title": title[:250], "desc": (body or "")[:4000]},
        }
        res = _http_json("https://api.linear.app/graphql", hdrs, gql)
        issue = (((res.get("data") or {}).get("issueCreate") or {}).get("issue")) or {}
        return {"provider": "linear", "id": issue.get("identifier") or issue.get("id", ""), "url": issue.get("url") or ""}

    if iid == "slack":
        hook = secrets.get("slack_webhook_url")
        text = f"*{title}*\n{(body or '')[:1500]}".strip()
        _http_json(hook, {}, {"text": text})
        return {"provider": "slack", "ok": True}

    raise ValueError("Este proveedor no admite publicación directa de tareas")
