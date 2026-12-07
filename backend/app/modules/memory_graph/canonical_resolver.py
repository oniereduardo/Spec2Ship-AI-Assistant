"""Normalización de URIs canónicas cross-project y detección de breaking changes (JSON Schema)."""
from __future__ import annotations

import json
import re
from typing import Any

from app.db.models import normalize_canonical_key
from app.modules.memory_graph import repository
from app.modules.memory_graph.extractors.base import BoundaryArtifact
from app.modules.memory_graph.sync import node_id_project

_PATH_PARAM_RE = re.compile(r"(\$\{[^}]+\}|\$[A-Za-z_]\w*|\{[^}]+\}|<[^>]+>|:[A-Za-z_]\w*)")
_QUERY_SUFFIX_PLACEHOLDER_RE = re.compile(
    r"(?<=[A-Za-z0-9_-])(?:\$\{\s*(?:qs|query|params|search|filter)\b[^}]*\}|\$(?:qs|query|params|search|filter)\b)$",
    re.IGNORECASE,
)


def normalize_api_path(raw_path: str) -> str:
    """Traduce parámetros de ruta de cualquier lenguaje ({id}, :id, $id, <int:id>) a {id}."""
    clean = (raw_path or "").strip().split("?", 1)[0].split("#", 1)[0]
    if clean.startswith(("http://", "https://")):
        m = re.match(r"https?://[^/]+(/.*)?$", clean)
        clean = (m.group(1) or "/") if m else clean
    clean = _QUERY_SUFFIX_PLACEHOLDER_RE.sub("", clean)
    p = "/" + clean.lstrip("/")
    p = _PATH_PARAM_RE.sub("{id}", p)
    p = re.sub(r"([A-Za-z0-9_-])\{id\}", r"\1/{id}", p)
    p = re.sub(r"/{2,}", "/", p)
    return p.rstrip("/") or "/"


def normalize_artifact_key(artifact: BoundaryArtifact) -> str:
    """Genera la URI canónica única por workspace para cualquier BoundaryArtifact políglota."""
    if artifact.canonical_key:
        return normalize_canonical_key(artifact.canonical_key)

    kind = artifact.artifact_kind
    if kind == "rest":
        method = (artifact.method or "GET").upper()
        if method == "DEL":
            method = "DELETE"
        path = normalize_api_path(artifact.path)
        return normalize_canonical_key(f"api:rest:{method}:{path}")
    if kind == "grpc":
        target = artifact.path.strip().lstrip("/")
        return normalize_canonical_key(f"api:grpc:{target}")
    if kind == "graphql":
        op = (artifact.method or "query").lower()
        target = artifact.path.strip().lstrip("/")
        return normalize_canonical_key(f"api:graphql:{op}:{target}")
    if kind == "event":
        topic = re.sub(r"\s+", ".", artifact.topic.strip()).lower()
        return normalize_canonical_key(f"event:topic:{topic}")
    if kind == "package":
        eco = (artifact.package_ecosystem or artifact.protocol or "pkg").strip().lower()
        name = artifact.package_name.strip().lower()
        return normalize_canonical_key(f"pkg:{eco}:{name}")
    name = re.sub(r"[^a-zA-Z0-9._-]+", "-", (artifact.path or artifact.label).strip()).lower()
    return normalize_canonical_key(f"schema:{name}")


def _extract_props_and_required(schema: dict[str, Any] | None) -> tuple[dict[str, Any], set[str]]:
    if not isinstance(schema, dict):
        return {}, set()
    # Soporta tanto JSON Schema directo {properties, required} como envuelto {request: {...}, response: {...}}
    props: dict[str, Any] = {}
    req: set[str] = set()
    if isinstance(schema.get("properties"), dict):
        props.update(schema["properties"])
    if isinstance(schema.get("required"), list):
        req.update(str(x) for x in schema["required"])
    for sub_key in ("request", "response"):
        sub = schema.get(sub_key)
        if isinstance(sub, dict):
            if isinstance(sub.get("properties"), dict):
                for k, v in sub["properties"].items():
                    props.setdefault(k, v)
            if isinstance(sub.get("required"), list):
                req.update(str(x) for x in sub["required"])
    return props, req


