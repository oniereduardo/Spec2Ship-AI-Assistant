"""Pruebas E2E de Interoperabilidad Políglota Cross-Project (Tree-sitter + CanonicalResolver + MCP)."""
from __future__ import annotations

from pathlib import Path


def test_polyglot_java_spring_and_flutter_dart_e2e_via_mcp(client, tmp_path: Path):
    """Backend Java/Spring Boot expone POST /api/v1/transfers y evento tx.settled;
    app Flutter/Dart consume POST /api/v1/transfers. El grafo los conecta automáticamente
    por canonical_key y el agente consumidor inspecciona el contrato vía MCP sin leer el repo Java.
    """
    # 1. Proyecto proveedor: Java / Spring Boot
    java_repo = tmp_path / "payments_java"
    (java_repo / "src" / "main" / "java" / "com" / "acme").mkdir(parents=True)
    (java_repo / "pom.xml").write_text(
        "<project><groupId>com.acme</groupId><artifactId>payments-api</artifactId><version>1.2.0</version></project>",
        encoding="utf-8",
    )
    (java_repo / "src" / "main" / "java" / "com" / "acme" / "TransferRequest.java").write_text(
        """
        package com.acme;
        public class TransferRequest {
            @NotNull private String accountId;
            @NotNull private BigDecimal amount;
            private String currency;
        }
        """,
        encoding="utf-8",
    )
    (java_repo / "src" / "main" / "java" / "com" / "acme" / "TransferController.java").write_text(
        """
        package com.acme;
        @RestController
        @RequestMapping("/api/v1")
        public class TransferController {
            @PostMapping("/transfers")
            public TransferResponse createTransfer(@RequestBody TransferRequest req) {
                kafkaTemplate.send("tx.settled", req);
                return null;
            }
            @GetMapping("/transfers/{transferId}")
            public TransferResponse getTransfer(String transferId) {
                return null;
            }
        }
        """,
        encoding="utf-8",
    )

    # 2. Proyecto consumidor: Flutter / Dart
    dart_repo = tmp_path / "wallet_flutter"
    (dart_repo / "lib" / "data").mkdir(parents=True)
    (dart_repo / "pubspec.yaml").write_text(
        "name: wallet_flutter\nversion: 2.0.0\ndependencies:\n  crypto_core:\n    path: ../crypto_core\n",
        encoding="utf-8",
    )
    (dart_repo / "lib" / "data" / "transfer_api.dart").write_text(
        """
        class TransferApi {
          Future<void> sendTransfer(Map<String, dynamic> body) async {
            await dio.post('/api/v1/transfers', data: body);
          }
          Future<void> fetchOne(String id) async {
            await dio.get('/api/v1/transfers/$id');
          }
        }
        """,
        encoding="utf-8",
    )

    assert client.post("/api/projects", json={"id": "payments-java", "name": "Payments Java", "path": str(java_repo), "stack": "Java · Spring Boot"}).status_code == 201
    assert client.post("/api/projects", json={"id": "wallet-flutter", "name": "Wallet Flutter", "path": str(dart_repo), "stack": "Flutter · Dart"}).status_code == 201

    # Ingestar ambos repositorios
    r_java = client.post("/api/graph/ingest", json={"project_id": "payments-java", "scan_repo": True, "env": "prod", "branch": "main"})
    assert r_java.status_code == 200
    j_sum = r_java.json()
    assert j_sum["contracts_detected"] >= 4  # POST /transfers, GET /transfers/{id}, event tx.settled, maven pkg

    r_dart = client.post("/api/graph/ingest", json={"project_id": "wallet-flutter", "scan_repo": True, "env": "prod", "branch": "main"})
    assert r_dart.status_code == 200
    d_sum = r_dart.json()
    assert d_sum["cross_project_resolved"] >= 2  # POST /transfers + GET /transfers/{id} resueltos al mismo nodo!

    # Verificar que POST /api/v1/transfers existe como UN SOLO nodo canónico en el grafo
    g = client.get("/api/graph").json()
    transfer_nodes = [n for n in g["nodes"] if n.get("canonical_key") == "api:rest:POST:/api/v1/transfers"]
    assert len(transfer_nodes) == 1
    transfer_nid = transfer_nodes[0]["id"]
    transfer_edges = [(e["source"], e["type"], e["target"]) for e in g["edges"] if e["target"] == transfer_nid]
    assert ("project:payments-java", "EXPOSES", transfer_nid) in transfer_edges
    assert ("project:wallet-flutter", "CONSUMES", transfer_nid) in transfer_edges

    # 3. Verificar protocolo MCP JSON-RPC 2.0 sobre POST /api/mcp
    init_resp = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"}).json()
    assert init_resp["result"]["serverInfo"]["name"] == "spec2ship-memory-graph"

    list_resp = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}).json()
    tool_names = {t["name"] for t in list_resp["result"]["tools"]}
    assert tool_names == {"get_ecosystem_neighbors", "inspect_contract", "check_integration_compatibility"}

    # 3a. get_ecosystem_neighbors desde Flutter encuentra a Java aguas arriba
    nb_resp = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_ecosystem_neighbors", "arguments": {"project_id": "wallet-flutter", "depth": 2}},
        },
    ).json()
    assert nb_resp["result"]["isError"] is False
    nb = nb_resp["result"]["structuredContent"]
    assert any(u["project_id"] == "payments-java" for u in nb["upstream"])
    shared_keys = {c["canonical_key"] for c in nb["shared_contracts"]}
    assert "api:rest:POST:/api/v1/transfers" in shared_keys
    assert "api:rest:GET:/api/v1/transfers/{id}" in shared_keys

    # 3b. inspect_contract devuelve el JSON Schema extraído del DTO Java TransferRequest
    ic_resp = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "inspect_contract", "arguments": {"canonical_key": "api:rest:POST:/api/v1/transfers", "env": "prod"}},
        },
    ).json()
    assert ic_resp["result"]["isError"] is False
    contract = ic_resp["result"]["structuredContent"]
    assert contract["providers"] == ["payments-java"]
    assert contract["consumers"] == ["wallet-flutter"]
    assert set(contract["languages"]) >= {"java", "dart"}
    props = contract["json_schema"]["properties"]
    assert props["accountId"]["type"] == "string"
    assert props["amount"]["type"] == "number"
    assert "accountId" in contract["json_schema"]["required"]
    assert "amount" in contract["json_schema"]["required"]

    # 3c. check_integration_compatibility
    cc_resp = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "check_integration_compatibility", "arguments": {"project_id": "wallet-flutter"}},
        },
    ).json()
    compat = cc_resp["result"]["structuredContent"]
    assert compat["checked_contracts"] >= 2
    assert compat["breaking_changes"] == []


