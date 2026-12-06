"""Servicio de nomenclador de roles de agente.

Gestiona el catálogo global de roles y validación contra `AgentConfig`.
Los roles `builtin` no pueden borrarse; el usuario puede añadir personalizados.
"""


from __future__ import annotations

import re
from typing import Any

from app.core import settings


# ── Catálogo inicial ──────────────────────────────────────────────────────
DEFAULT_CATALOG: dict[str, dict[str, Any]] = {
    "analyst": {
        "id": "analyst",
        "name_es": "Análisis / Requisitos",
        "name_en": "Analysis / Requirements",
        "description": "Recolección y definición de requisitos",
        "builtin": True,
    },
    "architect": {
        "id": "architect",
        "name_es": "Arquitectura y planificación",
        "name_en": "Architecture and planning",
        "description": "Diseño de la arquitectura general y planificación de sprints",
        "builtin": True,
    },
    "designer": {
        "id": "designer",
        "name_es": "UI/UX",
        "name_en": "UI/UX",
        "description": "Diseño de interfaces y experiencia de usuario",
        "builtin": True,
    },
    "developer": {
        "id": "developer",
        "name_es": "Implementación",
        "name_en": "Implementation",
        "description": "Desarrollo de código y funcionalidades",
        "builtin": True,
    },
    "tester": {
        "id": "tester",
        "name_es": "Pruebas / QA",
        "name_en": "Tests / QA",
        "description": "Pruebas automatizadas y validación de calidad",
        "builtin": True,
    },
    "reviewer": {
        "id": "reviewer",
        "name_es": "Revisión de código",
        "name_en": "Code review",
        "description": "Revisión de pull requests y código de otros compañeros",
        "builtin": True,
    },
    "devops": {
        "id": "devops",
        "name_es": "CI/CD y despliegue",
        "name_en": "CI/CD and deployment",
        "description": "Integración continua, despliegue y operaciones",
        "builtin": True,
    },
    "docs": {
        "id": "docs",
        "name_es": "Documentación",
        "name_en": "Documentation",
        "description": "Redacción y mantenimiento de documentación técnica",
        "builtin": True,
    },
    "researcher": {
        "id": "researcher",
        "name_es": "Investigación",
        "name_en": "Research",
        "description": "Investigación y análisis de tecnologías o código ajeno",
        "builtin": True,
    },
}

_CUSTOM_ROLES: dict[str, dict[str, Any]] = {}


def _load_custom_from_settings() -> dict[str, dict[str, Any]]:
    """Carga roles personalizados guardados en settings["agent_roles"]."""
    cfg = settings.load()
    saved = cfg.get("agent_roles") or {}
    if isinstance(saved, dict):
        return {k: {**v, "builtin": False} for k, v in saved.items()}
    return {}


def _save_custom_to_settings() -> None:
    """Persiste los roles custom en settings["agent_roles"]."""
    cfg = settings.load()
    custom = {k: {kk: vv for kk, vv in v.items() if kk != "builtin"} for k, v in _CUSTOM_ROLES.items()}
    cfg["agent_roles"] = custom
    settings.update(cfg)


def get_catalog() -> dict[str, dict[str, Any]]:
    """Devuelve catálogo completo: builtin + custom."""
    catalog = {rid: dict(r) for rid, r in DEFAULT_CATALOG.items()}
    if not _CUSTOM_ROLES:
        _CUSTOM_ROLES.update(_load_custom_from_settings())
    catalog.update(_CUSTOM_ROLES)
    return catalog


def get_role(role_id: str) -> dict[str, Any] | None:
    return get_catalog().get(role_id)


def normalize_role_id(role_id: str) -> str:
    return str(role_id).strip().lower()


def is_builtin_role(role_id: str) -> bool:
    r = get_role(role_id)
    return r is not None and r.get("builtin", False)


def validate_role_id(role_id: str) -> bool:
    return normalize_role_id(role_id) in get_catalog()


def valid_role_ids() -> list[str]:
    return list(get_catalog().keys())


# ── Migración agentes (role str → roles list) ────────────────────────────

