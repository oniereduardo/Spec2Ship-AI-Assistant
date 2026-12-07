"""Extractores de especificaciones estándar (OpenAPI, AsyncAPI, Protobuf, JSON Schema) y manifiestos."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import yaml

from .base import BaseExtractor, BoundaryArtifact, should_skip_path

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


def _load_structured(path: Path) -> dict[str, Any] | None:
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore")
        if path.suffix.lower() == ".json":
            data = json.loads(raw)
        else:
            data = yaml.safe_load(raw)
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001
        return None


def _resolve_ref(spec: dict[str, Any], schema: Any, _depth: int = 0) -> dict[str, Any]:
    if not isinstance(schema, dict) or _depth > 4:
        return {}
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/"):
        cur: Any = spec
        for part in ref[2:].split("/"):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if isinstance(cur, dict):
            return _resolve_ref(spec, cur, _depth + 1)
    out = dict(schema)
    if isinstance(out.get("properties"), dict) and _depth < 3:
        out["properties"] = {
            k: (_resolve_ref(spec, v, _depth + 1) if isinstance(v, dict) and "$ref" in v else v)
            for k, v in out["properties"].items()
        }
    if isinstance(out.get("items"), dict) and "$ref" in out["items"] and _depth < 3:
        out["items"] = _resolve_ref(spec, out["items"], _depth + 1)
    return out


def _spec_base_url(spec: dict[str, Any], fallback: str = "") -> str:
    if fallback:
        return fallback.rstrip("/")
    servers = spec.get("servers")
    if isinstance(servers, list) and servers:
        first = servers[0]
        if isinstance(first, dict) and isinstance(first.get("url"), str) and first["url"].strip():
            return first["url"].strip().rstrip("/")
    host = str(spec.get("host") or "").strip()
    if host:
        schemes = spec.get("schemes") or ["https"]
        scheme = schemes[0] if isinstance(schemes, list) and schemes else "https"
        bp = str(spec.get("basePath") or "").rstrip("/")
        return f"{scheme}://{host}{bp}"
    return ""


def _extract_parameters(spec: dict[str, Any], raw_params: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for p in raw_params or []:
        rp = _resolve_ref(spec, p) if isinstance(p, dict) else {}
        name = str(rp.get("name") or "").strip()
        loc = str(rp.get("in") or "").strip()
        if not name or not loc or (name, loc) in seen:
            continue
        seen.add((name, loc))
        sch = _resolve_ref(spec, rp.get("schema") or {}) if isinstance(rp.get("schema"), dict) else {}
        out.append(
            {
                "name": name,
                "in": loc,
                "required": bool(rp.get("required") or loc == "path"),
                "type": str(sch.get("type") or rp.get("type") or "string"),
                "description": str(rp.get("description") or "").strip()[:160],
            }
        )
    return out


def extract_openapi_artifacts(
    spec: dict[str, Any],
    *,
    direction: str = "exposes",
    source_file: str = "openapi",
    base_url: str = "",
    extra_meta: dict[str, Any] | None = None,
    state_by_signature: dict[str, str] | None = None,
) -> list[BoundaryArtifact]:
    """Extrae contratos REST y JSON Schema completo (request/response/params/URL) desde OpenAPI 3.x / Swagger 2.x."""
    paths = spec.get("paths") or {}
    if not isinstance(paths, dict):
        return []
    out: list[BoundaryArtifact] = []
    edge_type = "EXPOSES" if direction == "exposes" else "CONSUMES"
    version = str((spec.get("info") or {}).get("version") or "")
    resolved_base = _spec_base_url(spec, base_url)
    extra = dict(extra_meta or {})
    states = state_by_signature or {}

    for raw_path, ops in paths.items():
        if not isinstance(ops, dict):
            continue
        path_params = ops.get("parameters") if isinstance(ops.get("parameters"), list) else []
        for method, op in ops.items():
            ml = str(method).lower()
            if ml not in HTTP_METHODS or not isinstance(op, dict):
                continue
            mu = ml.upper()
            op_params = op.get("parameters") if isinstance(op.get("parameters"), list) else []
            params = _extract_parameters(spec, [*path_params, *op_params])

            # Request JSON Schema (OpenAPI 3 requestBody o Swagger 2 in: body)
            req_schema: dict[str, Any] = {}
            examples: list[dict[str, Any]] = []
            req_body = op.get("requestBody") or {}
            if isinstance(req_body, dict):
                content = req_body.get("content") or {}
                app_json = content.get("application/json") or next(iter(content.values()), {}) if isinstance(content, dict) else {}
                if isinstance(app_json, dict):
                    req_schema = _resolve_ref(spec, app_json.get("schema") or {})
                    if "example" in app_json and isinstance(app_json["example"], dict):
                        examples.append({"kind": "request", "payload": app_json["example"]})
            if not req_schema:
                for p in [*path_params, *op_params]:
                    rp = _resolve_ref(spec, p) if isinstance(p, dict) else {}
                    if rp.get("in") == "body" and isinstance(rp.get("schema"), dict):
                        req_schema = _resolve_ref(spec, rp["schema"])
                        break

            # Responses & Errors (OpenAPI 3 content o Swagger 2 schema)
            resp_schema: dict[str, Any] = {}
            errors: list[dict[str, Any]] = []
            for code, resp in (op.get("responses") or {}).items():
                if not isinstance(resp, dict):
                    continue
                code_s = str(code)
                if code_s.startswith("2"):
                    content = resp.get("content") or {}
                    app_json = content.get("application/json") or next(iter(content.values()), {}) if isinstance(content, dict) else {}
                    if isinstance(app_json, dict) and not resp_schema and app_json.get("schema"):
                        resp_schema = _resolve_ref(spec, app_json.get("schema") or {})
                        if "example" in app_json and isinstance(app_json["example"], dict):
                            examples.append({"kind": f"response_{code_s}", "payload": app_json["example"]})
                    elif not resp_schema and isinstance(resp.get("schema"), dict):
                        resp_schema = _resolve_ref(spec, resp["schema"])
                elif code_s.startswith(("4", "5")):
                    errors.append({"code": code_s, "description": str(resp.get("description") or "")})

            normalized_schema = {
                "type": "object",
                "request": req_schema,
                "response": resp_schema,
                "properties": req_schema.get("properties") or resp_schema.get("properties") or {},
                "required": req_schema.get("required") or resp_schema.get("required") or [],
            }
            full_url = f"{resolved_base}{raw_path}" if resolved_base and str(raw_path).startswith("/") else str(raw_path)
            sig = f"{mu} {raw_path}"
            art_meta: dict[str, Any] = {
                "source": "openapi",
                "operation_id": op.get("operationId") or "",
                "tags": [str(t) for t in (op.get("tags") or [])],
                "parameters": params,
                "base_url": resolved_base,
                "full_url": full_url,
                **extra,
            }
            if sig in states:
                art_meta["implementation_state"] = states[sig]

            out.append(
                BoundaryArtifact(
                    artifact_kind="rest",
                    node_kind="contract",
                    direction="exposes" if direction == "exposes" else "consumes",
                    edge_type=edge_type,
                    label=sig,
                    description=str(op.get("summary") or op.get("description") or "").strip()[:240],
                    protocol="rest",
                    method=mu,
                    path=str(raw_path),
                    version=version,
                    language="openapi",
                    source_file=source_file,
                    json_schema=normalized_schema,
                    examples=examples,
                    errors=errors,
                    meta=art_meta,
                )
            )
    return out


def extract_asyncapi_artifacts(spec: dict[str, Any], *, source_file: str = "asyncapi") -> list[BoundaryArtifact]:
    """Extrae eventos publicados/consumidos desde AsyncAPI 2.x/3.x."""
    channels = spec.get("channels") or {}
    if not isinstance(channels, dict):
        return []
    out: list[BoundaryArtifact] = []
    version = str((spec.get("info") or {}).get("version") or "")
    for ch_name, ch_obj in channels.items():
        if not isinstance(ch_obj, dict):
            continue
        for op_key, direction, edge_type in (
            ("publish", "exposes", "EXPOSES"),
            ("subscribe", "consumes", "CONSUMES"),
        ):
            op = ch_obj.get(op_key)
            if not isinstance(op, dict):
                continue
            msg = _resolve_ref(spec, op.get("message") or {})
            payload = _resolve_ref(spec, msg.get("payload") or {})
            out.append(
                BoundaryArtifact(
                    artifact_kind="event",
                    node_kind="event",
                    direction=direction,
                    edge_type=edge_type,
                    label=f"EVENT {ch_name}",
                    description=str(op.get("summary") or msg.get("summary") or f"AsyncAPI {op_key} {ch_name}")[:240],
                    protocol="asyncapi",
                    topic=str(ch_name),
                    version=version,
                    language="asyncapi",
                    source_file=source_file,
                    json_schema=payload or {"type": "object", "properties": {}},
                    meta={"source": "asyncapi", "channel": ch_name},
                )
            )
    return out


_PROTO_SERVICE_RE = re.compile(r"\bservice\s+(\w+)\s*\{([^}]*)\}", re.DOTALL)
_PROTO_RPC_RE = re.compile(r"\brpc\s+(\w+)\s*\(\s*(?:stream\s+)?(\w+)\s*\)\s*returns\s*\(\s*(?:stream\s+)?(\w+)\s*\)")
_PROTO_MSG_RE = re.compile(r"\bmessage\s+(\w+)\s*\{([^}]*)\}", re.DOTALL)
_PROTO_FIELD_RE = re.compile(r"^\s*(repeated\s+|optional\s+)?(\w+)\s+(\w+)\s*=\s*\d+", re.MULTILINE)
_PROTO_TYPES = {
    "string": "string",
    "bool": "boolean",
    "int32": "integer",
    "int64": "integer",
    "uint32": "integer",
    "uint64": "integer",
    "float": "number",
    "double": "number",
    "bytes": "string",
}


def extract_protobuf_artifacts(proto_text: str, *, source_file: str = "service.proto") -> list[BoundaryArtifact]:
    """Extrae RPCs gRPC y sus mensajes como JSON Schema desde archivos .proto."""
    messages: dict[str, dict[str, Any]] = {}
    for m in _PROTO_MSG_RE.finditer(proto_text):
        msg_name, body = m.group(1), m.group(2)
        props: dict[str, Any] = {}
        req: list[str] = []
        for fm in _PROTO_FIELD_RE.finditer(body):
            mod, ftype, fname = (fm.group(1) or "").strip(), fm.group(2), fm.group(3)
            jtype = _PROTO_TYPES.get(ftype, "object")
            if mod == "repeated":
                props[fname] = {"type": "array", "items": {"type": jtype}}
            else:
                props[fname] = {"type": jtype}
                if mod != "optional":
                    req.append(fname)
        messages[msg_name] = {"type": "object", "properties": props, "required": req}

    out: list[BoundaryArtifact] = []
    for sm in _PROTO_SERVICE_RE.finditer(proto_text):
        svc_name, body = sm.group(1), sm.group(2)
        for rm in _PROTO_RPC_RE.finditer(body):
            rpc_name, req_msg, resp_msg = rm.group(1), rm.group(2), rm.group(3)
            req_s = messages.get(req_msg, {"type": "object", "properties": {}})
            resp_s = messages.get(resp_msg, {"type": "object", "properties": {}})
            out.append(
                BoundaryArtifact(
                    artifact_kind="grpc",
                    node_kind="contract",
                    direction="exposes",
                    edge_type="EXPOSES",
                    label=f"gRPC {svc_name}/{rpc_name}",
                    description=f"Protobuf RPC {svc_name}.{rpc_name}({req_msg}) -> {resp_msg}",
                    protocol="grpc",
                    method=rpc_name,
                    path=f"{svc_name}/{rpc_name}",
                    language="protobuf",
                    source_file=source_file,
                    json_schema={
                        "type": "object",
                        "request": req_s,
                        "response": resp_s,
                        "properties": req_s.get("properties", {}),
                        "required": req_s.get("required", []),
                    },
                    meta={"source": "protobuf", "service": svc_name, "request_type": req_msg, "response_type": resp_msg},
                )
            )
    return out


_CLIENT_ONLY_IGNORES = {"widget_preview_scaffold"}


def _is_pure_client_repo(root: Path) -> bool:
    """True si el repositorio es una app cliente Flutter sin servidor backend en la raíz/subcarpetas."""
    if not (root / "pubspec.yaml").is_file():
        return False
    backend_markers = ("pom.xml", "build.gradle", "build.gradle.kts", "pyproject.toml", "requirements.txt", "go.mod", "Cargo.toml")
    if any((root / m).is_file() for m in backend_markers):
        return False
    if (root / "backend").is_dir() and any((root / "backend" / m).is_file() for m in backend_markers):
        return False
    return True


class SpecExtractor(BaseExtractor):
    """Escanea especificaciones OpenAPI, AsyncAPI, Protobuf y JSON Schema en el repositorio."""

    name = "spec"

    def extract(self, repo_path: Path) -> list[BoundaryArtifact]:
        root = Path(repo_path)
        if not root.is_dir():
            return []
        openapi_direction = "consumes" if _is_pure_client_repo(root) else "exposes"
        out: list[BoundaryArtifact] = []
        for path in root.rglob("*"):
            if should_skip_path(path, root) or not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            name_l = path.name.lower()
            if path.suffix.lower() == ".proto":
                try:
                    out.extend(extract_protobuf_artifacts(path.read_text(encoding="utf-8", errors="ignore"), source_file=rel))
                except OSError:
                    pass
            elif name_l.endswith(".schema.json"):
                doc = _load_structured(path)
                if doc:
                    title = str(doc.get("title") or path.stem.replace(".schema", ""))
                    out.append(
                        BoundaryArtifact(
                            artifact_kind="schema",
                            node_kind="contract",
                            direction="exposes",
                            edge_type="EXPOSES",
                            label=f"SCHEMA {title}",
                            description=str(doc.get("description") or f"JSON Schema en {rel}")[:240],
                            protocol="json_schema",
                            path=title,
                            language="json_schema",
                            source_file=rel,
                            json_schema=doc,
                            meta={"source": "json_schema"},
                        )
                    )
            elif path.suffix.lower() in (".yaml", ".yml", ".json") and any(
                k in name_l for k in ("openapi", "swagger", "asyncapi")
            ):
                doc = _load_structured(path)
                if not doc:
                    continue
                if "openapi" in doc or "swagger" in doc:
                    out.extend(extract_openapi_artifacts(doc, direction=openapi_direction, source_file=rel))
                elif "asyncapi" in doc:
                    out.extend(extract_asyncapi_artifacts(doc, source_file=rel))
        return out


class ManifestExtractor(BaseExtractor):
    """Extrae paquetes expuestos y dependencias internas consumidas desde manifiestos políglotas."""

    name = "manifest"

    def extract(self, repo_path: Path) -> list[BoundaryArtifact]:
        root = Path(repo_path)
        if not root.is_dir():
            return []
        out: list[BoundaryArtifact] = []
        for path in root.rglob("*"):
            if should_skip_path(path, root) or not path.is_file():
                continue
            name_l = path.name.lower()
            rel = path.relative_to(root).as_posix()
            if name_l == "pubspec.yaml":
                out.extend(self._from_pubspec(path, rel))
            elif name_l == "package.json":
                out.extend(self._from_package_json(path, rel))
            elif name_l == "pom.xml":
                out.extend(self._from_pom_xml(path, rel))
            elif name_l == "pyproject.toml":
                out.extend(self._from_pyproject(path, rel))
        return out

    def _from_pubspec(self, path: Path, rel: str) -> list[BoundaryArtifact]:
        doc = _load_structured(path)
        if not doc:
            return []
        out: list[BoundaryArtifact] = []
        pkg_name = str(doc.get("name") or "").strip()
        if pkg_name.lower() in _CLIENT_ONLY_IGNORES:
            return []
        version = str(doc.get("version") or "").strip()
        if pkg_name:
            out.append(
                BoundaryArtifact(
                    artifact_kind="package",
                    node_kind="package",
                    direction="exposes",
                    edge_type="EXPOSES",
                    label=f"dart:{pkg_name}",
                    description=str(doc.get("description") or f"Paquete Dart/Flutter ({rel})")[:240],
                    protocol="dart",
                    package_ecosystem="dart",
                    package_name=pkg_name,
                    version=version,
                    language="dart",
                    source_file=rel,
                    meta={"source": "pubspec.yaml"},
                )
            )
        deps = doc.get("dependencies") or {}
        if isinstance(deps, dict):
            for dep_name, dep_val in deps.items():
                # Solo paquetes internos/compartidos (path, git o hosted privado) para no contaminar con SDKs públicos.
                if isinstance(dep_val, dict) and any(k in dep_val for k in ("path", "git", "hosted")):
                    out.append(
                        BoundaryArtifact(
                            artifact_kind="package",
                            node_kind="package",
                            direction="consumes",
                            edge_type="CONSUMES",
                            label=f"dart:{dep_name}",
                            description=f"Dependencia interna Dart en {rel}",
                            protocol="dart",
                            package_ecosystem="dart",
                            package_name=str(dep_name),
                            language="dart",
                            source_file=rel,
                            meta={"source": "pubspec.yaml", "spec": dep_val},
                        )
                    )
        return out

    def _from_package_json(self, path: Path, rel: str) -> list[BoundaryArtifact]:
        doc = _load_structured(path)
        if not doc:
            return []
        out: list[BoundaryArtifact] = []
        pkg_name = str(doc.get("name") or "").strip()
        version = str(doc.get("version") or "").strip()
        if pkg_name and (pkg_name.startswith("@") or not doc.get("private", False)):
            out.append(
                BoundaryArtifact(
                    artifact_kind="package",
                    node_kind="package",
                    direction="exposes",
                    edge_type="EXPOSES",
                    label=f"npm:{pkg_name}",
                    description=str(doc.get("description") or f"Paquete NPM ({rel})")[:240],
                    protocol="npm",
                    package_ecosystem="npm",
                    package_name=pkg_name,
                    version=version,
                    language="typescript",
                    source_file=rel,
                    meta={"source": "package.json"},
                )
            )
        deps = doc.get("dependencies") or {}
        if isinstance(deps, dict):
            for dep_name, dep_ver in deps.items():
                ver_s = str(dep_ver or "")
                if ver_s.startswith(("file:", "workspace:", "link:", "git+")):
                    out.append(
                        BoundaryArtifact(
                            artifact_kind="package",
                            node_kind="package",
                            direction="consumes",
                            edge_type="CONSUMES",
                            label=f"npm:{dep_name}",
                            description=f"Dependencia local/workspace NPM en {rel}",
                            protocol="npm",
                            package_ecosystem="npm",
                            package_name=str(dep_name),
                            version=ver_s,
                            language="typescript",
                            source_file=rel,
                            meta={"source": "package.json"},
                        )
                    )
        return out

    def _from_pom_xml(self, path: Path, rel: str) -> list[BoundaryArtifact]:
        try:
            tree = ET.parse(path)
            root = tree.getroot()
        except Exception:  # noqa: BLE001
            return []
        ns = ""
        if root.tag.startswith("{"):
            ns = root.tag.split("}")[0] + "}"
        gid = (root.findtext(f"{ns}groupId") or root.findtext(f"{ns}parent/{ns}groupId") or "").strip()
        aid = (root.findtext(f"{ns}artifactId") or "").strip()
        ver = (root.findtext(f"{ns}version") or "").strip()
        out: list[BoundaryArtifact] = []
        if gid and aid:
            out.append(
                BoundaryArtifact(
                    artifact_kind="package",
                    node_kind="package",
                    direction="exposes",
                    edge_type="EXPOSES",
                    label=f"maven:{gid}:{aid}",
                    description=f"Artefacto Maven ({rel})",
                    protocol="maven",
                    package_ecosystem="maven",
                    package_name=f"{gid}:{aid}",
                    version=ver,
                    language="java",
                    source_file=rel,
                    meta={"source": "pom.xml"},
                )
            )
        return out

    def _from_pyproject(self, path: Path, rel: str) -> list[BoundaryArtifact]:
        try:
            import tomllib

            doc = tomllib.loads(path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:  # noqa: BLE001
            return []
        proj = doc.get("project") or {}
        if not isinstance(proj, dict) or not proj.get("name"):
            return []
        name = str(proj["name"]).strip()
        return [
            BoundaryArtifact(
                artifact_kind="package",
                node_kind="package",
                direction="exposes",
                edge_type="EXPOSES",
                label=f"pypi:{name}",
                description=str(proj.get("description") or f"Paquete Python ({rel})")[:240],
                protocol="pypi",
                package_ecosystem="pypi",
                package_name=name,
                version=str(proj.get("version") or ""),
                language="python",
                source_file=rel,
                meta={"source": "pyproject.toml"},
            )
        ]
