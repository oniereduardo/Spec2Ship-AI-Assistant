import json
import re
from typing import Optional

from fastapi import APIRouter, HTTPException

from .repository import session, now, row, rows
from app.core.events import publish, publish_agent_activity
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
    query: str | None = None,
    max_depth: int = 2,
    max_nodes: int = 24,
    max_tokens: int = 2000,
    known_rules: str | None = None,
    detail: str = "compact",
):
    """Contexto priorizado del proyecto para un agente.

    - `known_rules`: ids de reglas obligatorias que el agente ya tiene, separados por comas, o `*` para todas: llegan
      como referencia (id, título, ruta y resumen) sin extracto.
    - `detail=full`: nodos con todos sus campos y metadatos (depuración); por defecto, formato compacto.
    """
    from app.core.context import current_workspace_id
    from .context_builder import ContextRequest, build_context_from_db

    req = ContextRequest(
        project_id=project_id,
        workspace_id=workspace_id or current_workspace_id(),
        role=role,
        methodology_key=methodology_key,
        query=query,
        max_depth=max_depth,
        max_nodes=max_nodes,
        max_tokens=max_tokens,
        known_rules=[r.strip() for r in (known_rules or "").split(",") if r.strip()],
    )
    res = build_context_from_db(req).model_dump(mode="json", context={"full": detail == "full", "project_id": project_id})
    node_ids = [r["id"] for r in res.get("mandatory_rules", [])[:4]] + [it["node"]["id"] for it in res.get("items", [])[:16]]
    publish_agent_activity({"action": "context", "project_id": project_id, "node_id": f"project:{project_id}", "node_ids": node_ids})
    return res


def get_hybrid_search(
    q: str,
    project_id: str | None = None,
    role: str | None = None,
    workspace_id: str | None = None,
    limit: int = 20,
):
    from .hybrid_search import hybrid_search_graph

    if not q or len(q.strip()) < 2:
        raise HTTPException(400, "La consulta debe tener al menos 2 caracteres")
    res = hybrid_search_graph(q.strip(), workspace_id=workspace_id, project_id=project_id, role=role, limit=limit)
    publish_agent_activity({
            "action": "hybrid_search",
            "query": q.strip(),
            "project_id": project_id,
            "node_ids": [it["id"] for it in res.get("items", [])[:12]],
        },
    )
    return res


