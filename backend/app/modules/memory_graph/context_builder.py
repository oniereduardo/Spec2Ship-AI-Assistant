"""ContextBuilder relacional cross-project por profundidad, rol y metodología (S2S-059 · CA-12).

Opera sobre contratos de datos puros (DTOs Pydantic) completamente desacoplados del
ciclo de vida de la Session de SQLAlchemy 2, permitiendo reutilizarlo sin cambios con
AsyncSession o workers de ingesta por webhooks.
"""
from __future__ import annotations

import json
import math
from collections import deque
from typing import Any

from pydantic import BaseModel, Field, SerializationInfo, SerializerFunctionWrapHandler, model_serializer

from app.core.config import DEFAULT_METHODOLOGY_KEY, DEFAULT_WORKSPACE_ID, METHODOLOGY_CATALOG
from app.modules.memory_graph import repository


class ContextNodeDTO(BaseModel):
    id: str
    workspace_id: str = DEFAULT_WORKSPACE_ID
    canonical_key: str | None = None
    project_id: str | None = None
    type: str = "use_case"
    node_kind: str = "use_case"
    direction: str = "internal"
    env: str = ""
    branch: str = ""
    label: str = ""
    description: str = ""
    status: str = "planned"
    tags: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)


    @model_serializer(mode="wrap")
    def _compact(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo) -> dict[str, Any]:
        """S2S-088: lo que recibe el agente, sin campos vacíos ni metadatos pesados (detail=full → todo)."""
        data = handler(self)
        if _full(info):
            return data
        out: dict[str, Any] = {"id": data["id"], "node_kind": data["node_kind"], "label": data["label"]}
        ck = data.get("canonical_key")
        if ck:  # los consumidores (agentes, pruebas) la leen aunque el id la contenga
            out["canonical_key"] = ck
        # El proyecto solo si es otro distinto del consultado (el contexto ya dice de qué proyecto es)
        asked = info.context.get("project_id") if isinstance(info.context, dict) else None
        if data.get("project_id") and data["project_id"] != asked:
            out["project_id"] = data["project_id"]
        if data.get("direction") and data["direction"] != "internal":
            out["direction"] = data["direction"]
        meta = {k: v for k, v in (data.get("meta") or {}).items() if k in _META_KEEP and v not in (None, "", [], {})}
        desc = (data.get("description") or "").strip()
        # La ruta va en meta (es lo que el agente necesita para abrir el archivo): no se repite en la descripción
        for v in (meta.get("file"), meta.get("path")):
            if isinstance(v, str) and v and v in desc:
                desc = desc.replace(f"({v})", "").replace(v, "").strip(" ·:-")
        if desc:
            out["description"] = desc if len(desc) <= _DESC_MAX else desc[: _DESC_MAX - 1].rstrip() + "…"
        if meta:
            out["meta"] = meta
        return out


class ContextEdgeDTO(BaseModel):
    source: str
    target: str
    type: str
    workspace_id: str = DEFAULT_WORKSPACE_ID
    relation_label: str = ""
    description: str = ""
    props: dict[str, Any] = Field(default_factory=dict)


    @model_serializer(mode="wrap")
    def _compact(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo) -> dict[str, Any]:
        data = handler(self)
        if _full(info):
            return data
        return {k: v for k, v in data.items() if k in ("source", "target", "type") or (k != "workspace_id" and v not in ("", {}, None))}


class ContextRequest(BaseModel):
    project_id: str
    workspace_id: str = DEFAULT_WORKSPACE_ID
    role: str | None = None
    methodology_key: str | None = None
    query: str | None = None
    max_depth: int = Field(default=2, ge=1, le=3)
    max_nodes: int = Field(default=24, ge=1, le=200)
    max_tokens: int = Field(default=2000, ge=100, le=32000)
    # Reglas obligatorias que el agente ya tiene (ids, o "*" para todas): llegan como referencia, sin extracto
    known_rules: list[str] = Field(default_factory=list)
    # S2S-088: contexto por tarea: el recorrido parte de estos nodos (sus módulos) en vez de todo el proyecto
    seed_ids: list[str] = Field(default_factory=list)


