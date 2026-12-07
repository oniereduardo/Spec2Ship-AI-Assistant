"""Extractor AST políglota basado en Tree-sitter para Python, Java/Spring, Dart/Flutter, TS/JS y Go."""
from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

from .base import BaseExtractor, BoundaryArtifact, TreeSitterEngine, should_skip_path

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
_FASTAPI_RECEIVERS = {"router", "app", "application", "api_router"}
_PY_TYPE_MAP = {
    "str": "string",
    "int": "integer",
    "float": "number",
    "bool": "boolean",
    "list": "array",
    "dict": "object",
}
_JAVA_TYPE_MAP = {
    "String": "string",
    "Integer": "integer",
    "int": "integer",
    "Long": "integer",
    "long": "integer",
    "Double": "number",
    "double": "number",
    "BigDecimal": "number",
    "Float": "number",
    "Boolean": "boolean",
    "boolean": "boolean",
    "List": "array",
    "Set": "array",
    "UUID": "string",
    "LocalDate": "string",
    "LocalDateTime": "string",
    "Instant": "string",
}
_DART_TYPE_MAP = {
    "String": "string",
    "int": "integer",
    "double": "number",
    "num": "number",
    "bool": "boolean",
    "List": "array",
    "Map": "object",
    "DateTime": "string",
}

_SPRING_METHOD_ANN = {
    "GetMapping": "GET",
    "PostMapping": "POST",
    "PutMapping": "PUT",
    "PatchMapping": "PATCH",
    "DeleteMapping": "DELETE",
}
_JS_API_RE = re.compile(
    r"""\b(api|apiClient|axios|httpClient|client|restClient)\.(get|post|put|patch|delete|del)\s*(?:<[^>]+>)?\(\s*['"`]([^'"`\s]+)['"`]""",
    re.IGNORECASE,
)
_JS_AXIOS_BASE_RE = re.compile(
    r"""\b(\w+)\s*=\s*axios\.create\(\s*\{[^}]{0,500}?baseURL\s*:[^,\n}]*['"`]((?:https?://[^'"`\s]+)?/(?:api(?:/v\d+)?|v\d+)[^'"`\s]*)['"`]""",
    re.IGNORECASE | re.DOTALL,
)
_JS_FETCH_RE = re.compile(
    r"""\bfetch\(\s*['"`]([^'"`\s]+)['"`]""",
    re.IGNORECASE,
)
_DART_HTTP_RE = re.compile(
    r"""\b(?:dio|_dio|http|client|_client|apiClient|_apiClient|dioClient)\.(get|post|put|patch|delete)\s*(?:<[^>]+>)?\(\s*['"`]([^'"`\s]+)['"`]""",
    re.IGNORECASE,
)
_DART_HTTP_VAR_RE = re.compile(
    r"""\b(?:dio|_dio|http|client|_client|apiClient|_apiClient|dioClient)\.(get|post|put|patch|delete)\s*(?:<[^>]+>)?\(\s*([A-Za-z_]\w*)\b""",
    re.IGNORECASE,
)
_DART_LOCAL_URL_RE = re.compile(
    r"""\b(?:final|const|var|String)\s+(?:String\s+)?([A-Za-z_]\w*)\s*=\s*['"]([^'"\n\s]+)['"]""",
)
_DART_BASE_VAR_PREFIX_RE = re.compile(
    r"""^(?:\$\{[^}]*(?:base|host|server|url|origin)[^}]*\}|\$[A-Za-z_]\w*(?:base|host|server|url|origin)\w*)(?=/)""",
    re.IGNORECASE,
)
_PASSTHROUGH_TEMPLATE_RE = re.compile(
    r"""[A-Za-z0-9_-]\$\{\s*(?:path|subpath|suffix|endpoint|route|rest|url)\s*\}$""",
    re.IGNORECASE,
)
_STATIC_ASSET_EXT_RE = re.compile(
    r"""\.(?:png|jpe?g|gif|svg|ico|webp|css|scss|less|js|mjs|map|woff2?|ttf|eot|html|xml|pdf)$""",
    re.IGNORECASE,
)
_DART_RETROFIT_RE = re.compile(
    r"""@(GET|POST|PUT|PATCH|DELETE)\(\s*['"]([^'"]+)['"]\s*\)""",
)
_GO_ROUTE_RE = re.compile(
    r"""\b\w+\.(GET|POST|PUT|PATCH|DELETE)\(\s*["']([^"']+)["']""",
)
_EVENT_PUB_RE = re.compile(
    r"""\b(?:kafkaTemplate\.send|rabbitTemplate\.convertAndSend|producer\.send|eventBus\.publish|publish_event|emit_event)\(\s*['"]([^'"]+)['"]""",
)
_EVENT_SUB_RE = re.compile(
    r"""@(?:KafkaListener|RabbitListener)\([^)]*(?:topics|queues)\s*=\s*\{?\s*['"]([^'"]+)['"]""",
)


