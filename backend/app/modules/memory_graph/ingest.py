"""Extractores AST/OpenAPI e ingesta automática cross-project por canonical_key (S2S-080)."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core.context import current_workspace_id
from app.core.events import publish
from app.db.models import normalize_canonical_key
from app.modules.memory_graph import repository
from app.modules.memory_graph.sync import node_id_project

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
JS_API_RE = re.compile(
    r"""\bapi\.(get|post|put|patch|del)\(\s*['"`](/api/[^'"`?${}\s]+)['"`]""",
    re.IGNORECASE,
)
JS_FETCH_RE = re.compile(
    r"""\bfetch\(\s*['"`](/api/[^'"`?${}\s]+)['"`]""",
    re.IGNORECASE,
)
SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "dist", "build",
    "__pycache__", ".pytest_cache", "tests", "test", "__tests__", "fixtures",
}
_FASTAPI_RECEIVERS = {"router", "app", "application", "api_router"}


class ContractDTO(BaseModel):
    canonical_key: str
    label: str
    node_kind: str = "contract"
    direction: str = "exposes"  # exposes | consumes
    edge_type: str = "EXPOSES"  # EXPOSES | CONSUMES
    description: str = ""
    meta: dict[str, Any] = Field(default_factory=dict)


class IngestIn(BaseModel):
    project_id: str
    openapi_spec: dict[str, Any] | None = None
    direction: str = Field(default="exposes", pattern=r"^(exposes|consumes)$")
    scan_repo: bool = False
    env: str = ""
    branch: str = ""


class WebhookPushIn(BaseModel):
    project_id: str | None = None
    repository: dict[str, Any] = Field(default_factory=dict)
    ref: str = ""
    env: str = ""


def _norm_api_path(path: str) -> str:
    p = "/" + str(path or "").strip().lstrip("/")
    p = re.sub(r"\{[^}]+\}", "{id}", p)
    return p.rstrip("/") or "/"


def extract_openapi_contracts(
    spec: dict[str, Any],
    *,
    direction: str = "exposes",
) -> list[ContractDTO]:
    """Extrae contratos REST canónicos desde un documento OpenAPI 3.x / Swagger 2.x."""
    paths = spec.get("paths") or {}
    if not isinstance(paths, dict):
        return []
    out: list[ContractDTO] = []
    seen: set[str] = set()
    edge_type = "EXPOSES" if direction == "exposes" else "CONSUMES"
    for raw_path, ops in paths.items():
        if not isinstance(ops, dict):
            continue
        norm_p = _norm_api_path(raw_path)
        for method, op in ops.items():
            ml = str(method).lower()
            if ml not in HTTP_METHODS or not isinstance(op, dict):
                continue
            mu = ml.upper()
            ckey = normalize_canonical_key(f"api:rest:{mu}:{norm_p}")
            if ckey in seen:
                continue
            seen.add(ckey)
            out.append(
                ContractDTO(
                    canonical_key=ckey,
                    label=f"{mu} {norm_p}",
                    node_kind="contract",
                    direction=direction,
                    edge_type=edge_type,
                    description=str(op.get("summary") or op.get("description") or "").strip()[:240],
                    meta={"source": "openapi", "method": mu, "path": norm_p},
                )
            )
    return out


def extract_ast_contracts(repo_path: Path) -> list[ContractDTO]:
    """Extrae contratos expuestos (FastAPI AST) y consumidos (JS/TS api.*/fetch) del repositorio."""
    root = Path(repo_path)
    if not root.is_dir():
        return []
    out: list[ContractDTO] = []
    seen: set[tuple[str, str]] = set()

    def _add(method: str, path: str, direction: str, rel_file: str) -> None:
        mu = "DELETE" if method.upper() == "DEL" else method.upper()
        norm_p = _norm_api_path(path)
        ckey = normalize_canonical_key(f"api:rest:{mu}:{norm_p}")
        edge_type = "EXPOSES" if direction == "exposes" else "CONSUMES"
        key = (ckey, edge_type)
        if key in seen:
            return
        seen.add(key)
        out.append(
            ContractDTO(
                canonical_key=ckey,
                label=f"{mu} {norm_p}",
                node_kind="contract",
                direction=direction,
                edge_type=edge_type,
                description=f"Detectado en {rel_file}",
                meta={"source": "ast", "file": rel_file, "method": mu, "path": norm_p},
            )
        )

    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts) or not path.is_file():
            continue
        suf = path.suffix.lower()
        name_l = path.name.lower()
        if name_l.startswith("test_") or ".test." in name_l or ".spec." in name_l:
            continue
        rel = path.relative_to(root).as_posix()
        if suf == ".py":
            try:
                src = path.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(src)
            except (OSError, SyntaxError):
                continue
            prefix = ""
            for node in tree.body:
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                    fn = node.value.func
                    if isinstance(fn, ast.Name) and fn.id == "APIRouter":
                        for kw in node.value.keywords:
                            if kw.arg == "prefix" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                                prefix = kw.value.value
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    attr = node.func.attr.lower()
                    recv = node.func.value.id.lower() if isinstance(node.func.value, ast.Name) else ""
                    if recv not in _FASTAPI_RECEIVERS:
                        continue
                    if attr in HTTP_METHODS and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                        raw_route = node.args[0].value
                        if raw_route.startswith("/api/") or prefix.startswith("/api"):
                            full = raw_route if raw_route.startswith("/api") else f"{prefix}{raw_route}"
                            _add(attr, full, "exposes", rel)
        elif suf in (".js", ".jsx", ".ts", ".tsx"):
            try:
                src = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in JS_API_RE.finditer(src):
                _add(m.group(1), m.group(2), "consumes", rel)
            for m in JS_FETCH_RE.finditer(src):
                _add("GET", m.group(1), "consumes", rel)

    return out