def test_breaking_change_detection_between_provider_and_consumer(client, tmp_path: Path):
    """Detecta breaking changes cuando el esquema consumido diverge del contrato OpenAPI del proveedor."""
    p1 = tmp_path / "billing_py"
    p2 = tmp_path / "web_ts"
    p1.mkdir()
    p2.mkdir()
    assert client.post("/api/projects", json={"id": "billing-py", "name": "Billing Py", "path": str(p1)}).status_code == 201
    assert client.post("/api/projects", json={"id": "web-ts", "name": "Web TS", "path": str(p2)}).status_code == 201

    # Proveedor expone POST /api/v1/invoices con amount: number y currency: string (required)
    provider_openapi = {
        "openapi": "3.0.3",
        "info": {"title": "Billing", "version": "2.0.0"},
        "paths": {
            "/api/v1/invoices": {
                "post": {
                    "summary": "Create invoice",
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "amount": {"type": "number"},
                                        "currency": {"type": "string"},
                                    },
                                    "required": ["amount", "currency"],
                                }
                            }
                        }
                    },
                    "responses": {"201": {"description": "Created"}, "422": {"description": "Validation error"}},
                }
            }
        },
    }
    assert client.post("/api/graph/ingest", json={"project_id": "billing-py", "openapi_spec": provider_openapi, "direction": "exposes"}).status_code == 200

    # Consumidor envía amount como string (type_mismatch) y legacy_code (missing_field) y omite currency (missing_required_field)
    consumer_openapi = {
        "openapi": "3.0.3",
        "info": {"title": "Web", "version": "1.0.0"},
        "paths": {
            "/api/v1/invoices": {
                "post": {
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "amount": {"type": "string"},
                                        "legacy_code": {"type": "string"},
                                    },
                                    "required": ["amount"],
                                }
                            }
                        }
                    }
                }
            }
        },
    }
    r_cons = client.post("/api/graph/ingest", json={"project_id": "web-ts", "openapi_spec": consumer_openapi, "direction": "consumes"})
    assert r_cons.status_code == 200
    assert len(r_cons.json()["breaking_changes"]) == 3

    # check_integration_compatibility vía REST y MCP reporta status == "breaking"
    compat = client.get("/api/graph/compatibility/web-ts").json()
    assert compat["status"] == "breaking"
    kinds = {b["kind"] for b in compat["breaking_changes"]}
    assert kinds == {"type_mismatch", "missing_field", "missing_required_field"}


def test_topology_excludes_hidden_projects(client, tmp_path: Path):
    """GET /api/memory-graph/topology omite proyectos deshabilitados en settings.hidden_projects."""
    a = tmp_path / "active_p"
    b = tmp_path / "disabled_p"
    a.mkdir()
    b.mkdir()
    assert client.post("/api/projects", json={"id": "active-p", "name": "Active P", "path": str(a)}).status_code == 201
    assert client.post("/api/projects", json={"id": "disabled-p", "name": "Disabled P", "path": str(b)}).status_code == 201
    assert client.post("/api/graph/sync", json={}).status_code == 200
    assert client.patch("/api/settings", json={"hidden_projects": ["disabled-p"]}).status_code == 200

    topo = client.get("/api/memory-graph/topology").json()
    pids = {n["project_id"] for n in topo["nodes"] if n["node_kind"] == "project"}
    assert "active-p" in pids
    assert "disabled-p" not in pids


