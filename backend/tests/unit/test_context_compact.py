"""S2S-088 paso 1: contexto compacto, tokens reales y reglas obligatorias como referencia."""
import json
import math

from app.modules.memory_graph.context_builder import (
    ContextEdgeDTO,
    ContextNodeDTO,
    ContextRequest,
    build_context,
    count_tokens,
)

PID = "shop"


def _real(res) -> int:
    data = res.model_dump(mode="json", context={"project_id": PID})
    return math.ceil(len(json.dumps(data, ensure_ascii=False, separators=(",", ":"))) / 4)


def _graph(n_contracts: int = 40):
    nodes = [ContextNodeDTO(id=f"proj:{PID}", project_id=PID, node_kind="project", type="project", label="Shop")]
    edges = []
    for i in range(n_contracts):
        nid = f"api:rest:GET:/api/items/{i}"
        nodes.append(ContextNodeDTO(
            id=nid, canonical_key=nid, project_id=PID, node_kind="contract", type="contract",
            label=f"GET /api/items/{i}", description="Devuelve el artículo " + "x" * 300,
            env="dev", branch="main", status="active", tags=["rest"],
            meta={"file": f"app/items_{i}.py", "operation_id": f"op{i}", "schema": {"type": "object", "props": list(range(30))}},
        ))
        edges.append(ContextEdgeDTO(source=f"proj:{PID}", target=nid, type="EXPOSES"))
    nodes.append(ContextNodeDTO(
        id="rule:protocol", project_id=None, node_kind="business_rule", type="business_rule", label="Protocolo",
        description="Cómo trabajar", tags=["mandatory"], meta={"mandatory": True, "path": "core-rules/00.md", "content": "R" * 5000},
    ))
    edges.append(ContextEdgeDTO(source=f"proj:{PID}", target="rule:protocol", type="GOVERNED_BY"))
    nodes.append(ContextNodeDTO(id="api:rest:GET:/other", canonical_key="api:rest:GET:/other", project_id="other",
                                node_kind="contract", label="GET /other"))
    edges.append(ContextEdgeDTO(source=f"proj:{PID}", target="api:rest:GET:/other", type="CONSUMES"))
    return nodes, edges


def test_estimated_tokens_is_the_real_size_and_max_tokens_is_respected():
    nodes, edges = _graph()
    for max_tokens in (600, 1000, 2000, 6000):
        res = build_context(nodes, edges, ContextRequest(project_id=PID, max_tokens=max_tokens, max_nodes=200))
        assert res.estimated_tokens == _real(res) == count_tokens(res, PID)
        assert res.estimated_tokens <= max_tokens
        assert res.items, "siempre llega al menos un nodo"
    small = build_context(nodes, edges, ContextRequest(project_id=PID, max_tokens=600, max_nodes=200))
    assert small.truncated


def test_compact_nodes_drop_empty_fields_heavy_meta_and_the_asked_project():
    nodes, edges = _graph(3)
    res = build_context(nodes, edges, ContextRequest(project_id=PID, max_tokens=4000))
    data = res.model_dump(mode="json", context={"project_id": PID})
    by_id = {it["node"]["id"]: it["node"] for it in data["items"]}
    n = by_id["api:rest:GET:/api/items/0"]
    assert set(n) <= {"id", "node_kind", "label", "canonical_key", "description", "meta", "direction", "project_id"}
    assert "project_id" not in n and "workspace_id" not in n and "env" not in n and "tags" not in n
    assert n["meta"] == {"file": "app/items_0.py"}
    assert len(n["description"]) <= 160 and n["description"].endswith("…")
    assert n["canonical_key"] == "api:rest:GET:/api/items/0"
    assert by_id["api:rest:GET:/other"]["project_id"] == "other"  # de otro proyecto: sí se indica
    assert all("workspace_id" not in e for e in data["edges"])
    assert all("via_cross_project" not in it or it["via_cross_project"] for it in data["items"])


def test_detail_full_keeps_every_field():
    nodes, edges = _graph(2)
    res = build_context(nodes, edges, ContextRequest(project_id=PID, max_tokens=4000))
    full = res.model_dump(mode="json", context={"full": True, "project_id": PID})
    n = next(it["node"] for it in full["items"] if it["node"]["id"] == "api:rest:GET:/api/items/0")
    assert n["project_id"] == PID and n["env"] == "dev" and n["tags"] == ["rest"]
    assert n["meta"]["operation_id"] == "op0"


def test_mandatory_rules_are_listed_once_and_only_as_reference_when_known():
    nodes, edges = _graph(2)
    unknown = build_context(nodes, edges, ContextRequest(project_id=PID, max_tokens=4000))
    known = build_context(nodes, edges, ContextRequest(project_id=PID, max_tokens=4000, known_rules=["*"]))
    by_id = build_context(nodes, edges, ContextRequest(project_id=PID, max_tokens=4000, known_rules=["rule:protocol"]))
    for res in (unknown, known, by_id):
        assert [r.id for r in res.mandatory_rules] == ["rule:protocol"]
        assert "rule:protocol" not in {it.node.id for it in res.items}
    assert len(unknown.mandatory_rules[0].excerpt) == 600
    assert known.mandatory_rules[0].excerpt == by_id.mandatory_rules[0].excerpt == ""
    rule = known.model_dump(mode="json", context={"project_id": PID})["mandatory_rules"][0]
    assert rule == {"id": "rule:protocol", "path": "core-rules/00.md"}  # ya la tiene: id y ruta bastan
    unknown_rule = unknown.model_dump(mode="json", context={"project_id": PID})["mandatory_rules"][0]
    assert unknown_rule["label"] == "Protocolo" and unknown_rule["summary"] == "Cómo trabajar" and unknown_rule["excerpt"]
    full = known.model_dump(mode="json", context={"full": True})["mandatory_rules"][0]
    assert full["label"] == "Protocolo" and "known" not in full
    assert known.estimated_tokens < unknown.estimated_tokens - 100