class ContextItemDTO(BaseModel):
    node: ContextNodeDTO
    depth: int
    score: float
    via_cross_project: bool = False


    @model_serializer(mode="wrap")
    def _compact(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo) -> dict[str, Any]:
        data = handler(self)
        if _full(info):
            return data
        if not data.get("via_cross_project"):
            data.pop("via_cross_project", None)
        return data


class MandatoryRuleDTO(BaseModel):
    id: str
    label: str
    path: str = ""
    scope: str = "global"
    summary: str = ""
    excerpt: str = ""
    known: bool = Field(default=False, exclude=True)

    @model_serializer(mode="wrap")
    def _compact(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo) -> dict[str, Any]:
        data = handler(self)
        if _full(info):
            return data
        if self.known:  # el agente ya la tiene: basta con saber cuál es y dónde está
            data = {"id": data["id"], "path": data["path"], "scope": data["scope"] if data["scope"] != "global" else ""}
        return {k: v for k, v in data.items() if v not in ("", None)}


class ContextResponse(BaseModel):
    project_id: str
    workspace_id: str
    role: str | None = None
    methodology_key: str = DEFAULT_METHODOLOGY_KEY
    methodology: dict[str, Any] = Field(default_factory=dict)
    mandatory_rules: list[MandatoryRuleDTO] = Field(default_factory=list)
    items: list[ContextItemDTO] = Field(default_factory=list)
    edges: list[ContextEdgeDTO] = Field(default_factory=list)
    cross_project_links: list[str] = Field(default_factory=list)
    estimated_tokens: int = 0
    truncated: bool = False


_ROLE_WEIGHTS: dict[str, dict[str, float]] = {
    "architect": {"contract": 3.0, "capability": 2.5, "event": 2.5, "project": 2.0, "business_rule": 2.0, "package": 1.8},
    "pm": {"business_rule": 3.0, "use_case": 2.8, "capability": 2.5, "project": 2.0},
    "backend_dev": {"contract": 3.0, "event": 2.8, "package": 2.2, "use_case": 2.0},
    "frontend_dev": {"contract": 3.0, "use_case": 2.5, "package": 2.2},
    "mobile_dev": {"contract": 3.0, "use_case": 2.5, "package": 2.4},
    "qa_engineer": {"use_case": 3.0, "business_rule": 2.8, "contract": 2.5},
    "devops": {"project": 2.8, "package": 2.5, "event": 2.2, "contract": 2.0},
}

_CROSS_EDGE_TYPES = {"EXPOSES", "CONSUMES", "cross_project_link", "DEPENDS_ON", "depends_on"}

# S2S-088: metadatos que sí ayudan al agente (dónde está y si hay más que leer); el resto se pide con read_memory_node
_META_KEEP = ("file", "path", "files", "has_content", "scope")
_DESC_MAX = 160
_EXCERPT_MAX = 600
# Parte del presupuesto que se reserva siempre a los nodos, aunque las reglas obligatorias ocupen mucho
_MIN_ITEMS_SHARE = 0.25
# Menor que la distancia entre un grado y el siguiente (10/2 − 10/3 ≈ 1,67): la búsqueda no salta de nivel.
# El empujón es proporcional a la mejor puntuación de la búsqueda (no un factor con tope): con un factor fijo, las
# puntuaciones altas (≈9-11 en proyectos pequeños) llegaban todas al tope y la consulta dejaba de ordenar.
_SEEDED_BOOST_MAX = 1.5


def _full(info: SerializationInfo) -> bool:
    return bool(isinstance(info.context, dict) and info.context.get("full"))


def count_tokens(obj: Any, project_id: str | None = None) -> int:
    """Tokens aproximados de lo que se envía (JSON compacto, ≈ 4 caracteres por token)."""
    if isinstance(obj, BaseModel):
        obj = obj.model_dump(mode="json", context={"project_id": project_id})
    return math.ceil(len(json.dumps(obj, ensure_ascii=False, separators=(",", ":"))) / 4)