def test_delete_project_cleans_private_knowledge_and_preserves_shared_contracts(client, tmp_path: Path):
    """Al eliminar un proyecto proveedor se borra su conocimiento privado, pero los contratos
    compartidos se preservan para que el consumidor reciba aviso orphaned_consumer.
    """
    prov = tmp_path / "prov_api"
    cons = tmp_path / "cons_app"
    (prov / "app").mkdir(parents=True)
    (cons / "lib").mkdir(parents=True)
    (prov / "app" / "r.py").write_text(
        'from fastapi import APIRouter\nrouter = APIRouter(prefix="/api/v1")\n'
        '@router.get("/shared-item")\ndef shared(): return {}\n'
        '@router.get("/private-only")\ndef priv(): return {}\n',
        encoding="utf-8",
    )
    (cons / "lib" / "api.dart").write_text(
        "Future<void> f() async { await dio.get('/api/v1/shared-item'); }\n",
        encoding="utf-8",
    )

    assert client.post("/api/projects", json={"id": "prov-api", "name": "Prov API", "path": str(prov)}).status_code == 201
    assert client.post("/api/projects", json={"id": "cons-app", "name": "Cons App", "path": str(cons)}).status_code == 201
    assert client.post("/api/graph/ingest", json={"project_id": "prov-api", "scan_repo": True}).status_code == 200
    assert client.post("/api/graph/ingest", json={"project_id": "cons-app", "scan_repo": True}).status_code == 200
    assert client.patch("/api/settings", json={"hidden_projects": ["prov-api"]}).status_code == 200

    res = client.delete("/api/projects/prov-api?purge_files=false")
    assert res.status_code == 200
    body = res.json()
    assert body["deleted"] == "prov-api"
    assert body["preserved_shared_nodes"] == 1

    # hidden_projects quedó limpio
    assert "prov-api" not in (client.get("/api/settings").json().get("hidden_projects") or [])

    # El endpoint privado desapareció; el compartido sobrevivió y ahora dispara warning orphaned_consumer
    g = client.get("/api/graph").json()
    keys = {n.get("canonical_key") for n in g["nodes"]}
    assert "api:rest:GET:/api/v1/private-only" not in keys
    assert "api:rest:GET:/api/v1/shared-item" in keys

    compat = client.get("/api/graph/compatibility/cons-app").json()
    assert compat["status"] == "warning"
    assert any(w["kind"] == "orphaned_consumer" and w["canonical_key"] == "api:rest:GET:/api/v1/shared-item" for w in compat["warnings"])


def test_graph_sync_includes_rules_and_skills_without_wiping_contracts(client, root, tmp_path: Path):
    """POST /api/graph/sync incorpora reglas (business_rule) y skills (capability) con GOVERNED_BY
    sin eliminar los contratos previamente ingestados.
    """
    (root / "core-rules").mkdir(parents=True, exist_ok=True)
    (root / "core-rules" / "01-demo-rule.md").write_text("# Regla Demo\nTodo endpoint valida payload.\n", encoding="utf-8")
    (root / "skills" / "demo-skill").mkdir(parents=True, exist_ok=True)
    (root / "skills" / "demo-skill" / "SKILL.md").write_text(
        "---\nname: Demo Skill\ndescription: Habilidad de prueba\n---\n# Demo Skill\n",
        encoding="utf-8",
    )

    repo = tmp_path / "svc_rules"
    (repo / "app").mkdir(parents=True)
    (repo / "app" / "api.py").write_text(
        'from fastapi import APIRouter\nrouter = APIRouter(prefix="/api/v1")\n'
        '@router.get("/ping")\ndef ping(): return {"ok": True}\n',
        encoding="utf-8",
    )
    assert client.post("/api/projects", json={"id": "svc-rules", "name": "Svc Rules", "path": str(repo)}).status_code == 201
    assert client.post("/api/graph/ingest", json={"project_id": "svc-rules", "scan_repo": True}).status_code == 200
    assert client.post("/api/graph/sync", json={"project_id": "svc-rules"}).status_code == 200

    g = client.get("/api/graph").json()
    by_id = {n["id"]: n for n in g["nodes"]}
    assert "rule:global:01-demo-rule" in by_id
    assert by_id["rule:global:01-demo-rule"]["node_kind"] == "business_rule"
    assert "cap:skill:demo-skill" in by_id
    assert by_id["cap:skill:demo-skill"]["node_kind"] == "capability"
    # Contrato previo sigue intacto tras graph/sync
    assert any(n.get("canonical_key") == "api:rest:GET:/api/v1/ping" for n in g["nodes"])
    gov = {(e["source"], e["type"], e["target"]) for e in g["edges"] if e["type"] == "GOVERNED_BY"}
    assert ("project:svc-rules", "GOVERNED_BY", "rule:global:01-demo-rule") in gov
    assert ("project:svc-rules", "GOVERNED_BY", "cap:skill:demo-skill") in gov
