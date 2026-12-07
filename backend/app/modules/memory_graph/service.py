import json
import re
from typing import Optional

from fastapi import APIRouter, HTTPException

from .repository import session, now, row, rows
from app.core.events import publish
from app.shared.schemas import EdgeIn, GraphSyncIn, NodeIn, NodePatch
from app.modules.memory_graph import sync as graph_sync


def get_graph(project_id: Optional[str] = None, include_cross: bool = True):
    """Con project_id: nodos del proyecto + (si include_cross) los nodos externos enlazados por cross_project_link."""
    with session() as conn:
        if project_id:
            nodes = rows(conn.execute("SELECT * FROM graph_nodes WHERE project_id=?", (project_id,)))
            ids = {n["id"] for n in nodes}
            all_edges = rows(conn.execute("SELECT * FROM graph_edges"))
            edges = [e for e in all_edges if e["source"] in ids and e["target"] in ids]
            if include_cross:
                cross = [e for e in all_edges if e["type"] == "cross_project_link"
                         and (e["source"] in ids) != (e["target"] in ids)]
                extra = {e["target"] if e["source"] in ids else e["source"] for e in cross}
                if extra:
                    nodes += rows(conn.execute(
                        f"SELECT * FROM graph_nodes WHERE id IN ({','.join('?' * len(extra))})", list(extra)))
                    edges += cross
        else:
            nodes = rows(conn.execute("SELECT * FROM graph_nodes"))
            edges = rows(conn.execute("SELECT * FROM graph_edges"))
        counts = {}
        for e in edges:
            counts[e["type"]] = counts.get(e["type"], 0) + 1
        return {"nodes": nodes, "edges": edges,
                "stats": {"nodes": len(nodes), "edges": len(edges), "by_edge_type": counts}}


def sync_graph(body: GraphSyncIn | None = None):
    with session() as conn:
        q = "SELECT * FROM projects" + (" WHERE id=?" if body and body.project_id else "")
        projects = rows(conn.execute(q, (body.project_id,) if body and body.project_id else ()))
        if not projects:
            raise HTTPException(404, "Sin proyectos que sincronizar")
        summary = graph_sync.sync(conn, projects)
    publish("graph.synced", summary)
    return {"synced": summary}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def upsert_node(body: NodeIn):
    if body.type == "use_case" and not body.project_id:
        raise HTTPException(400, "Un use_case necesita project_id")
    project_id = body.project_id
    nid = body.id or (
        graph_sync.node_id_project(project_id or _slug(body.label))
        if body.type == "project"
        else f"{project_id}:uc:{_slug(body.label)}"
    )
    with session() as conn:
        if project_id and not conn.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone():
            raise HTTPException(404, f"Proyecto '{project_id}' no existe")
        conn.execute(
            "INSERT INTO graph_nodes(id,type,project_id,label,description,status,tags,meta,source,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,'manual',?) ON CONFLICT(id) DO UPDATE SET label=excluded.label,"
            " description=excluded.description, status=excluded.status, tags=excluded.tags, meta=excluded.meta,"
            " source='manual', updated_at=excluded.updated_at",
            (nid, body.type, project_id, body.label, body.description, body.status,
             json.dumps(body.tags, ensure_ascii=False), json.dumps(body.meta, ensure_ascii=False), now()))
        if body.type == "use_case" and project_id is not None:
            # El proyecto puede no tener nodo todavía (registrado y sin sincronizar): se crea para la arista.
            p = row(conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone())
            pnode = graph_sync.node_id_project(project_id)
            if p is not None:
                conn.execute(
                    "INSERT INTO graph_nodes(id,type,project_id,label,description,status,tags,meta,source,updated_at)"
                    " VALUES(?,'project',?,?,?,'implemented',?,?,'sync',?) ON CONFLICT(id) DO NOTHING",
                    (pnode, project_id, p["name"], p.get("description") or "",
                     json.dumps([p.get("stack") or "general"]), json.dumps({"path": p["path"]}), now()))
            conn.execute(
                "INSERT INTO graph_edges(source,target,type,origin,updated_at) VALUES(?,?,'belongs_to','manual',?)"
                " ON CONFLICT(workspace_id,source,target,type) DO NOTHING",
                (nid, pnode, now()))
        node = row(conn.execute("SELECT * FROM graph_nodes WHERE id=?", (nid,)).fetchone())
    publish("graph.node", node)
    return node