def detect_breaking_changes(
    provider_schema: dict[str, Any] | None,
    consumer_schema: dict[str, Any] | None,
    *,
    canonical_key: str = "",
    consumer_project: str = "",
) -> list[dict[str, Any]]:
    """Compara el JSON Schema expuesto por el proveedor contra las expectativas del consumidor."""
    p_props, p_req = _extract_props_and_required(provider_schema)
    c_props, c_req = _extract_props_and_required(consumer_schema)
    if not p_props or not c_props:
        return []

    issues: list[dict[str, Any]] = []

    # 1. Campo esperado por el consumidor que no existe en el proveedor
    for field_name in sorted(c_props.keys()):
        if field_name not in p_props:
            issues.append(
                {
                    "kind": "missing_field",
                    "severity": "breaking",
                    "canonical_key": canonical_key,
                    "consumer_project": consumer_project,
                    "field": field_name,
                    "message": f"El consumidor '{consumer_project}' espera el campo '{field_name}', pero el proveedor no lo expone.",
                }
            )
            continue
        p_type = (p_props[field_name] or {}).get("type") if isinstance(p_props[field_name], dict) else None
        c_type = (c_props[field_name] or {}).get("type") if isinstance(c_props[field_name], dict) else None
        if p_type and c_type and p_type != c_type and not ({p_type, c_type} == {"integer", "number"}):
            issues.append(
                {
                    "kind": "type_mismatch",
                    "severity": "breaking",
                    "canonical_key": canonical_key,
                    "consumer_project": consumer_project,
                    "field": field_name,
                    "provider_type": p_type,
                    "consumer_type": c_type,
                    "message": f"Incompatibilidad de tipo en '{field_name}': proveedor='{p_type}', consumidor='{c_type}'.",
                }
            )

    # 2. Campo obligatorio en el proveedor que el consumidor no envía/conoce
    for req_field in sorted(p_req):
        if req_field not in c_props and req_field not in c_req:
            issues.append(
                {
                    "kind": "missing_required_field",
                    "severity": "breaking",
                    "canonical_key": canonical_key,
                    "consumer_project": consumer_project,
                    "field": req_field,
                    "message": f"El proveedor exige el campo requerido '{req_field}', ausente en el esquema del consumidor '{consumer_project}'.",
                }
            )

    return issues


def _has_schema_props(schema: dict[str, Any] | None) -> bool:
    props, _ = _extract_props_and_required(schema)
    return bool(props)