def get_topology(
    project_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    include_hidden: bool = False,
):
    """Devuelve { nodes, links, metrics } listo para la vista Red Neuronal (EnterpriseMemoryGraph)."""
    from app.core import settings as app_settings
    from app.core.context import current_workspace_id

    ws = workspace_id or current_workspace_id()
    hidden_projects: set[str] = set() if include_hidden else set(app_settings.load().get("hidden_projects") or [])
    if project_id:
        hidden_projects.discard(project_id)

    with session() as conn:
        proj_rows = rows(conn.execute("SELECT id, name, color, stack FROM projects"))
        proj_map = {p["id"]: p for p in proj_rows if p["id"] not in hidden_projects}
        if project_id:
            base_nodes = rows(
                conn.execute(
                    "SELECT * FROM graph_nodes WHERE workspace_id=? AND project_id=?",
                    (ws, project_id),
                )
            )
            ids = {n["id"] for n in base_nodes}
            all_edges = rows(conn.execute("SELECT * FROM graph_edges WHERE workspace_id=?", (ws,)))
            rel_edges = [e for e in all_edges if e["source"] in ids or e["target"] in ids]
            extra_ids = ({e["source"] for e in rel_edges} | {e["target"] for e in rel_edges}) - ids
            if extra_ids:
                base_nodes += rows(
                    conn.execute(
                        f"SELECT * FROM graph_nodes WHERE id IN ({','.join('?' * len(extra_ids))})",
                        list(extra_ids),
                    )
                )
            raw_nodes = base_nodes
            raw_edges = rel_edges
        else:
            raw_nodes = rows(conn.execute("SELECT * FROM graph_nodes WHERE workspace_id=?", (ws,)))
            raw_edges = rows(conn.execute("SELECT * FROM graph_edges WHERE workspace_id=?", (ws,)))

    # Excluye proyectos deshabilitados (hidden_projects) y sus nodos privados,
    # conservando nodos canónicos compartidos si siguen conectados a algún proyecto activo.
    if hidden_projects:
        active_project_nodes = {f"project:{pid}" for pid in proj_map}
        active_shared_targets: dict[str, str] = {}
        for e in raw_edges:
            if e["source"] in active_project_nodes and e["type"] in ("EXPOSES", "CONSUMES"):
                active_shared_targets.setdefault(e["target"], e["source"][8:])

        filtered_nodes = []
        for n in raw_nodes:
            pid = n.get("project_id") or ""
            if n["id"].startswith("project:") and pid in hidden_projects:
                continue
            if pid in hidden_projects:
                if n["id"] in active_shared_targets:
                    n = {**n, "project_id": active_shared_targets[n["id"]]}
                else:
                    continue
            filtered_nodes.append(n)
        raw_nodes = filtered_nodes

    valid_ids = {n["id"] for n in raw_nodes}
    links = [
        {
            "id": e["id"],
            "source": e["source"],
            "target": e["target"],
            "type": e["type"],
            "relation_label": e.get("relation_label") or "",
            "description": e.get("description") or "",
            "props": e.get("props") if isinstance(e.get("props"), dict) else {},
        }
        for e in raw_edges
        if e["source"] in valid_ids and e["target"] in valid_ids
    ]

    # Cuenta proyectos distintos conectados a cada nodo (para distinguir contratos cross-project)
    node_projects: dict[str, set[str]] = {}
    degree: dict[str, int] = {}
    for lk in links:
        s, t = lk["source"], lk["target"]
        degree[s] = degree.get(s, 0) + 1
        degree[t] = degree.get(t, 0) + 1
        if s.startswith("project:"):
            node_projects.setdefault(t, set()).add(s[8:])
        if t.startswith("project:"):
            node_projects.setdefault(s, set()).add(t[8:])

    by_kind: dict[str, int] = {}
    cluster_stats: dict[str, dict] = {}
    nodes = []
    for n in raw_nodes:
        kind = "project" if n.get("type") == "project" else (n.get("node_kind") or n.get("type") or "use_case")
        by_kind[kind] = by_kind.get(kind, 0) + 1
        pid = n.get("project_id") or ""
        pinfo = proj_map.get(pid, {})
        meta = n.get("meta") if isinstance(n.get("meta"), dict) else {}
        meta_light = {k: v for k, v in meta.items() if k != "content"}
        if meta.get("content") or meta.get("path"):
            meta_light["has_content"] = True
        deg = degree.get(n["id"], 0)
        connected_projs = sorted(node_projects.get(n["id"], set()))
        shared = len(connected_projs) >= 2
        val = 18 if kind == "project" else (9 if shared else 5)
        nodes.append(
            {
                "id": n["id"],
                "label": n.get("label") or n["id"],
                "type": n.get("type") or "use_case",
                "node_kind": kind,
                "project_id": pid,
                "project_name": pinfo.get("name") or pid,
                "project_color": pinfo.get("color") or "#7C7CF0",
                "canonical_key": n.get("canonical_key") or "",
                "direction": n.get("direction") or "internal",
                "status": n.get("status") or "implemented",
                "env": n.get("env") or "",
                "branch": n.get("branch") or "",
                "description": n.get("description") or "",
                "meta": meta_light,
                "degree": deg,
                "val": val,
                "shared": shared,
                "global_asset": (not pid and kind in ("business_rule", "capability")),
                "connected_projects": connected_projs,
                "breaking_count": len(meta.get("breaking_changes") or []),
            }
        )
        if pid and pid in proj_map:
            cs = cluster_stats.setdefault(
                pid,
                {
                    "project_id": pid,
                    "name": pinfo.get("name") or pid,
                    "color": pinfo.get("color") or "#7C7CF0",
                    "nodes": 0,
                    "contracts": 0,
                    "connections": 0,
                },
            )
            cs["nodes"] += 1
            if kind in ("contract", "event", "package"):
                cs["contracts"] += 1
            cs["connections"] += deg

    n_count = len(nodes)
    e_count = len(links)
    density = round((2.0 * e_count) / (n_count * (n_count - 1)), 4) if n_count > 1 else 0.0
    top_clusters = sorted(cluster_stats.values(), key=lambda x: (x["connections"], x["nodes"]), reverse=True)[:6]

    return {
        "workspace_id": ws,
        "nodes": nodes,
        "links": links,
        "metrics": {
            "total_projects": by_kind.get("project", 0),
            "total_nodes": n_count,
            "total_links": e_count,
            "density": density,
            "by_kind": by_kind,
            "top_clusters": top_clusters,
        },
    }