def patch_node(node_id: str, body: NodePatch):
    changes = body.model_dump(exclude_none=True)
    for k in ("tags", "meta"):
        if k in changes:
            changes[k] = json.dumps(changes[k], ensure_ascii=False)
    with session() as conn:
        if not conn.execute("SELECT 1 FROM graph_nodes WHERE id=?", (node_id,)).fetchone():
            raise HTTPException(404, "Nodo no existe")
        if changes:
            sets = ", ".join(f"{k}=?" for k in changes)
            conn.execute(f"UPDATE graph_nodes SET {sets}, source='manual', updated_at=? WHERE id=?",
                         (*changes.values(), now(), node_id))
        node = row(conn.execute("SELECT * FROM graph_nodes WHERE id=?", (node_id,)).fetchone())
    publish("graph.node", node)
    return node


def delete_node(node_id: str):
    with session() as conn:
        n = conn.execute("DELETE FROM graph_nodes WHERE id=?", (node_id,)).rowcount
    if not n:
        raise HTTPException(404, "Nodo no existe")
    publish("graph.node.deleted", {"id": node_id})
    return {"deleted": node_id}


def upsert_edge(body: EdgeIn):
    with session() as conn:
        src = row(conn.execute("SELECT * FROM graph_nodes WHERE id=?", (body.source,)).fetchone())
        dst = row(conn.execute("SELECT * FROM graph_nodes WHERE id=?", (body.target,)).fetchone())
        if not src or not dst:
            raise HTTPException(404, "source o target no existe (crea antes los nodos)")
        same_project = src["project_id"] == dst["project_id"]
        if body.type == "cross_project_link" and same_project:
            raise HTTPException(400, "cross_project_link exige nodos de proyectos distintos")
        if body.type in ("depends_on", "triggers") and not same_project:
            raise HTTPException(400, "depends_on/triggers son internas; usa cross_project_link")
        conn.execute(
            "INSERT INTO graph_edges(source,target,type,relation_label,description,origin,updated_at)"
            " VALUES(?,?,?,?,?,'manual',?) ON CONFLICT(workspace_id,source,target,type) DO UPDATE SET"
            " relation_label=excluded.relation_label, description=excluded.description, origin='manual',"
            " updated_at=excluded.updated_at",
            (body.source, body.target, body.type, body.relation_label, body.description, now()))
        edge = row(conn.execute("SELECT * FROM graph_edges WHERE source=? AND target=? AND type=?",
                                (body.source, body.target, body.type)).fetchone())
    publish("graph.edge", edge)
    return edge


def delete_edge(edge_id: int):
    with session() as conn:
        n = conn.execute("DELETE FROM graph_edges WHERE id=?", (edge_id,)).rowcount
    if not n:
        raise HTTPException(404, "Arista no existe")
    publish("graph.edge.deleted", {"id": edge_id})
    return {"deleted": edge_id}


def get_context(
    project_id: str,
    workspace_id: str | None = None,
    role: str | None = None,
    methodology_key: str | None = None,
    max_depth: int = 2,
    max_nodes: int = 24,
    max_tokens: int = 2000,
):
    from app.core.context import current_workspace_id
    from .context_builder import ContextRequest, build_context_from_db

    req = ContextRequest(
        project_id=project_id,
        workspace_id=workspace_id or current_workspace_id(),
        role=role,
        methodology_key=methodology_key,
        max_depth=max_depth,
        max_nodes=max_nodes,
        max_tokens=max_tokens,
    )
    return build_context_from_db(req).model_dump()
