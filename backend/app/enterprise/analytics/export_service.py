# Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved. Commercial Enterprise License required.
"""Exportación e importación multi-tenant por workspace_id sin secretos (S2S-082)."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.context import current_workspace_id
from app.db import get_conn, now, rows

SCHEMA_VERSION = "1.0"


class WorkspaceImportIn(BaseModel):
    schema_version: str = SCHEMA_VERSION
    target_workspace_id: str | None = None
    dry_run: bool = False
    data: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)


def _dump_json(val: Any) -> str:
    if isinstance(val, str):
        return val
    return json.dumps(val if val is not None else {}, ensure_ascii=False)


def export_workspace(workspace_id: str | None = None) -> dict[str, Any]:
    """Exporta todas las entidades del workspace en JSON determinista sin credenciales ni secretos."""
    ws = workspace_id or current_workspace_id()
    with get_conn() as conn:
        projects = rows(conn.execute("SELECT * FROM projects WHERE workspace_id=? ORDER BY id", (ws,)))
        proj_ids = [p["id"] for p in projects]
        members = rows(
            conn.execute(
                "SELECT * FROM project_members WHERE workspace_id=? ORDER BY project_id, user_id",
                (ws,),
            )
        )
        member_uids = {m["user_id"] for m in members}
        if member_uids:
            ph_u = ",".join("?" * len(member_uids))
            users = rows(conn.execute(f"SELECT id, name, email, created_at, updated_at FROM users WHERE id IN ({ph_u}) ORDER BY id", list(member_uids)))
        else:
            users = []
        tasks = rows(conn.execute("SELECT * FROM tasks WHERE workspace_id=? ORDER BY id", (ws,)))
        task_ids = [t["id"] for t in tasks]
        if task_ids:
            ph_t = ",".join("?" * len(task_ids))
            task_deps = rows(conn.execute(f"SELECT * FROM task_deps WHERE task_id IN ({ph_t})", task_ids))
        else:
            task_deps = []
        if proj_ids:
            ph_p = ",".join("?" * len(proj_ids))
            qa_reports = rows(conn.execute(f"SELECT * FROM qa_reports WHERE project_id IN ({ph_p}) ORDER BY id", proj_ids))
        else:
            qa_reports = []
        raw_graph_nodes = rows(conn.execute("SELECT * FROM graph_nodes WHERE workspace_id=? ORDER BY id", (ws,)))
        graph_nodes = []
        for gn in raw_graph_nodes:
            meta = gn.get("meta")
            if isinstance(meta, dict) and "content" in meta:
                gn = {**gn, "meta": {k: v for k, v in meta.items() if k != "content"}}
            graph_nodes.append(gn)
        graph_edges = rows(conn.execute("SELECT * FROM graph_edges WHERE workspace_id=? ORDER BY id", (ws,)))

    data = {
        "projects": projects,
        "users": users,
        "project_members": members,
        "tasks": tasks,
        "task_deps": task_deps,
        "qa_reports": qa_reports,
        "graph_nodes": graph_nodes,
        "graph_edges": graph_edges,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "workspace_id": ws,
        "exported_at": now(),
        "secrets_included": False,
        "counts": {k: len(v) for k, v in data.items()},
        "data": data,
    }


def import_workspace(body: WorkspaceImportIn) -> dict[str, Any]:
    """Importa un paquete multi-tenant de forma idempotente y transaccional en el workspace destino."""
    if body.schema_version != SCHEMA_VERSION:
        raise HTTPException(400, f"Versión de esquema no soportada: {body.schema_version}")
    ws = body.target_workspace_id or current_workspace_id()
    data = body.data

    imported: dict[str, int] = {
        "projects": 0,
        "users": 0,
        "project_members": 0,
        "graph_nodes": 0,
        "graph_edges": 0,
    }
    skipped: dict[str, int] = {k: 0 for k in imported}

    if body.dry_run:
        return {
            "dry_run": True,
            "workspace_id": ws,
            "planned_counts": {k: len(data.get(k) or []) for k in imported},
            "imported": imported,
            "skipped": skipped,
        }

    ts = now()
    with get_conn() as conn:
        for u in data.get("users") or []:
            rc = conn.execute(
                "INSERT INTO users(id,name,email,created_at,updated_at) VALUES(?,?,?,?,?) "
                "ON CONFLICT(id) DO NOTHING",
                (u["id"], u.get("name") or u["id"], u.get("email") or "",
                 u.get("created_at") or ts, u.get("updated_at") or ts),
            ).rowcount
            if rc:
                imported["users"] += 1
            else:
                skipped["users"] += 1

        for p in data.get("projects") or []:
            rc = conn.execute(
                "INSERT INTO projects(id,workspace_id,visibility,name,path,description,stack,analyzer,methodology_key,methodology_config,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                (
                    p["id"],
                    ws,
                    p.get("visibility") or "workspace",
                    p.get("name") or p["id"],
                    p["path"],
                    p.get("description") or "",
                    p.get("stack") or "",
                    p.get("analyzer") or "auto",
                    p.get("methodology_key") or "spec_driven",
                    _dump_json(p.get("methodology_config") or {}),
                    p.get("created_at") or ts,
                    p.get("updated_at") or ts,
                ),
            ).rowcount
            if rc:
                imported["projects"] += 1
            else:
                skipped["projects"] += 1

        for m in data.get("project_members") or []:
            rc = conn.execute(
                "INSERT INTO project_members(workspace_id,project_id,user_id,role,role_preferences,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(workspace_id,project_id,user_id) DO NOTHING",
                (
                    ws,
                    m["project_id"],
                    m["user_id"],
                    m.get("role") or "architect",
                    _dump_json(m.get("role_preferences") or {}),
                    m.get("created_at") or ts,
                    m.get("updated_at") or ts,
                ),
            ).rowcount
            if rc:
                imported["project_members"] += 1
            else:
                skipped["project_members"] += 1

        for n in data.get("graph_nodes") or []:
            rc = conn.execute(
                "INSERT INTO graph_nodes(id,workspace_id,visibility,canonical_key,type,node_kind,direction,env,branch,project_id,label,description,status,tags,meta,source,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                (
                    n["id"],
                    ws,
                    n.get("visibility") or "workspace",
                    n.get("canonical_key"),
                    n.get("type") or "use_case",
                    n.get("node_kind") or "use_case",
                    n.get("direction") or "internal",
                    n.get("env") or "",
                    n.get("branch") or "",
                    n.get("project_id"),
                    n.get("label") or n["id"],
                    n.get("description") or "",
                    n.get("status") or "implemented",
                    _dump_json(n.get("tags") or []),
                    _dump_json(n.get("meta") or {}),
                    n.get("source") or "sync",
                    n.get("updated_at") or ts,
                ),
            ).rowcount
            if rc:
                imported["graph_nodes"] += 1
            else:
                skipped["graph_nodes"] += 1

        for e in data.get("graph_edges") or []:
            rc = conn.execute(
                "INSERT INTO graph_edges(workspace_id,visibility,source,target,type,relation_label,description,origin,props,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(workspace_id,source,target,type) DO NOTHING",
                (
                    ws,
                    e.get("visibility") or "workspace",
                    e["source"],
                    e["target"],
                    e["type"],
                    e.get("relation_label") or "",
                    e.get("description") or "",
                    e.get("origin") or "sync",
                    _dump_json(e.get("props") or {}),
                    e.get("updated_at") or ts,
                ),
            ).rowcount
            if rc:
                imported["graph_edges"] += 1
            else:
                skipped["graph_edges"] += 1

    return {"dry_run": False, "workspace_id": ws, "imported": imported, "skipped": skipped}


router = APIRouter(prefix="/api/enterprise", tags=["enterprise"])


@router.get("/export")
def api_export(workspace_id: str | None = None) -> dict[str, Any]:
    return export_workspace(workspace_id=workspace_id)


@router.post("/import")
def api_import(body: WorkspaceImportIn) -> dict[str, Any]:
    return import_workspace(body)