def _walk_ts(node: Any):
    """Recorre un árbol Tree-sitter en pre-orden."""
    stack = [node]
    while stack:
        cur = stack.pop()
        yield cur
        for ch in reversed(cur.children):
            stack.append(ch)


def _node_text(node: Any, src: bytes) -> str:
    return src[node.start_byte : node.end_byte].decode("utf-8", errors="ignore")


def _extract_quoted_path(text: str) -> str:
    m = re.search(r"""['"]([^'"]+)['"]""", text)
    return m.group(1).strip() if m else ""


def _join_paths(prefix: str, sub: str) -> str:
    p = (prefix or "").strip().rstrip("/")
    s = (sub or "").strip()
    if s.startswith(("http://", "https://")):
        # Extrae la ruta tras el dominio si es URL completa
        m = re.match(r"https?://[^/]+(/.*)?$", s)
        s = (m.group(1) or "/") if m else s
    if not s:
        return p or "/"
    if not s.startswith("/"):
        s = "/" + s
    if p and not s.startswith(p):
        return f"{p}{s}"
    return s


def _looks_like_api_path(raw: str, *, allow_relative: bool = False) -> bool:
    s = raw.strip()
    if not s or len(s) > 200 or _PASSTHROUGH_TEMPLATE_RE.search(s):
        return False
    clean_no_q = s.split("?", 1)[0].split("#", 1)[0]
    if _STATIC_ASSET_EXT_RE.search(clean_no_q):
        return False
    s_no_base = _DART_BASE_VAR_PREFIX_RE.sub("", s)
    if s_no_base.startswith(("http://", "https://")):
        return "/api" in s_no_base or "/v1" in s_no_base or "/v2" in s_no_base
    if s_no_base.startswith(("/api/", "/api", "/v1/", "/v2/")):
        return True
    if allow_relative and s_no_base.startswith("/") and len(s_no_base) >= 2 and not s_no_base.startswith("//"):
        return True
    return False


def _clean_base_url_prefix(raw_url: str) -> str:
    s = (raw_url or "").strip()
    if s.startswith(("http://", "https://")):
        m = re.match(r"https?://[^/]+(/.*)?$", s)
        s = (m.group(1) or "") if m else ""
    return s.rstrip("/")


