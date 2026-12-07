# Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved. Commercial Enterprise License required.
"""Gate de evaluación Apache AGE + pgvector y motor de consultas acotadas (S2S-082)."""
from __future__ import annotations

import re
import time
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.context import current_workspace_id
from app.db import is_postgresql
from app.modules.memory_graph import hybrid_search, mcp_server, repository

# Detecta *sentencias* Cypher/SQL de escritura, no palabras sueltas: «update user profile», «create order» o
# «delete account» son búsquedas legítimas (el texto nunca se ejecuta: las operaciones van por SQL parametrizado),
# pero «MATCH (n) DELETE n» o «DROP TABLE users» se rechazan como pide CA-01 (S2S-082, auditoría QA Hallazgo 4).
_WRITE_STATEMENT_RE = re.compile(
    r"|".join(
        (
            r"\b(?:optional\s+)?match\s*\(",                   # patrón de nodo Cypher: MATCH (n)…
            r"\b(?:merge|create)\s*\(",                         # CREATE (n:…) / MERGE (…)
            r"\bdetach\s+delete\b",
            r"\bset\s+\w+\.\w+\s*\+?=",                         # SET n.prop = …
            r"\bremove\s+\w+[.:]\w+",                           # REMOVE n.prop / n:Label
            r"\bcall\s+\w+(?:\.\w+)+\s*\(",                     # CALL db.proc(…)
            r"\binsert\s+into\b",
            r"\bupdate\s+\w+\s+set\b",
            r"\bdelete\s+from\b",
            r"\btruncate\s+table\b",
            r"\b(?:create|drop|alter)\s+(?:table|database|schema|index|graph|extension|role|user|view|constraint)\b",
            r"\b(?:grant|revoke)\s+(?:all|select|insert|update|delete|usage|create)\b",
        )
    ),
    re.IGNORECASE,
)

PLATFORM_MATRIX: list[dict[str, Any]] = [
    {
        "platform": "macOS (Homebrew postgresql@16)",
        "pg_trgm": "bundled",
        "unaccent": "bundled",
        "pgvector": "brew install pgvector (compila/instala contra postgresql@16)",
        "apache_age": "compilación desde fuente (PGXS) o contenedor Docker pg16+age",
        "recommended_mvp_strategy": "SQL relacional + CTE recursivo + RRF híbrido portable; activar pgvector solo si el corpus supera 50k nodos",
    },
    {
        "platform": "Linux (Debian/Ubuntu postgresql-16)",
        "pg_trgm": "bundled",
        "unaccent": "bundled",
        "pgvector": "apt install postgresql-16-pgvector",
        "apache_age": "paquete oficial / imagen docker apache/age:PG16_latest",
        "recommended_mvp_strategy": "pgvector HNSW (m=16, ef_construction=64) para búsqueda semántica; AGE opcional para >5 saltos",
    },
    {
        "platform": "Docker / Cloud Managed (RDS, Cloud SQL, Supabase)",
        "pg_trgm": "disponible",
        "unaccent": "disponible",
        "pgvector": "soportado nativamente en PG16",
        "apache_age": "soporte parcial (requiere imagen dedicada en managed DBs)",
        "recommended_mvp_strategy": "pgvector habilitable vía migración incremental; mantener CTE acotado para portabilidad cloud",
    },
]

EMBEDDING_PROFILES: list[dict[str, Any]] = [
    {
        "profile": "local_compact",
        "model": "BAAI/bge-small-en-v1.5 (o intfloat/multilingual-e5-small)",
        "dimensions": 384,
        "storage_per_10k_nodes_mb": 15.0,
        "estimated_cost_usd_per_1m_tokens": 0.0,
        "notes": "Ejecución 100% local sin salida a red; ideal para entornos air-gapped.",
    },
    {
        "profile": "ollama_local",
        "model": "nomic-embed-text",
        "dimensions": 768,
        "storage_per_10k_nodes_mb": 30.0,
        "estimated_cost_usd_per_1m_tokens": 0.0,
        "notes": "Buen balance español/inglés para código y specs técnicas en local.",
    },
    {
        "profile": "cloud_api",
        "model": "text-embedding-3-small",
        "dimensions": 1536,
        "storage_per_10k_nodes_mb": 60.0,
        "estimated_cost_usd_per_1m_tokens": 0.02,
        "notes": "Requiere conectividad externa; usar solo con política de privacidad aprobada.",
    },
    {
        "profile": "portable_fallback_active",
        "model": "hashed-trigram-cosine-256d (activo sin extensiones)",
        "dimensions": 256,
        "storage_per_10k_nodes_mb": 0.0,
        "estimated_cost_usd_per_1m_tokens": 0.0,
        "notes": "Motor determinista en memoria usado por hybrid_search cuando pgvector no está instalado.",
    },
]


class BoundedGraphQuery(BaseModel):
    """Interfaz acotada de consultas sobre el grafo (prohíbe Cypher libre y mutaciones)."""

    operation: Literal["neighbors", "shortest_contracts", "hybrid_search"] = "neighbors"
    project_id: str | None = None
    query: str = ""
    depth: int = Field(default=2, ge=1, le=3)
    limit: int = Field(default=25, ge=1, le=100)
    filter_expression: str = ""