def resolve_and_persist(
    conn: Any,
    *,
    workspace_id: str,
    project_id: str,
    project_row: dict[str, Any],
    artifacts: list[BoundaryArtifact],
    env: str = "",
    branch: str = "",
    prune_sync: bool = False,
) -> dict[str, Any]:
    """Resuelve artefactos hacia nodos canónicos compartidos y detecta breaking changes."""
    ts = repository.now()
    pnode = node_id_project(project_id)
    conn.execute(
        "INSERT INTO graph_nodes(id,workspace_id,canonical_key,type,node_kind,direction,project_id,label,description,status,tags,meta,source,updated_at) "
        "VALUES(?,?,?,'project','project','internal',?,?,?,'implemented','[]',?,'sync',?) "
        "ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at",
        (
            pnode,
            workspace_id,
            f"proj:{project_id}",
            project_id,
            project_row["name"],
            project_row.get("description") or "",
            json.dumps({"path": project_row["path"]}),
            ts,
        ),
    )

    # Deduplicar por (canonical_key, edge_type) preservando el artefacto con JSON Schema más rico
    dedup: dict[tuple[str, str], tuple[str, BoundaryArtifact]] = {}
    for art in artifacts:
        ckey = normalize_artifact_key(art)
        key = (ckey, art.edge_type)
        prev = dedup.get(key)
        if prev is None or (_has_schema_props(art.json_schema) and not _has_schema_props(prev[1].json_schema)):
            dedup[key] = (ckey, art)

    nodes_created = 0
    edges_upserted = 0
    cross_project_resolved = 0
    breaking_changes: list[dict[str, Any]] = []
    live_edges: set[tuple[str, str]] = set()

    for ckey, art in dedup.values():
        existing = repository.row(
            conn.execute(
                "SELECT id, project_id, direction, meta, description FROM graph_nodes WHERE workspace_id=? AND canonical_key=?",
                (workspace_id, ckey),
            ).fetchone()
        )
        label = (
            f"{art.method} {normalize_api_path(art.path)}"
            if art.artifact_kind == "rest"
            else art.label
        )

        if existing:
            nid = existing["id"]
            if existing.get("project_id") and existing["project_id"] != project_id:
                cross_project_resolved += 1
            meta = existing.get("meta") if isinstance(existing.get("meta"), dict) else {}
            meta = dict(meta)
            langs = set(meta.get("languages") or [])
            if art.language:
                langs.add(art.language)
            meta["languages"] = sorted(langs)
            if art.protocol:
                meta["protocol"] = art.protocol
            if art.version:
                meta["version"] = art.version
            if art.examples:
                meta["examples"] = art.examples
            if art.errors:
                meta["errors"] = art.errors
            if art.business_rules:
                meta["business_rules"] = sorted(set(meta.get("business_rules") or []) | set(art.business_rules))
            for mk in (
                "base_url",
                "full_url",
                "parameters",
                "tags",
                "api_manager_id",
                "api_manager_name",
                "platform",
                "security_type",
                "idp_name",
                "implementation_state",
                "operation_id",
            ):
                if art.meta.get(mk) not in (None, "", []):
                    meta[mk] = art.meta[mk]

            is_auth_spec = bool(art.meta.get("authoritative_spec"))
            if (art.direction == "exposes" or is_auth_spec) and _has_schema_props(art.json_schema):
                meta["provider_schema"] = art.json_schema
                meta["json_schema"] = art.json_schema
            elif art.direction == "consumes" and _has_schema_props(art.json_schema):
                c_schemas = dict(meta.get("consumer_schemas") or {})
                c_schemas[project_id] = art.json_schema
                meta["consumer_schemas"] = c_schemas
                meta.setdefault("json_schema", art.json_schema)

            # Reevaluar compatibilidad entre provider_schema y todos los consumer_schemas
            node_issues: list[dict[str, Any]] = []
            if meta.get("provider_schema") and meta.get("consumer_schemas"):
                for c_pid, c_schema in meta["consumer_schemas"].items():
                    node_issues.extend(
                        detect_breaking_changes(
                            meta["provider_schema"],
                            c_schema,
                            canonical_key=ckey,
                            consumer_project=c_pid,
                        )
                    )
            meta["breaking_changes"] = node_issues
            breaking_changes.extend(node_issues)

            new_dir = "exposes" if (art.direction == "exposes" or existing.get("direction") == "exposes") else art.direction
            conn.execute(
                "UPDATE graph_nodes SET direction=?, env=COALESCE(NULLIF(?, ''), env), branch=COALESCE(NULLIF(?, ''), branch), meta=?, updated_at=? WHERE id=?",
                (new_dir, env, branch, json.dumps(meta, ensure_ascii=False), ts, nid),
            )
        else:
            nid = f"canonical:{ckey}"
            meta = {
                **art.meta,
                "protocol": art.protocol,
                "version": art.version,
                "file": art.source_file,
                "languages": [art.language] if art.language else [],
                "json_schema": art.json_schema,
                "examples": art.examples,
                "errors": art.errors,
                "business_rules": art.business_rules,
                "breaking_changes": [],
            }
            if (art.direction == "exposes" or bool(art.meta.get("authoritative_spec"))) and _has_schema_props(art.json_schema):
                meta["provider_schema"] = art.json_schema
            elif art.direction == "consumes" and _has_schema_props(art.json_schema):
                meta["consumer_schemas"] = {project_id: art.json_schema}

            conn.execute(
                "INSERT INTO graph_nodes(id,workspace_id,canonical_key,type,node_kind,direction,env,branch,project_id,label,description,status,tags,meta,source,updated_at) "
                "VALUES(?,?,?,'use_case',?,?,?,?,?,?,?,'implemented','[]',?,'sync',?) "
                "ON CONFLICT(id) DO UPDATE SET label=excluded.label, meta=excluded.meta, updated_at=excluded.updated_at",
                (
                    nid,
                    workspace_id,
                    ckey,
                    art.node_kind,
                    art.direction,
                    env,
                    branch,
                    project_id,
                    label,
                    art.description,
                    json.dumps(meta, ensure_ascii=False),
                    ts,
                ),
            )
            nodes_created += 1

        conn.execute(
            "INSERT INTO graph_edges(workspace_id,source,target,type,relation_label,origin,props,updated_at) "
            "VALUES(?,?,?,?,?,'sync',?,?) "
            "ON CONFLICT(workspace_id,source,target,type) DO UPDATE SET relation_label=excluded.relation_label, props=excluded.props, updated_at=excluded.updated_at",
            (
                workspace_id,
                pnode,
                nid,
                art.edge_type,
                label,
                json.dumps({"env": env, "branch": branch, "version": art.version, "language": art.language}),
                ts,
            ),
        )
        live_edges.add((nid, art.edge_type))
        edges_upserted += 1

    if prune_sync:
        old_edges = repository.rows(
            conn.execute(
                "SELECT id, target, type FROM graph_edges WHERE workspace_id=? AND source=? AND origin='sync' AND type IN ('EXPOSES','CONSUMES')",
                (workspace_id, pnode),
            )
        )
        stale_ids = [e["id"] for e in old_edges if (e["target"], e["type"]) not in live_edges]
        for eid in stale_ids:
            conn.execute("DELETE FROM graph_edges WHERE id=?", (eid,))
        if stale_ids:
            conn.execute(
                "DELETE FROM graph_nodes WHERE workspace_id=? AND source='sync' AND node_kind IN ('contract','event','package') "
                "AND NOT EXISTS (SELECT 1 FROM graph_edges WHERE source=graph_nodes.id OR target=graph_nodes.id)",
                (workspace_id,),
            )

    return {
        "project_id": project_id,
        "workspace_id": workspace_id,
        "contracts_detected": len(dedup),
        "nodes_created": nodes_created,
        "edges_upserted": edges_upserted,
        "cross_project_resolved": cross_project_resolved,
        "breaking_changes": breaking_changes,
    }