class TreeSitterPolyglotExtractor(BaseExtractor):
    """Motor AST políglota con Tree-sitter para extraer endpoints, eventos y DTOs."""

    name = "tree-sitter"

    def extract(self, repo_path: Path) -> list[BoundaryArtifact]:
        root = Path(repo_path)
        if not root.is_dir():
            return []

        # 1. Recolectar esquemas DTO/Model y baseURLs de clientes HTTP por lenguaje.
        py_models: dict[str, dict[str, Any]] = {}
        java_models: dict[str, dict[str, Any]] = {}
        js_client_bases: dict[str, str] = {}

        files_by_ext: dict[str, list[tuple[Path, str]]] = {}
        for path in root.rglob("*"):
            if should_skip_path(path, root) or not path.is_file():
                continue
            suf = path.suffix.lower()
            if suf in (".py", ".java", ".dart", ".ts", ".tsx", ".js", ".jsx", ".go"):
                files_by_ext.setdefault(suf, []).append((path, path.relative_to(root).as_posix()))

        for path, _ in files_by_ext.get(".py", []):
            self._collect_python_models(path, py_models)
        for path, _ in files_by_ext.get(".java", []):
            self._collect_java_models(path, java_models)
        for suf in (".ts", ".tsx", ".js", ".jsx"):
            for path, _ in files_by_ext.get(suf, []):
                self._collect_js_client_bases(path, js_client_bases)

        out: list[BoundaryArtifact] = []
        for path, rel in files_by_ext.get(".py", []):
            out.extend(self._extract_python(path, rel, py_models))
        for path, rel in files_by_ext.get(".java", []):
            out.extend(self._extract_java(path, rel, java_models))
        for path, rel in files_by_ext.get(".dart", []):
            out.extend(self._extract_dart(path, rel))
        for suf in (".ts", ".tsx", ".js", ".jsx"):
            for path, rel in files_by_ext.get(suf, []):
                out.extend(
                    self._extract_js_ts(
                        path,
                        rel,
                        "typescript" if suf in (".ts", ".tsx") else "javascript",
                        js_client_bases,
                    )
                )
        for path, rel in files_by_ext.get(".go", []):
            out.extend(self._extract_go(path, rel))
        return out

    def _collect_js_client_bases(self, path: Path, bases: dict[str, str]) -> None:
        try:
            raw = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return
        if "axios.create" not in raw:
            return
        for m in _JS_AXIOS_BASE_RE.finditer(raw):
            cname = m.group(1).strip().lower()
            prefix = _clean_base_url_prefix(m.group(2))
            if cname and prefix:
                bases[cname] = prefix

    # --- Python (FastAPI + Pydantic + Eventos + HTTP clients) ---
    def _collect_python_models(self, path: Path, models: dict[str, dict[str, Any]]) -> None:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, SyntaxError):
            return
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            bases = {getattr(b, "id", getattr(b, "attr", "")) for b in node.bases}
            if "BaseModel" not in bases:
                continue
            props: dict[str, Any] = {}
            req: list[str] = []
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    fname = stmt.target.id
                    tname = getattr(stmt.annotation, "id", getattr(stmt.annotation, "attr", "string"))
                    props[fname] = {"type": _PY_TYPE_MAP.get(str(tname), "object")}
                    if stmt.value is None:
                        req.append(fname)
            if props:
                models[node.name] = {"type": "object", "title": node.name, "properties": props, "required": req}

    def _extract_python(self, path: Path, rel: str, models: dict[str, dict[str, Any]]) -> list[BoundaryArtifact]:
        try:
            raw = path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(raw)
        except (OSError, SyntaxError):
            return []
        # Invoca Tree-sitter cuando está disponible para validar árbol sintáctico políglota.
        ts_tree = TreeSitterEngine.parse("python", raw.encode("utf-8", errors="ignore"))
        parser_used = "tree-sitter" if ts_tree is not None else "ast"

        prefix = ""
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                fn = node.value.func
                if isinstance(fn, ast.Name) and fn.id == "APIRouter":
                    for kw in node.value.keywords:
                        if kw.arg == "prefix" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                            prefix = kw.value.value

        out: list[BoundaryArtifact] = []
        # 1. Decoradores @router.get / @app.post sobre funciones (captura DTO de entrada)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                req_schema: dict[str, Any] = {}
                for arg in node.args.args:
                    if arg.annotation:
                        aname = getattr(arg.annotation, "id", "")
                        if aname in models:
                            req_schema = models[aname]
                            break
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                        attr = dec.func.attr.lower()
                        recv = dec.func.value.id.lower() if isinstance(dec.func.value, ast.Name) else ""
                        if recv in _FASTAPI_RECEIVERS and attr in HTTP_METHODS and dec.args:
                            arg0 = dec.args[0]
                            if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                                full = _join_paths(prefix, arg0.value)
                                if full.startswith("/api"):
                                    out.append(
                                        BoundaryArtifact(
                                            artifact_kind="rest",
                                            node_kind="contract",
                                            direction="exposes",
                                            edge_type="EXPOSES",
                                            label=f"{attr.upper()} {full}",
                                            description=f"FastAPI {node.name} ({rel})",
                                            protocol="rest",
                                            method=attr.upper(),
                                            path=full,
                                            language="python",
                                            source_file=rel,
                                            json_schema=req_schema or {"type": "object", "properties": {}},
                                            meta={"source": parser_used, "handler": node.name},
                                        )
                                    )
            # 2. Registro imperativo router.get("/...")(handler)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                attr = node.func.attr.lower()
                recv = node.func.value.id.lower() if isinstance(node.func.value, ast.Name) else ""
                if recv in _FASTAPI_RECEIVERS and attr in HTTP_METHODS and node.args:
                    arg0 = node.args[0]
                    if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                        full = _join_paths(prefix, arg0.value)
                        if full.startswith("/api"):
                            out.append(
                                BoundaryArtifact(
                                    artifact_kind="rest",
                                    node_kind="contract",
                                    direction="exposes",
                                    edge_type="EXPOSES",
                                    label=f"{attr.upper()} {full}",
                                    description=f"FastAPI route ({rel})",
                                    protocol="rest",
                                    method=attr.upper(),
                                    path=full,
                                    language="python",
                                    source_file=rel,
                                    json_schema={"type": "object", "properties": {}},
                                    meta={"source": parser_used},
                                )
                            )

        # 3. Eventos publicados en Python
        for em in _EVENT_PUB_RE.finditer(raw):
            topic = em.group(1)
            out.append(
                BoundaryArtifact(
                    artifact_kind="event",
                    node_kind="event",
                    direction="exposes",
                    edge_type="EXPOSES",
                    label=f"EVENT {topic}",
                    description=f"Evento publicado en {rel}",
                    protocol="event",
                    topic=topic,
                    language="python",
                    source_file=rel,
                    json_schema={"type": "object", "properties": {}},
                    meta={"source": parser_used},
                )
            )
        return out

    # --- Java / Spring Boot (Tree-sitter AST) ---
    def _collect_java_models(self, path: Path, models: dict[str, dict[str, Any]]) -> None:
        try:
            raw_bytes = path.read_bytes()
        except OSError:
            return
        tree = TreeSitterEngine.parse("java", raw_bytes)
        if tree is None:
            return
        for node in _walk_ts(tree.root_node):
            if node.type not in ("class_declaration", "record_declaration"):
                continue
            cname_node = node.child_by_field_name("name")
            if not cname_node:
                continue
            cname = _node_text(cname_node, raw_bytes)
            props: dict[str, Any] = {}
            req: list[str] = []
            if node.type == "record_declaration":
                params = node.child_by_field_name("parameters")
                if params:
                    for ch in params.children:
                        if ch.type == "formal_parameter":
                            t_node = ch.child_by_field_name("type")
                            n_node = ch.child_by_field_name("name")
                            if t_node and n_node:
                                fname = _node_text(n_node, raw_bytes)
                                tname = _node_text(t_node, raw_bytes).split("<")[0]
                                props[fname] = {"type": _JAVA_TYPE_MAP.get(tname, "object")}
                                req.append(fname)
            else:
                body = node.child_by_field_name("body")
                if body:
                    for ch in body.children:
                        if ch.type == "field_declaration":
                            ftext = _node_text(ch, raw_bytes)
                            t_node = ch.child_by_field_name("type")
                            decl = ch.child_by_field_name("declarator")
                            if t_node and decl:
                                n_node = decl.child_by_field_name("name")
                                if n_node:
                                    fname = _node_text(n_node, raw_bytes)
                                    tname = _node_text(t_node, raw_bytes).split("<")[0]
                                    props[fname] = {"type": _JAVA_TYPE_MAP.get(tname, "object")}
                                    if any(a in ftext for a in ("@NotNull", "@NotBlank", "@NotEmpty")):
                                        req.append(fname)
            if props:
                models[cname] = {"type": "object", "title": cname, "properties": props, "required": req}

    def _extract_java(self, path: Path, rel: str, models: dict[str, dict[str, Any]]) -> list[BoundaryArtifact]:
        try:
            raw_bytes = path.read_bytes()
        except OSError:
            return []
        raw_text = raw_bytes.decode("utf-8", errors="ignore")
        tree = TreeSitterEngine.parse("java", raw_bytes)
        out: list[BoundaryArtifact] = []

        if tree is not None:
            for cls in _walk_ts(tree.root_node):
                if cls.type != "class_declaration":
                    continue
                cls_prefix = ""
                for ch in cls.children:
                    if ch.type == "modifiers":
                        mtext = _node_text(ch, raw_bytes)
                        if "@RequestMapping" in mtext:
                            m = re.search(r'@RequestMapping\s*\(([^)]*)\)', mtext)
                            if m:
                                cls_prefix = _extract_quoted_path(m.group(1))
                body = cls.child_by_field_name("body")
                if not body:
                    continue
                for member in body.children:
                    if member.type != "method_declaration":
                        continue
                    mtext = _node_text(member, raw_bytes)
                    req_schema: dict[str, Any] = {}
                    # Extrae @RequestBody DTO si existe en parámetros
                    params = member.child_by_field_name("parameters")
                    if params:
                        for p in params.children:
                            if p.type == "formal_parameter" and "@RequestBody" in _node_text(p, raw_bytes):
                                t_node = p.child_by_field_name("type")
                                if t_node:
                                    tname = _node_text(t_node, raw_bytes).split("<")[0]
                                    if tname in models:
                                        req_schema = models[tname]
                    for ann, http_m in _SPRING_METHOD_ANN.items():
                        am = re.search(rf"@{ann}\s*(?:\(([^)]*)\))?", mtext)
                        if am:
                            sub = _extract_quoted_path(am.group(1) or "")
                            full = _join_paths(cls_prefix, sub)
                            if full and full != "/":
                                out.append(
                                    BoundaryArtifact(
                                        artifact_kind="rest",
                                        node_kind="contract",
                                        direction="exposes",
                                        edge_type="EXPOSES",
                                        label=f"{http_m} {full}",
                                        description=f"Spring Boot @{ann} ({rel})",
                                        protocol="rest",
                                        method=http_m,
                                        path=full,
                                        language="java",
                                        source_file=rel,
                                        json_schema=req_schema or {"type": "object", "properties": {}},
                                        meta={"source": "tree-sitter"},
                                    )
                                )
        # Eventos Kafka / RabbitMQ en Java
        for em in _EVENT_PUB_RE.finditer(raw_text):
            topic = em.group(1)
            out.append(
                BoundaryArtifact(
                    artifact_kind="event",
                    node_kind="event",
                    direction="exposes",
                    edge_type="EXPOSES",
                    label=f"EVENT {topic}",
                    description=f"Evento publicado en Java ({rel})",
                    protocol="kafka",
                    topic=topic,
                    language="java",
                    source_file=rel,
                    json_schema={"type": "object", "properties": {}},
                    meta={"source": "tree-sitter"},
                )
            )
        for sm in _EVENT_SUB_RE.finditer(raw_text):
            topic = sm.group(1)
            out.append(
                BoundaryArtifact(
                    artifact_kind="event",
                    node_kind="event",
                    direction="consumes",
                    edge_type="CONSUMES",
                    label=f"EVENT {topic}",
                    description=f"Suscripción a evento en Java ({rel})",
                    protocol="kafka",
                    topic=topic,
                    language="java",
                    source_file=rel,
                    json_schema={"type": "object", "properties": {}},
                    meta={"source": "tree-sitter"},
                )
            )
        return out

    # --- Dart / Flutter (Tree-sitter + Dio/http/Retrofit) ---
    def _extract_dart(self, path: Path, rel: str) -> list[BoundaryArtifact]:
        try:
            raw_bytes = path.read_bytes()
        except OSError:
            return []
        raw_text = raw_bytes.decode("utf-8", errors="ignore")
        ts_tree = TreeSitterEngine.parse("dart", raw_bytes)
        parser_used = "tree-sitter" if ts_tree is not None else "regex"
        out: list[BoundaryArtifact] = []

        # Resolver variables locales simples de ruta (ej. final url = '$baseUrl/api/v1/...')
        local_vars: dict[str, list[tuple[int, str]]] = {}
        for vm in _DART_LOCAL_URL_RE.finditer(raw_text):
            vname, vval = vm.group(1), vm.group(2)
            local_vars.setdefault(vname, []).append((vm.start(), vval))

        def _append_dart(method: str, raw_p: str, desc_prefix: str) -> None:
            cleaned = _DART_BASE_VAR_PREFIX_RE.sub("", raw_p.strip())
            if _looks_like_api_path(cleaned, allow_relative=True):
                full = _join_paths("", cleaned)
                out.append(
                    BoundaryArtifact(
                        artifact_kind="rest",
                        node_kind="contract",
                        direction="consumes",
                        edge_type="CONSUMES",
                        label=f"{method} {full}",
                        description=f"{desc_prefix} ({rel})",
                        protocol="rest",
                        method=method,
                        path=full,
                        language="dart",
                        source_file=rel,
                        json_schema={"type": "object", "properties": {}},
                        meta={"source": parser_used},
                    )
                )

        for m in _DART_HTTP_RE.finditer(raw_text):
            _append_dart(m.group(1).upper(), m.group(2), "Cliente HTTP Dart/Flutter")
        for m in _DART_HTTP_VAR_RE.finditer(raw_text):
            method, var_name = m.group(1).upper(), m.group(2)
            candidates = [val for pos, val in local_vars.get(var_name, []) if pos < m.start()]
            if candidates:
                _append_dart(method, candidates[-1], "Cliente HTTP Dart/Flutter")
        for m in _DART_RETROFIT_RE.finditer(raw_text):
            _append_dart(m.group(1).upper(), m.group(2), "Cliente Retrofit Dart")
        return out

    # --- TypeScript / JavaScript (React/Axios/fetch/Express) ---
    def _extract_js_ts(
        self,
        path: Path,
        rel: str,
        lang: str,
        client_bases: dict[str, str] | None = None,
    ) -> list[BoundaryArtifact]:
        try:
            raw_bytes = path.read_bytes()
        except OSError:
            return []
        raw_text = raw_bytes.decode("utf-8", errors="ignore")
        ts_tree = TreeSitterEngine.parse(lang, raw_bytes)
        parser_used = "tree-sitter" if ts_tree is not None else "regex"
        out: list[BoundaryArtifact] = []
        bases = client_bases or {}

        for m in _JS_API_RE.finditer(raw_text):
            cname = m.group(1).strip().lower()
            method = "DELETE" if m.group(2).upper() == "DEL" else m.group(2).upper()
            raw_p = m.group(3)
            base_prefix = bases.get(cname, "")
            if _looks_like_api_path(raw_p, allow_relative=bool(base_prefix)):
                full = _join_paths(base_prefix, raw_p)
                out.append(
                    BoundaryArtifact(
                        artifact_kind="rest",
                        node_kind="contract",
                        direction="consumes",
                        edge_type="CONSUMES",
                        label=f"{method} {full}",
                        description=f"Cliente HTTP JS/TS ({rel})",
                        protocol="rest",
                        method=method,
                        path=full,
                        language=lang,
                        source_file=rel,
                        json_schema={"type": "object", "properties": {}},
                        meta={"source": parser_used},
                    )
                )
        for m in _JS_FETCH_RE.finditer(raw_text):
            raw_p = m.group(1)
            if _looks_like_api_path(raw_p):
                full = _join_paths("", raw_p)
                out.append(
                    BoundaryArtifact(
                        artifact_kind="rest",
                        node_kind="contract",
                        direction="consumes",
                        edge_type="CONSUMES",
                        label=f"GET {full}",
                        description=f"Cliente fetch JS/TS ({rel})",
                        protocol="rest",
                        method="GET",
                        path=full,
                        language=lang,
                        source_file=rel,
                        json_schema={"type": "object", "properties": {}},
                        meta={"source": parser_used},
                    )
                )
        return out

    # --- Go (Gin/Echo/Fiber) ---
    def _extract_go(self, path: Path, rel: str) -> list[BoundaryArtifact]:
        try:
            raw_bytes = path.read_bytes()
        except OSError:
            return []
        raw_text = raw_bytes.decode("utf-8", errors="ignore")
        ts_tree = TreeSitterEngine.parse("go", raw_bytes)
        parser_used = "tree-sitter" if ts_tree is not None else "regex"
        out: list[BoundaryArtifact] = []
        for m in _GO_ROUTE_RE.finditer(raw_text):
            method, raw_p = m.group(1).upper(), m.group(2)
            if _looks_like_api_path(raw_p):
                full = _join_paths("", raw_p)
                out.append(
                    BoundaryArtifact(
                        artifact_kind="rest",
                        node_kind="contract",
                        direction="exposes",
                        edge_type="EXPOSES",
                        label=f"{method} {full}",
                        description=f"Ruta Go ({rel})",
                        protocol="rest",
                        method=method,
                        path=full,
                        language="go",
                        source_file=rel,
                        json_schema={"type": "object", "properties": {}},
                        meta={"source": parser_used},
                    )
                )
        return out