def ingest_contracts(body: IngestIn) -> dict[str, Any]:
    """Ejecuta extracción OpenAPI/AST y resuelve nodos canónicos cross-project en graph_nodes/graph_edges."""
    ws = current_workspace_id()
    with repository.session() as conn:
        proj = repository.row(conn.execute("SELECT * FROM projects WHERE id=?", (body.project_id,)).fetchone())
        if not proj:
            raise HTTPException(404, f"Proyecto '{body.project_id}' no existe")

        contracts: list[ContractDTO] = []
        if body.openapi_spec:
            contracts.extend(extract_openapi_contracts(body.openapi_spec, direction=body.direction))
        if body.scan_repo:
            contracts.extend(extract_ast_contracts(Path(proj["path"])))

        ts = repository.now()
        pnode = node_id_project(body.project_id)
        conn.execute(
            "INSERT INTO graph_nodes(id,workspace_id,canonical_key,type,node_kind,direction,project_id,label,description,status,tags,meta,source,updated_at) "
            "VALUES(?,?,?,'project','project','internal',?,?,?,'implemented','[]',?,'sync',?) "
            "ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at",
            (pnode, ws, f"proj:{body.project_id}", body.project_id, proj["name"], proj.get("description") or "",
             json.dumps({"path": proj["path"]}), ts),
        )

        nodes_upserted = 0
        edges_upserted = 0
        live_edges: set[tuple[str, str]] = set()
        for c in contracts:
            # Resolver si ya existe un nodo con la misma canonical_key en este workspace (cross-project!)
            existing = repository.row(
                conn.execute(
                    "SELECT id FROM graph_nodes WHERE workspace_id=? AND canonical_key=?",
                    (ws, c.canonical_key),
                ).fetchone()
            )
            if existing:
                nid = existing["id"]
            else:
                nid = f"canonical:{c.canonical_key}"
                conn.execute(
                    "INSERT INTO graph_nodes(id,workspace_id,canonical_key,type,node_kind,direction,env,branch,project_id,label,description,status,tags,meta,source,updated_at) "
                    "VALUES(?,?,?,'use_case',?,?,?,?,?,?,?,'implemented','[]',?,'sync',?) "
                    "ON CONFLICT(id) DO UPDATE SET label=excluded.label, updated_at=excluded.updated_at",
                    (nid, ws, c.canonical_key, c.node_kind, c.direction, body.env, body.branch,
                     body.project_id, c.label, c.description, json.dumps(c.meta, ensure_ascii=False), ts),
                )
                nodes_upserted += 1

            conn.execute(
                "INSERT INTO graph_edges(workspace_id,source,target,type,relation_label,origin,props,updated_at) "
                "VALUES(?,?,?,?,?,'sync',?,?) "
                "ON CONFLICT(workspace_id,source,target,type) DO UPDATE SET updated_at=excluded.updated_at",
                (ws, pnode, nid, c.edge_type, c.label, json.dumps({"env": body.env, "branch": body.branch}), ts),
            )
            live_edges.add((nid, c.edge_type))
            edges_upserted += 1

        if body.scan_repo and not body.openapi_spec:
            old_edges = repository.rows(
                conn.execute(
                    "SELECT id, target, type FROM graph_edges WHERE workspace_id=? AND source=? AND origin='sync' AND type IN ('EXPOSES','CONSUMES')",
                    (ws, pnode),
                )
            )
            stale_ids = [e["id"] for e in old_edges if (e["target"], e["type"]) not in live_edges]
            for eid in stale_ids:
                conn.execute("DELETE FROM graph_edges WHERE id=?", (eid,))
            if stale_ids:
                conn.execute(
                    "DELETE FROM graph_nodes WHERE workspace_id=? AND source='sync' AND node_kind='contract' "
                    "AND NOT EXISTS (SELECT 1 FROM graph_edges WHERE source=graph_nodes.id OR target=graph_nodes.id)",
                    (ws,),
                )

    publish("graph.updated", {"project_id": body.project_id, "ingested": len(contracts)})
    return {
        "project_id": body.project_id,
        "workspace_id": ws,
        "contracts_detected": len(contracts),
        "nodes_created": nodes_upserted,
        "edges_upserted": edges_upserted,
    }


def webhook_push(body: WebhookPushIn) -> dict[str, Any]:
    """Receptor de webhook push (GitHub/GitLab) para ingesta automática cross-project."""
    pid = body.project_id
    if not pid and body.repository:
        rname = str(body.repository.get("name") or "").strip().lower()
        with repository.session() as conn:
            projs = repository.rows(conn.execute("SELECT id, name FROM projects"))
        match = next((p["id"] for p in projs if p["id"].lower() == rname or p["name"].lower() == rname), None)
        pid = match
    if not pid:
        raise HTTPException(404, "No se pudo resolver el proyecto para este webhook")
    branch = body.ref.split("/")[-1] if body.ref else ""
    return ingest_contracts(IngestIn(project_id=pid, scan_repo=True, env=body.env, branch=branch))