# Palabras clave por rol. Se comparan con límites de palabra (regex) para que
# «ui» no coincida con «cuidado» ni «qa» con «qa-extra», y se admiten variantes
# con y sin tilde para los textos heredados escritos a mano.
_ROLE_KEYWORDS: list[tuple[str, str]] = [
    # analyst
    (r"\ban[aá]lisis\b", "analyst"),
    (r"\banalista\b", "analyst"),
    (r"\brequisit", "analyst"),
    (r"\bespecificaci[oó]n", "analyst"),
    (r"\bhistorias? de usuario\b", "analyst"),
    # architect
    (r"\barquitect", "architect"),
    (r"\bplanificaci[oó]n", "architect"),
    (r"\bsprints?\b", "architect"),
    (r"\bdominio\b", "architect"),
    (r"\bmodelo de dominio\b", "architect"),
    (r"\bdise[nñ]o t[eé]cnico\b", "architect"),
    # designer
    (r"\bui\b", "designer"),
    (r"\bux\b", "designer"),
    (r"\binterfaz\b", "designer"),
    (r"\bdise[nñ]o\b", "designer"),
    (r"\bfront(?:end)?\b", "designer"),
    (r"\bl10n\b", "designer"),
    (r"\blocalizaci[oó]n\b", "designer"),
    (r"\bestilos?\b", "designer"),
    # developer
    (r"\bimplementaci[oó]n", "developer"),
    (r"\bimplementar\b", "developer"),
    (r"\bdesarrollo\b", "developer"),
    (r"\bc[oó]digo\b", "developer"),
    (r"\bprogramaci[oó]n", "developer"),
    (r"\bdatos\b", "developer"),
    (r"\bcriptograf[ií]a\b", "developer"),
    (r"\bbloc\b", "developer"),
    (r"\bdi\b", "developer"),
    (r"\binyecci[oó]n de dependencias\b", "developer"),
    (r"\bgeneraci[oó]n de c[oó]digo\b", "developer"),
    (r"\bbackend\b", "developer"),
    (r"\bgo\s*router\b", "developer"),
    (r"\bflutter\b", "developer"),
    (r"\bapi\b", "developer"),
    # tester
    (r"\bpruebas?\b", "tester"),
    (r"\btests?\b", "tester"),
    (r"\btesting\b", "tester"),
    (r"\bqa\b", "tester"),
    (r"\bcalidad\b", "tester"),
    (r"\bvalidaci[oó]n\b", "tester"),
    # reviewer
    (r"\brevisi[oó]n\b", "reviewer"),
    (r"\breview\b", "reviewer"),
    (r"\bauditor[ií]as?\b", "reviewer"),
    (r"\bpull request\b", "reviewer"),
    # devops
    (r"\bci\s*/\s*cd\b", "devops"),
    (r"\bci\s+cd\b", "devops"),
    (r"\bdespliegue\b", "devops"),
    (r"\bdeploy\b", "devops"),
    (r"\bintegraci[oó]n continua\b", "devops"),
    (r"\bpipeline\b", "devops"),
    (r"\bdocker\b", "devops"),
    (r"\binfraestructura\b", "devops"),
    # docs
    (r"\bdocumentaci[oó]n\b", "docs"),
    (r"\bdocs?\b", "docs"),
    (r"\bmanual(?:es)?\b", "docs"),
    (r"\breadme\b", "docs"),
    (r"\bgu[ií]as?\b", "docs"),
    # researcher
    (r"\binvestigaci[oó]n\b", "researcher"),
    (r"\bresearch\b", "researcher"),
]

_ROLE_PATTERNS = [(re.compile(pat, re.IGNORECASE), rid) for pat, rid in _ROLE_KEYWORDS]


def map_role_text_to_ids(role_text: str) -> list[str]:
    text = (role_text or "").strip()
    if not text:
        return []
    catalog = get_catalog()
    lowered = text.lower()
    # 1. Match exacto name_es/name_en
    for rid, rdef in catalog.items():
        for name_key in ("name_es", "name_en"):
            if (rdef.get(name_key) or "").lower() == lowered:
                return [rid]
    # 2. Keywords por límite de palabra, sin duplicados
    ids: list[str] = []
    for pattern, rid in _ROLE_PATTERNS:
        if rid not in ids and pattern.search(text):
            ids.append(rid)
    return ids