def _knows(req: "ContextRequest", rule_id: str) -> bool:
    return "*" in req.known_rules or rule_id in req.known_rules


def _is_mandatory_rule(node: ContextNodeDTO, project_id: str) -> bool:
    if node.node_kind != "business_rule":
        return False
    if node.meta.get("mandatory") is True:
        return True
    if "mandatory" in (node.tags or []):
        return True
    if node.project_id == project_id:
        return True
    return False


def _strip_heavy_meta(node: ContextNodeDTO) -> ContextNodeDTO:
    if "content" not in node.meta:
        return node
    light_meta = {k: v for k, v in node.meta.items() if k != "content"}
    light_meta["has_content"] = True
    return node.model_copy(update={"meta": light_meta})


def _score_node(
    node: ContextNodeDTO,
    depth: int,
    *,
    role: str | None,
    methodology_key: str,
    via_cross: bool,
    project_id: str = "",
) -> float:
    base = 10.0 / (depth + 1)
    if _is_mandatory_rule(node, project_id):
        base += 12.0
    if via_cross:
        base += 2.5
    if node.direction in ("exposes", "consumes"):
        base += 1.5
    if role and role in _ROLE_WEIGHTS:
        base += _ROLE_WEIGHTS[role].get(node.node_kind, 0.5)
    if methodology_key == "enterprise_hybrid" and node.node_kind in ("contract", "event", "business_rule"):
        base += 1.5
    elif methodology_key == "spec_driven" and node.node_kind in ("use_case", "business_rule", "contract"):
        base += 1.0
    return round(base, 3)


