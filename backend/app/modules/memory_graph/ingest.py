"""Ingesta políglota cross-project por canonical_key (Tree-sitter + Specs + CanonicalResolver)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core.context import current_workspace_id
from app.core.events import publish
from app.modules.memory_graph import canonical_resolver, repository
from app.modules.memory_graph.extractors import (
    BoundaryArtifact,
    default_engine,
    extract_asyncapi_artifacts,
    extract_openapi_artifacts,
)


class ContractDTO(BaseModel):
    """DTO compatible con API previa S2S-080."""

    canonical_key: str
    label: str
    node_kind: str = "contract"
    direction: str = "exposes"
    edge_type: str = "EXPOSES"
    description: str = ""
    meta: dict[str, Any] = Field(default_factory=dict)


class IngestIn(BaseModel):
    project_id: str
    openapi_spec: dict[str, Any] | None = None
    asyncapi_spec: dict[str, Any] | None = None
    artifacts: list[BoundaryArtifact] = Field(default_factory=list)
    direction: str = Field(default="exposes", pattern=r"^(exposes|consumes)$")
    scan_repo: bool = False
    env: str = ""
    branch: str = ""


class WebhookPushIn(BaseModel):
    project_id: str | None = None
    repository: dict[str, Any] = Field(default_factory=dict)
    ref: str = ""
    env: str = ""


def _to_contract_dto(art: BoundaryArtifact) -> ContractDTO:
    ckey = canonical_resolver.normalize_artifact_key(art)
    return ContractDTO(
        canonical_key=ckey,
        label=art.label,
        node_kind=art.node_kind,
        direction=art.direction,
        edge_type=art.edge_type,
        description=art.description,
        meta={**art.meta, "json_schema": art.json_schema},
    )


def extract_openapi_contracts(spec: dict[str, Any], *, direction: str = "exposes") -> list[ContractDTO]:
    return [_to_contract_dto(a) for a in extract_openapi_artifacts(spec, direction=direction)]


def extract_ast_contracts(repo_path: Path) -> list[ContractDTO]:
    return [_to_contract_dto(a) for a in default_engine.extract_repo(repo_path)]


def ingest_contracts(body: IngestIn) -> dict[str, Any]:
    """Ejecuta extracción políglota (OpenAPI/AsyncAPI/Protobuf/Manifiestos/Tree-sitter) y resuelve nodos canónicos."""
    ws = current_workspace_id()
    with repository.session() as conn:
        proj = repository.row(conn.execute("SELECT * FROM projects WHERE id=?", (body.project_id,)).fetchone())
        if not proj:
            raise HTTPException(404, f"Proyecto '{body.project_id}' no existe")

        artifacts: list[BoundaryArtifact] = list(body.artifacts)
        if body.openapi_spec:
            artifacts.extend(extract_openapi_artifacts(body.openapi_spec, direction=body.direction))
        if body.asyncapi_spec:
            artifacts.extend(extract_asyncapi_artifacts(body.asyncapi_spec))
        if body.scan_repo:
            artifacts.extend(default_engine.extract_repo(Path(proj["path"])))

        prune = (body.scan_repo and not body.openapi_spec and not body.asyncapi_spec and not body.artifacts)
        summary = canonical_resolver.resolve_and_persist(
            conn,
            workspace_id=ws,
            project_id=body.project_id,
            project_row=proj,
            artifacts=artifacts,
            env=body.env,
            branch=body.branch,
            prune_sync=prune,
        )
        from app.modules.memory_graph.sync import link_implementations

        summary["implements"] = link_implementations(conn)

    publish("graph.updated", {"project_id": body.project_id, "ingested": summary["contracts_detected"]})
    return summary


def webhook_push(body: WebhookPushIn) -> dict[str, Any]:
    """Receptor de webhook push/merge (GitHub/GitLab) para ingesta políglota automática."""
    pid = body.project_id
    if not pid and body.repository:
        rname = str(body.repository.get("name") or "").strip().lower()
        with repository.session() as conn:
            projs = repository.rows(conn.execute("SELECT id, name FROM projects"))
        pid = next((p["id"] for p in projs if p["id"].lower() == rname or p["name"].lower() == rname), None)
    if not pid:
        raise HTTPException(404, "No se pudo resolver el proyecto para este webhook")
    branch = body.ref.split("/")[-1] if body.ref else ""
    return ingest_contracts(IngestIn(project_id=pid, scan_repo=True, env=body.env, branch=branch))