def migrate_agents(agents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Migra lista de agentes: role str → roles list, recalcula role derived."""
    out = []
    for agent in agents:
        new_agent = dict(agent)
        roles = new_agent.get("roles")
        role_legacy = new_agent.get("role_legacy", "") or ""
        # Se considera migrado solo si ya trae una lista de roles no vacía. Un
        # `roles: []` junto a un `role` de texto (p. ej. el alta de un agente)
        # todavía necesita mapearse; antes se ignoraba ese texto.
        roles_ok = (
            isinstance(roles, list)
            and all(isinstance(r, str) for r in roles)
            and bool(roles)
        )

        if not roles_ok:
            # Migración desde role texto. Si ya había un role_legacy sin mapear,
            # se reintenta con el catálogo de palabras clave actual.
            role_text = new_agent.pop("role", "") or ""
            ids = map_role_text_to_ids(role_text) or map_role_text_to_ids(role_legacy)
            if ids:
                role_legacy = ""
            else:
                role_legacy = role_legacy or role_text
            roles = ids

        # Validar ids: sin duplicados, solo válidos
        seen = set()
        valid_roles = []
        for r in roles:
            rid = str(r).strip().lower()
            if rid in get_catalog() and rid not in seen:
                seen.add(rid)
                valid_roles.append(rid)

        new_agent["roles"] = valid_roles
        # Derivar role a partir de roles
        role_names = [get_role(r)["name_es"] for r in valid_roles if get_role(r)]
        new_agent["role"] = ", ".join(role_names)
        new_agent["role_legacy"] = role_legacy
        out.append(new_agent)
    return out


def migrate_agents_in_settings() -> list[dict[str, Any]]:
    """Migra los agentes de la configuración y persiste el resultado si cambió.

    Idempotente: la segunda ejecución no reescribe nada. Así los agentes que
    tenían el rol como texto libre obtienen `roles` de forma permanente y no
    solo en memoria.
    """
    cfg = settings.load()
    agents = cfg.get("agents", [])
    if not isinstance(agents, list):
        return []
    migrated = migrate_agents(agents)
    if migrated != agents:
        settings.update({"agents": migrated})
    return migrated


# ── Modelos Pydantic (para importar en routers/agents.py) ────────────────

from pydantic import BaseModel, Field  # noqa: E402


class RoleCreateIn(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    name_es: str = Field(..., min_length=1, max_length=60)
    name_en: str = Field(..., min_length=1, max_length=60)
    description: str = Field("", max_length=200)


class RoleOut(BaseModel):
    id: str
    name_es: str
    name_en: str
    description: str
    builtin: bool


# ── CRUD roles (para usar desde routers/agents.py) ──────────────────────

from fastapi import HTTPException  # noqa: E402


def list_roles() -> list[dict[str, Any]]:
    return list(get_catalog().values())


def create_role(body: RoleCreateIn) -> dict[str, Any]:
    rid = str(body.id).strip().lower()
    if rid in get_catalog():
        raise HTTPException(409, f"Ya existe un role con id «{rid}»")
    new_role = {
        "id": rid,
        "name_es": body.name_es,
        "name_en": body.name_en,
        "description": body.description,
        "builtin": False,
    }
    _CUSTOM_ROLES[rid] = new_role
    _save_custom_to_settings()
    return new_role


def update_role(role_id: str, body: RoleCreateIn) -> dict[str, Any]:
    rid = str(role_id).strip().lower()
    if rid not in get_catalog():
        raise HTTPException(404, f"Role «{rid}» no encontrado")
    existing = get_catalog()[rid]
    if existing.get("builtin", False):
        raise HTTPException(403, f"No se puede modificar el role builtin «{rid}»")
    new_role = {
        "id": rid,
        "name_es": body.name_es,
        "name_en": body.name_en,
        "description": body.description,
        "builtin": False,
    }
    _CUSTOM_ROLES[rid] = new_role
    _save_custom_to_settings()
    return new_role


def delete_role(role_id: str) -> dict[str, Any]:
    rid = str(role_id).strip().lower()
    if rid not in get_catalog():
        raise HTTPException(404, f"Role «{rid}» no encontrado")
    existing = get_catalog()[rid]
    if existing.get("builtin", False):
        raise HTTPException(403, f"No se puede borrar el role builtin «{rid}»")
    cfg = settings.load()
    agents = cfg.get("agents", [])
    used_by = [a["name"] for a in agents if rid in (a.get("roles") or [])]
    if used_by:
        raise HTTPException(409, detail={"message": f"El role «{rid}» está en uso por: {', '.join(used_by)}", "used_by": used_by})
    _CUSTOM_ROLES.pop(rid, None)
    _save_custom_to_settings()
    return {"detail": f"Role «{rid}» borrado"}