def build_context(
    nodes: list[ContextNodeDTO],
    edges: list[ContextEdgeDTO],
    req: ContextRequest,
) -> ContextResponse:
    """Construye contexto relacional cross-project (1er y 2do grado) puramente sobre DTOs."""
    mkey = req.methodology_key or DEFAULT_METHODOLOGY_KEY
    methodology = METHODOLOGY_CATALOG.get(mkey, METHODOLOGY_CATALOG[DEFAULT_METHODOLOGY_KEY])

    ws_nodes = {n.id: n for n in nodes if n.workspace_id == req.workspace_id}
    ws_edges = [e for e in edges if e.workspace_id == req.workspace_id and e.source in ws_nodes and e.target in ws_nodes]

    # Índice de adyacencia no dirigido para recorrer vecinos de 1er y 2do grado
    adj: dict[str, list[tuple[str, ContextEdgeDTO]]] = {nid: [] for nid in ws_nodes}
    for e in ws_edges:
        adj[e.source].append((e.target, e))
        adj[e.target].append((e.source, e))

    # Agrupar nodos que comparten la misma canonical_key entre proyectos
    by_canonical: dict[str, list[str]] = {}
    for n in ws_nodes.values():
        if n.canonical_key:
            by_canonical.setdefault(n.canonical_key, []).append(n.id)

    # Semillas: todos los nodos del proyecto solicitado
    seeded = bool([nid for nid in req.seed_ids if nid in ws_nodes])
    seeds = [nid for nid in req.seed_ids if nid in ws_nodes] or [
        nid for nid, n in ws_nodes.items() if n.project_id == req.project_id or nid == f"project:{req.project_id}"
    ]
    visited: dict[str, tuple[int, bool]] = {}
    queue: deque[tuple[str, int, bool]] = deque()
    for s in seeds:
        visited[s] = (0, False)
        queue.append((s, 0, False))

    while queue:
        cur, depth, via_cross = queue.popleft()
        if depth >= req.max_depth:
            continue
        cur_node = ws_nodes[cur]
        # 1. Vecinos por aristas (priorizando EXPOSES / CONSUMES / DEPENDS_ON)
        # No rebotar desde reglas/skills compartidos hacia otros proyectos por GOVERNED_BY.
        for nxt, edge in adj.get(cur, []):
            # Contexto por tarea: el proyecto solo aporta sus reglas y skills; por él no se llega a todos sus
            # contratos y módulos (los relevantes llegan por las dependencias de los módulos de la tarea)
            if seeded and cur_node.node_kind == "project" and edge.type != "GOVERNED_BY":
                continue
            if edge.type == "GOVERNED_BY" and cur_node.node_kind in ("business_rule", "capability"):
                nxt_node = ws_nodes[nxt]
                if nxt_node.project_id != req.project_id:
                    continue
            # Cruza de proyecto si el vecino es de otro proyecto o la arista lo es por definición; un depends_on o un
            # EXPOSES dentro del mismo proyecto no lo es (antes sumaba como cross-project y desordenaba el ranking)
            nxt_project = ws_nodes[nxt].project_id
            nxt_cross = via_cross or nxt_project not in (None, req.project_id) or (
                edge.type in _CROSS_EDGE_TYPES and cur_node.project_id not in (None, req.project_id)
            ) or edge.type == "cross_project_link"
            if nxt not in visited or visited[nxt][0] > depth + 1:
                visited[nxt] = (depth + 1, nxt_cross)
                queue.append((nxt, depth + 1, nxt_cross))
        # 2. Enlace implícito por canonical_key compartida entre proyectos
        if cur_node.canonical_key:
            for peer in by_canonical.get(cur_node.canonical_key, []):
                if peer != cur and (peer not in visited or visited[peer][0] > depth + 1):
                    visited[peer] = (depth + 1, True)
                    queue.append((peer, depth + 1, True))

    hybrid_boost: dict[str, float] = {}
    if req.query and req.query.strip():
        from app.modules.memory_graph.hybrid_search import hybrid_search_nodes

        hs = hybrid_search_nodes(
            [n.model_dump() for n in ws_nodes.values()],
            [e.model_dump() for e in ws_edges],
            req.query.strip(),
            project_id=req.project_id,
            role=req.role,
            limit=max(40, req.max_nodes * 2),
        )
        for item in hs["items"]:
            hybrid_boost[item["id"]] = float(item["score"])
    top_boost = max((v for v in hybrid_boost.values() if v > 0), default=1.0)

    mandatory_rules_out: list[MandatoryRuleDTO] = []
    other_candidates: list[ContextItemDTO] = []
    for nid, (depth, via_cross) in visited.items():
        raw_node = ws_nodes[nid]
        score = _score_node(
            raw_node,
            depth,
            role=req.role,
            methodology_key=mkey,
            via_cross=via_cross,
            project_id=req.project_id,
        )
        if nid in hybrid_boost:
            # En modo tarea la cercanía a sus módulos manda; la búsqueda solo ordena dentro de cada nivel
            boost = _SEEDED_BOOST_MAX * hybrid_boost[nid] / top_boost if seeded else hybrid_boost[nid]
            score = round(score + boost, 3)
        light_node = _strip_heavy_meta(raw_node)
        item = ContextItemDTO(node=light_node, depth=depth, score=score, via_cross_project=via_cross)
        if _is_mandatory_rule(raw_node, req.project_id):
            raw_content = str(raw_node.meta.get("content") or "").strip()
            mandatory_rules_out.append(
                MandatoryRuleDTO(
                    id=raw_node.id,
                    label=raw_node.label,
                    path=str(raw_node.meta.get("path") or ""),
                    scope=str(raw_node.meta.get("scope") or ("project" if raw_node.project_id else "global")),
                    summary=raw_node.description,
                    # Si el agente ya tiene la regla (known_rules), basta la referencia; si no, un extracto acotado
                    excerpt="" if _knows(req, raw_node.id) else raw_content[:_EXCERPT_MAX],
                    known=_knows(req, raw_node.id),
                )
            )
        else:
            other_candidates.append(item)

    mandatory_rules_out.sort(key=lambda r: r.id)
    other_candidates.sort(key=lambda it: (-it.score, it.depth, it.node.id))

    # S2S-088: las reglas obligatorias van solo en `mandatory_rules` (antes se repetían como nodos) y nunca se
    # desplazan. El presupuesto `max_tokens` es para la respuesta entera: lo que queda tras el esqueleto y las
    # reglas es para los nodos, con un mínimo garantizado.
    skeleton = ContextResponse(
        project_id=req.project_id, workspace_id=req.workspace_id, role=req.role, methodology_key=mkey,
        methodology=methodology, mandatory_rules=mandatory_rules_out, truncated=True, estimated_tokens=99999,
    )
    overhead = count_tokens(skeleton, req.project_id)
    items_budget = max(req.max_tokens - overhead, int(req.max_tokens * _MIN_ITEMS_SHARE))

    selected: list[ContextItemDTO] = []
    used_tokens = 0
    truncated = False
    for it in other_candidates:
        if len(selected) >= req.max_nodes:
            truncated = True
            break
        tok = count_tokens(it, req.project_id)
        if selected and used_tokens + tok > items_budget:
            truncated = True
            continue
        selected.append(it)
        used_tokens += tok

    def assemble(chosen: list[ContextItemDTO], cut: bool) -> ContextResponse:
        ids = {it.node.id for it in chosen}
        res = ContextResponse(
            project_id=req.project_id,
            workspace_id=req.workspace_id,
            role=req.role,
            methodology_key=mkey,
            methodology=methodology,
            mandatory_rules=mandatory_rules_out,
            items=chosen,
            edges=[e for e in ws_edges if e.source in ids and e.target in ids],
            cross_project_links=sorted({
                it.node.project_id for it in chosen
                if it.node.project_id and it.node.project_id != req.project_id
            }),
            truncated=cut,
        )
        # Tokens reales de lo que se envía (el campo cuenta con su propio valor: se fija en dos pasos)
        res.estimated_tokens = count_tokens(res, req.project_id)
        res.estimated_tokens = count_tokens(res, req.project_id)
        return res

    res = assemble(selected, truncated)
    # Las aristas entre los nodos elegidos no entran en el cálculo por nodo: si con ellas se pasa del máximo, se
    # quitan los nodos menos relevantes (siempre queda al menos uno)
    while res.estimated_tokens > req.max_tokens and len(selected) > 1:
        selected = selected[:-1]
        res = assemble(selected, True)
    return res