def _inspect_pg_extensions() -> dict[str, Any]:
    engine = "postgresql" if is_postgresql() else "sqlite"
    extensions: dict[str, dict[str, Any]] = {}
    pg_version = ""
    with repository.session() as conn:
        if is_postgresql():
            ver_row = conn.execute("SELECT version()").fetchone()
            pg_version = str(ver_row[0]) if ver_row else ""
            ext_rows = repository.rows(
                conn.execute(
                    "SELECT name, default_version, installed_version "
                    "FROM pg_available_extensions "
                    "WHERE name IN ('vector', 'age', 'pg_trgm', 'unaccent') ORDER BY name"
                )
            )
            for r in ext_rows:
                extensions[r["name"]] = {
                    "available": True,
                    "default_version": r.get("default_version"),
                    "installed": bool(r.get("installed_version")),
                    "installed_version": r.get("installed_version"),
                }
        for name in ("vector", "age", "pg_trgm", "unaccent"):
            extensions.setdefault(
                name,
                {"available": False, "default_version": None, "installed": False, "installed_version": None},
            )
    return {"db_engine": engine, "pg_version": pg_version, "extensions": extensions}


def evaluate_extensions_gate(workspace_id: str | None = None) -> dict[str, Any]:
    """Ejecuta el Gate reproducible de Apache AGE + pgvector con mediciones reales de latencia."""
    ws = workspace_id or current_workspace_id()
    pg_info = _inspect_pg_extensions()

    # Benchmark real sobre los datos actuales del workspace
    t0 = time.perf_counter()
    with repository.session() as conn:
        node_row = conn.execute("SELECT COUNT(*) FROM graph_nodes WHERE workspace_id=?", (ws,)).fetchone()
        edge_row = conn.execute("SELECT COUNT(*) FROM graph_edges WHERE workspace_id=?", (ws,)).fetchone()
        sample_proj = conn.execute("SELECT id FROM projects WHERE workspace_id=? ORDER BY id LIMIT 1", (ws,)).fetchone()
        n_nodes = int(node_row[0]) if node_row else 0
        n_edges = int(edge_row[0]) if edge_row else 0
    count_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    t1 = time.perf_counter()
    if sample_proj:
        mcp_server.get_ecosystem_neighbors(str(sample_proj[0]), depth=2, workspace_id=ws)
    traversal_2hop_ms = round((time.perf_counter() - t1) * 1000.0, 2)

    t2 = time.perf_counter()
    hs = hybrid_search.hybrid_search_graph(
        "api contract",
        workspace_id=ws,
        project_id=str(sample_proj[0]) if sample_proj else None,
        limit=10,
    )
    hybrid_ms = round((time.perf_counter() - t2) * 1000.0, 2)

    exts = pg_info["extensions"]
    age_ready = bool(exts["age"]["installed"])
    vec_ready = bool(exts["vector"]["installed"])

    decision = {
        "activate_apache_age": age_ready,
        "activate_pgvector": vec_ready,
        "verdict": (
            "Extensiones nativas listas"
            if (age_ready and vec_ready)
            else (
                "Mantener motor SQL relacional + búsqueda híbrida RRF portable "
                f"(latencia medida: {hybrid_ms} ms búsqueda híbrida, {traversal_2hop_ms} ms recorrido 2 saltos, "
                "sin extensiones nativas)"
            )
        ),
        "thresholds_for_adoption": {
            "pgvector_node_threshold": 10000,
            "age_depth_threshold": 4,
            "current_nodes": n_nodes,
            "current_edges": n_edges,
        },
    }

    return {
        "workspace_id": ws,
        **pg_info,
        "benchmarks": {
            "nodes": n_nodes,
            "edges": n_edges,
            "count_ms": count_ms,
            "traversal_2hop_ms": traversal_2hop_ms,
            "hybrid_search_ms": hybrid_ms,
            "active_vector_backend": hs["vector_backend"],
        },
        "platform_matrix": PLATFORM_MATRIX,
        "embedding_profiles": EMBEDDING_PROFILES,
        "bounded_query_policy": {
            "raw_cypher_allowed": False,
            "max_depth": 3,
            "max_limit": 100,
            "read_only": True,
        },
        "decision": decision,
    }


def run_bounded_query(body: BoundedGraphQuery, workspace_id: str | None = None) -> dict[str, Any]:
    """Ejecuta una consulta acotada de solo lectura rechazando cualquier mutación o Cypher libre."""
    ws = workspace_id or current_workspace_id()
    for text in (body.filter_expression, body.query):
        if text and _WRITE_STATEMENT_RE.search(text):
            raise HTTPException(400, "Consulta rechazada: solo se permiten operaciones de lectura acotadas")

    if body.operation == "neighbors":
        if not body.project_id:
            raise HTTPException(400, "La operación 'neighbors' requiere project_id")
        data = mcp_server.get_ecosystem_neighbors(body.project_id, depth=body.depth, workspace_id=ws)
        return {"operation": "neighbors", "bounded": True, "result": data}

    if body.operation == "hybrid_search":
        q = body.query.strip()
        if len(q) < 2:
            raise HTTPException(400, "La operación 'hybrid_search' requiere una consulta de al menos 2 caracteres")
        data = hybrid_search.hybrid_search_graph(
            q,
            workspace_id=ws,
            project_id=body.project_id,
            limit=body.limit,
        )
        return {"operation": "hybrid_search", "bounded": True, "result": data}

    # shortest_contracts: contratos compartidos (EXPOSES + CONSUMES) en el workspace
    with repository.session() as conn:
        nodes = repository.rows(
            conn.execute(
                "SELECT id, canonical_key, label, node_kind, direction, project_id "
                "FROM graph_nodes WHERE workspace_id=? AND node_kind IN ('contract','event','package') LIMIT ?",
                (ws, body.limit),
            )
        )
    return {"operation": "shortest_contracts", "bounded": True, "count": len(nodes), "result": nodes}


router = APIRouter(prefix="/api/enterprise/federation", tags=["enterprise"])


@router.get("/extensions-gate")
def get_extensions_gate() -> dict[str, Any]:
    return evaluate_extensions_gate()


@router.post("/query")
def post_bounded_query(body: BoundedGraphQuery) -> dict[str, Any]:
    return run_bounded_query(body)