def build_context_from_db(req: ContextRequest) -> ContextResponse:
    """Carga DTOs desde repository.py y delega la lógica pura a `build_context`."""
    with repository.session() as conn:
        raw_nodes = repository.rows(
            conn.execute("SELECT * FROM graph_nodes WHERE workspace_id=?", (req.workspace_id,))
        )
        raw_edges = repository.rows(
            conn.execute("SELECT * FROM graph_edges WHERE workspace_id=?", (req.workspace_id,))
        )
        proj = repository.row(
            conn.execute("SELECT methodology_key FROM projects WHERE id=?", (req.project_id,)).fetchone()
        )
    if not req.methodology_key and proj and proj.get("methodology_key"):
        req = req.model_copy(update={"methodology_key": proj["methodology_key"]})

    node_dtos = [
        ContextNodeDTO(
            id=n["id"],
            workspace_id=n.get("workspace_id") or DEFAULT_WORKSPACE_ID,
            canonical_key=n.get("canonical_key"),
            project_id=n.get("project_id"),
            type=n.get("type") or "use_case",
            node_kind=n.get("node_kind") or "use_case",
            direction=n.get("direction") or "internal",
            env=n.get("env") or "",
            branch=n.get("branch") or "",
            label=n.get("label") or "",
            description=n.get("description") or "",
            status=n.get("status") or "planned",
            tags=n.get("tags") if isinstance(n.get("tags"), list) else [],
            meta=n.get("meta") if isinstance(n.get("meta"), dict) else {},
        )
        for n in raw_nodes
    ]
    edge_dtos = [
        ContextEdgeDTO(
            source=e["source"],
            target=e["target"],
            type=e["type"],
            workspace_id=e.get("workspace_id") or DEFAULT_WORKSPACE_ID,
            relation_label=e.get("relation_label") or "",
            description=e.get("description") or "",
            props=e.get("props") if isinstance(e.get("props"), dict) else {},
        )
        for e in raw_edges
    ]
    return build_context(node_dtos, edge_dtos, req)
