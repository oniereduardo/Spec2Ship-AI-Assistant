"""Genera el grafo de conocimiento a partir del código de cada proyecto.

- Nodo `project` por proyecto registrado.
- Nodo `use_case` por cada módulo del proyecto, según su analizador (projects.analyzer):
  flutter → lib/features/<m>; js → src/{features,modules}/<m> o src/<m>; python → <paquete>/<m>; manual → ninguno.
  status: tested (hay tests del módulo) > implemented (tiene código) > planned.
- Arista `belongs_to` feature → proyecto.
- Arista `depends_on` feature A → feature B cuando A importa archivos de B.
- Arista `IMPLEMENTS` módulo → contrato cuando el archivo del contrato está dentro del módulo (S2S-088).
- Un proyecto registrado dentro de otro (barito/backend) es dueño de sus módulos: el proyecto padre no los repite.
Los nodos/aristas creados por Spec2Ship (origin/source = manual) no se tocan.
"""
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypedDict

from app.db import now, rows

IMPORT_RE = re.compile(r"""^\s*(?:import|export)\s+['"]([^'"]+)['"]""", re.M)
SKIP_FEATURES = {"index.dart"}


def node_id_project(pid: str) -> str:
    return f"project:{pid}"


def node_id_feature(pid: str, feature: str) -> str:
    return f"{pid}:feature:{feature}"


def _pkg_name(root: Path) -> str | None:
    pub = root / "pubspec.yaml"
    if pub.exists():
        m = re.search(r"^name:\s*(\S+)", pub.read_text(encoding="utf-8"), re.M)
        return m.group(1) if m else None
    return None


def _feature_of(path: Path, features_dir: Path) -> str | None:
    try:
        rel = path.resolve().relative_to(features_dir.resolve())
    except ValueError:
        return None
    return rel.parts[0] if rel.parts else None


def _analyze_flutter(root: Path) -> dict:
    features_dir = root / "lib" / "features"
    if not features_dir.is_dir():
        return {"features": {}, "deps": set()}
    pkg = _pkg_name(root)
    tests_dir = root / "test"
    test_files = [p for p in tests_dir.rglob("*_test.dart")] if tests_dir.is_dir() else []
    features: dict[str, dict] = {}
    deps: set[tuple[str, str]] = set()
    for fdir in sorted(p for p in features_dir.iterdir() if p.is_dir() and p.name not in SKIP_FEATURES):
        dart = [p for p in fdir.rglob("*.dart") if not p.name.endswith((".g.dart", ".freezed.dart"))]
        layers = sorted({p.relative_to(fdir).parts[0] for p in dart if len(p.relative_to(fdir).parts) > 1}
                        & {"domain", "data", "presentation", "di"})
        has_tests = (tests_dir / "features" / fdir.name).is_dir() or any(
            fdir.name in t.parts or t.name.startswith(fdir.name) for t in test_files)
        status = "tested" if has_tests and dart else "implemented" if dart else "planned"
        n_usecases = sum(1 for p in dart if "usecases" in p.parts or "use_cases" in p.parts)
        n_blocs = sum(1 for p in dart if p.name.endswith(("_bloc.dart", "_cubit.dart")))
        features[fdir.name] = {"status": status, "layers": layers, "files": len(dart), "path": f"lib/features/{fdir.name}",
                               "usecases": n_usecases, "blocs": n_blocs, "has_tests": has_tests}
        for f in dart:
            try:
                src = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for imp in IMPORT_RE.findall(src):
                target = None
                if pkg and imp.startswith(f"package:{pkg}/features/"):
                    target = imp[len(f"package:{pkg}/features/"):].split("/")[0]
                elif not imp.startswith(("package:", "dart:")):
                    target = _feature_of((f.parent / imp), features_dir)
                if target and target != fdir.name and (features_dir / target).is_dir():
                    deps.add((fdir.name, target))
    return {"features": features, "deps": deps}


# ---------------------------------------------------------------- JS / TS
JS_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}
JS_IMPORT_RE = re.compile(r"""(?:import\s[^'"]*?from\s*|import\s*\(\s*|require\s*\(\s*|export\s[^'"]*?from\s*)['"]([^'"]+)['"]""")
JS_SKIP = {"node_modules", "assets", "styles", "style", "css", "public", "__tests__", "test", "tests", "types", "dist", "build"}
TEST_RE = re.compile(r"\.(test|spec)\.[cm]?[jt]sx?$")


def _modules_base(root: Path, candidates: list[str]) -> Path | None:
    for c in candidates:
        d = root / c
        if d.is_dir() and any(x.is_dir() for x in d.iterdir()):
            return d
    return None


def _analyze_js(root: Path) -> dict:
    base = _modules_base(root, ["src/features", "src/modules", "src/app", "app", "src"])
    if not base:
        return {"features": {}, "deps": set()}
    mods = sorted(d for d in base.iterdir() if d.is_dir() and d.name not in JS_SKIP and not d.name.startswith("."))
    names = {d.name for d in mods}
    tests_dir = next((root / t for t in ("test", "tests", "__tests__") if (root / t).is_dir()), None)
    test_names = [str(t) for t in tests_dir.rglob("*") if TEST_RE.search(t.name)] if tests_dir else []
    features, deps = {}, set()
    for m in mods:
        files = [f for f in m.rglob("*") if f.suffix in JS_EXT and "node_modules" not in f.parts]
        code = [f for f in files if not TEST_RE.search(f.name)]
        has_tests = len(code) != len(files) or any(f"/{m.name}" in t or f"{m.name}." in t for t in test_names)
        features[m.name] = {"status": "tested" if has_tests and code else "implemented" if code else "planned",
                            "layers": [], "files": len(code), "path": m.relative_to(root).as_posix(),
                            "usecases": 0, "blocs": 0, "has_tests": has_tests}
        for f in code:
            try:
                src = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for imp in JS_IMPORT_RE.findall(src):
                target = None
                if imp.startswith("."):
                    try:
                        rel = (f.parent / imp).resolve().relative_to(base.resolve())
                        target = rel.parts[0] if rel.parts else None
                    except ValueError:
                        pass
                elif imp.startswith(("@/", "~/")):
                    parts = imp[2:].split("/")
                    target = next((x for x in parts if x in names), None)
                if target and target != m.name and target in names:
                    deps.add((m.name, target))
    return {"features": features, "deps": deps}


# ---------------------------------------------------------------- Python
PY_IMPORT_RE = re.compile(r"^\s*(?:from\s+(\.*[\w.]*)\s+import|import\s+([\w.]+))", re.M)
PY_SKIP = {"tests", "test", "migrations", "__pycache__", "venv", ".venv", "build", "dist"}


def _py_package(root: Path) -> Path | None:
    for base in (root / "src", root):
        if base.is_dir():
            pkgs = [d for d in base.iterdir() if d.is_dir() and (d / "__init__.py").exists() and d.name not in PY_SKIP]
            if pkgs:
                return max(pkgs, key=lambda d: sum(1 for _ in d.rglob("*.py")))
    return None


def _subpackages(d: Path) -> list[Path]:
    return sorted(x for x in d.iterdir() if x.is_dir() and (x / "__init__.py").exists() and x.name not in PY_SKIP)


def _is_container(d: Path) -> bool:
    """Paquete que solo agrupa otros (app/modules, app/enterprise): sin código propio y con ≥ 2 subpaquetes. Como
    módulo sería demasiado grueso (todo el backend en un nodo), así que cuentan sus subpaquetes."""
    own = [f for f in d.glob("*.py") if f.name != "__init__.py"]
    return not own and len(_subpackages(d)) >= 2


def _analyze_python(root: Path) -> dict:
    pkg = _py_package(root)
    if not pkg:
        return {"features": {}, "deps": set()}
    # Módulo = subpaquete del paquete principal, o el de segundo nivel si el primero es un contenedor
    mods: list[Path] = []
    for d in _subpackages(pkg):
        mods.extend(_subpackages(d) if _is_container(d) else [d])
    containers = {d.name for d in _subpackages(pkg) if _is_container(d)}
    short = [m.name for m in mods]
    # Nombre del módulo: el del subpaquete (memory_graph); si se repite en dos contenedores, con el contenedor delante
    name_of = {m: (m.name if short.count(m.name) == 1 else f"{m.parent.name}.{m.name}") for m in mods}
    by_parts = {m.relative_to(pkg).parts: name_of[m] for m in mods}

    def module_for(parts: tuple[str, ...]) -> str | None:
        if not parts:
            return None
        if parts[0] in containers:
            return by_parts.get(tuple(parts[:2]))
        return by_parts.get((parts[0],))

    names = set(name_of.values())
    tests_dir = next((root / t for t in ("tests", "test") if (root / t).is_dir()), None)
    test_files = [t.name for t in tests_dir.rglob("test_*.py")] if tests_dir else []
    features, deps = {}, set()
    for m in mods:
        mname = name_of[m]
        code = list(m.rglob("*.py"))
        has_tests = any(m.name in t for t in test_files) or any("tests" in f.parts for f in code)
        features[mname] = {"status": "tested" if has_tests and code else "implemented" if code else "planned",
                            "layers": [], "files": len(code), "path": m.relative_to(root).as_posix(),
                            "usecases": 0, "blocs": 0, "has_tests": has_tests}
        for f in code:
            try:
                src = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for frm, imp in PY_IMPORT_RE.findall(src):
                mod = frm or imp
                target = None
                if mod.startswith("."):
                    dots = len(mod) - len(mod.lstrip("."))
                    here = f.parent
                    for _ in range(dots - 1):
                        here = here.parent
                    rest = [x for x in mod.lstrip(".").split(".")[:2] if x]
                    try:
                        rel = here.joinpath(*rest).resolve().relative_to(pkg.resolve())
                        target = module_for(rel.parts)
                    except ValueError:
                        pass
                else:
                    parts = mod.split(".")
                    if parts[0] == pkg.name and len(parts) > 1:
                        target = module_for(tuple(parts[1:3]))
                if target and target != mname and target in names:
                    deps.add((mname, target))
    return {"features": features, "deps": deps}


class _BuiltinAnalyzer(TypedDict):
    name: str
    priority: int
    fn: Callable[[Path], dict[str, Any]]
    detect: Callable[[Path], bool]
    description: str


# Analizadores escritos en código (con su prioridad de detección) + declarativos (services/analyzers.py).
BUILTIN: dict[str, _BuiltinAnalyzer] = {
    "flutter": {"name": "Flutter", "priority": 100, "fn": _analyze_flutter,
                "detect": lambda r: (r / "pubspec.yaml").exists() and (r / "lib" / "features").is_dir(),
                "description": "Módulos de lib/features con capas domain/data/presentation y BLoC."},
    "js": {"name": "JavaScript / TypeScript", "priority": 50, "fn": _analyze_js,
           "detect": lambda r: (r / "package.json").exists(),
           "description": "React, Vue, Svelte, Angular, Node… Módulos de src/features, src/modules, src/app o src."},
    "python": {"name": "Python", "priority": 40, "fn": _analyze_python,
               "detect": lambda r: any((r / f).exists() for f in ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt")),
               "description": "Subpaquetes del paquete principal."},
}


def registry() -> dict[str, dict[str, Any]]:
    """Todos los analizadores disponibles: {id: {name, priority, source, description, spec?}}."""
    from app.modules.projects import analyzers
    out: dict[str, dict[str, Any]] = {
        k: {"id": k, "name": v["name"], "priority": v["priority"], "source": "builtin", "description": v["description"]}
        for k, v in BUILTIN.items()
    }
    for k, spec in analyzers.load_all().items():
        if k in BUILTIN:
            continue
        out[k] = {"id": k, "name": spec["name"], "priority": int(spec.get("priority", 50)), "source": spec["_source"],
                  "description": spec.get("description", ""), "spec": spec}
    return out


def detect_all(root: Path) -> list[str]:
    """Ids de los analizadores que encajan con el proyecto, de mayor a menor prioridad."""
    from app.modules.projects import analyzers
    hits = []
    for k, a in sorted(registry().items(), key=lambda kv: -kv[1]["priority"]):
        try:
            ok = BUILTIN[k]["detect"](root) if k in BUILTIN else analyzers.matches(root, a["spec"])
        except OSError:
            ok = False
        if ok:
            hits.append(k)
    return hits


# ---------------------------------------------------------------- componentes en subcarpetas
# Carpetas que no se recorren al buscar componentes (además de las ocultas y DEFAULT_EXCLUDE de los declarativos):
# pruebas, documentación y ejemplos suelen traer manifiestos que no son el código del proyecto.
SCAN_SKIP = {"test", "tests", "__tests__", "spec", "fixtures", "testdata", "example", "examples", "samples", "sample",
             "docs", "doc", "third_party", "external", "Carthage"}
# Dentro de un proyecto Flutter/Dart, las carpetas de plataforma son el «embedding», no componentes propios.
PLATFORM_DIRS = {"android", "ios", "macos", "linux", "windows", "web"}
BUNDLE_SUFFIXES = {".xcodeproj", ".xcworkspace", ".xcassets", ".framework", ".xcframework", ".app", ".bundle", ".lproj"}
MAX_SCAN_DIRS = 20000


def _marker_names() -> set[str]:
    """Nombres (o globs) del último tramo de los archivos que delatan una tecnología."""
    names = {"pubspec.yaml", "package.json", "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt"}
    for a in registry().values():
        for pat in (a.get("spec") or {}).get("detect", []):
            names.add(str(pat).split("/")[-1])
    return names


def find_components(root: Path) -> list[dict]:
    """Cada carpeta del proyecto (la raíz incluida) donde encaja algún analizador, en orden de recorrido.
    [{"path": "." | "backend", "dir": Path, "analyzer": id, "matches": [ids]}]"""
    from app.modules.projects.analyzers import DEFAULT_EXCLUDE
    import fnmatch
    import os
    if not root.is_dir():
        return []
    markers = _marker_names()
    first_segments = {str(p).split("/")[0] for a in registry().values() for p in (a.get("spec") or {}).get("detect", [])
                      if "/" in str(p) and "*" not in str(p).split("/")[0]}
    out, seen = [], 0
    for cur, dirs, files in os.walk(root):
        seen += 1
        if seen > MAX_SCAN_DIRS:
            break
        here = Path(cur)
        has_marker = any(fnmatch.fnmatch(f, m) for f in files for m in markers) or \
            any(d in first_segments for d in dirs) or any(fnmatch.fnmatch(d, m) for d in dirs for m in markers if "*" in m)
        hits = detect_all(here) if has_marker else []
        dart = "dart" in hits or "flutter" in hits
        # Paquetes de Xcode (.xcodeproj, .xcworkspace…) son archivos para el sistema, no carpetas de código.
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in DEFAULT_EXCLUDE and d not in SCAN_SKIP
                         and Path(d).suffix not in BUNDLE_SUFFIXES and not (dart and d in PLATFORM_DIRS))
        if hits:
            out.append({"path": here.relative_to(root).as_posix(), "dir": here, "analyzer": hits[0], "matches": hits})
    return out


def detect(root: Path) -> str:
    """Analizador del proyecto: el de la raíz si encaja; si no, el de sus subcarpetas («multi» si hay varios)."""
    hits = detect_all(root) if root.is_dir() else []
    if hits:
        return hits[0]
    kinds = list(dict.fromkeys(c["analyzer"] for c in find_components(root)))
    return kinds[0] if len(kinds) == 1 else "multi" if kinds else "manual"


def run_analyzer(kind: str, root: Path) -> dict:
    from app.modules.projects import analyzers
    if kind in BUILTIN:
        return BUILTIN[kind]["fn"](root)
    reg = registry()
    if kind in reg and "spec" in reg[kind]:
        return analyzers.analyze(root, reg[kind]["spec"])
    return {"features": {}, "deps": set()}


def source_roots(kind: str, root: Path) -> tuple[list[Path], set[str]]:
    """Carpetas con el código de un componente y extensiones de su lenguaje (para el mapa del proyecto)."""
    from app.modules.projects import analyzers
    if kind == "flutter":
        return [root / "lib"], {".dart"}
    if kind == "js":
        return [root / "src" if (root / "src").is_dir() else root], JS_EXT
    if kind == "python":
        pkg = _py_package(root)
        return [pkg if pkg else root], {".py"}
    spec = (registry().get(kind) or {}).get("spec")
    if not spec:
        return [root], all_code_extensions()
    _, dirs = analyzers.modules(root, spec)
    dirs = sorted({d for d in dirs if d.is_dir()}, key=lambda d: len(d.parts))
    tops = [d for i, d in enumerate(dirs) if not any(x in d.parents for x in dirs[:i])]
    return tops or [root], set(spec["extensions"])


def all_code_extensions() -> set[str]:
    exts = {".dart", ".py"} | JS_EXT
    for a in registry().values():
        exts |= set((a.get("spec") or {}).get("extensions", []))
    return exts


def _prefixed(out: dict, prefix: str) -> dict:
    """Módulos de un componente en subcarpeta: nombre y ruta llevan la carpeta delante (backend/routers)."""
    if prefix in ("", "."):
        return out
    feats = {f"{prefix}/{n}": {**f, "path": f"{prefix}/{f['path']}"} for n, f in out["features"].items()}
    deps = {(f"{prefix}/{a}", f"{prefix}/{b}") for a, b in out["deps"]}
    return {"features": feats, "deps": deps}


def components_for(root: Path, analyzer: str = "auto") -> list[dict]:
    """Componentes que se analizan: los de la raíz y todas sus subcarpetas («auto»). Con un analizador elegido:
    la raíz si encaja con él (comportamiento de siempre) o, si no, las subcarpetas donde encaja."""
    if analyzer == "manual" or not root.is_dir():
        return []
    comps = find_components(root)
    if analyzer not in ("auto", "", None, "multi"):
        own = [{**c, "analyzer": analyzer} for c in comps if analyzer in c["matches"]]
        return own if own and own[0]["path"] != "." else [{"path": ".", "dir": root, "analyzer": analyzer, "matches": []}]
    return comps


def analyze_project(root: Path, analyzer: str = "auto") -> dict:
    comps = components_for(root, analyzer or "auto")
    features, deps, used, covered = {}, set(), [], []
    for c in comps:  # padres antes que hijos (orden de recorrido)
        d = c["dir"].resolve()
        if any(d == x or x in d.parents or d in x.parents for x in covered):
            continue  # se solapa con módulos de otro componente (android/ y android/app): no se cuenta dos veces
        raw = run_analyzer(c["analyzer"], c["dir"])
        covered += [(c["dir"] / f["path"]).resolve() for f in raw["features"].values() if f.get("path")]
        out = _prefixed(raw, c["path"])
        for n, f in out["features"].items():
            features.setdefault(n, f)
        deps |= out["deps"]
        used.append(c)
    comps = used
    kinds = list(dict.fromkeys(c["analyzer"] for c in comps))
    kind = kinds[0] if len(kinds) == 1 else "multi" if kinds else "manual"
    return {"features": features, "deps": deps, "analyzer": kind,
            "components": [{"path": c["path"], "analyzer": c["analyzer"]} for c in comps]}


def _resolved(path: str | Path) -> Path | None:
    try:
        return Path(path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return None


def _registered_roots(conn) -> dict[str, Path]:
    out = {}
    for r in rows(conn.execute("SELECT id, path FROM projects").fetchall()):
        rp = _resolved(r.get("path") or "") if r.get("path") else None
        if rp:
            out[r["id"]] = rp
    return out


def _nested_roots(pid: str, root: Path, registered: dict[str, Path]) -> list[Path]:
    """Raíces de los proyectos registrados dentro de este (barito → barito/backend, barito/frontend)."""
    me = _resolved(root)
    if not me:
        return []
    return [r for oid, r in registered.items() if oid != pid and r != me and me in r.parents]


def _without_nested(info: dict, root: Path, nested: list[Path]) -> dict:
    """Quita los módulos que están dentro de un proyecto registrado anidado: son de ese proyecto."""
    if not nested:
        return info

    def inside(f: dict) -> bool:
        ap = _resolved(root / f.get("path", ""))
        return bool(ap) and any(ap == n or n in ap.parents for n in nested)

    feats = {n: f for n, f in info["features"].items() if not inside(f)}
    deps = {(a, b) for a, b in info["deps"] if a in feats and b in feats}
    return {**info, "features": feats, "deps": deps}


def link_implementations(conn, ts: str | None = None) -> int:
    """S2S-088: arista `IMPLEMENTS` módulo → contrato cuando el archivo del contrato está dentro del módulo.

    Se resuelve por ruta absoluta, así que vale también cuando el contrato lo ingirió el proyecto padre y el
    módulo es de un proyecto anidado. Se recalculan todas las de origen `sync`."""
    ts = ts or now()
    roots = _registered_roots(conn)
    modules: list[tuple[Path, str, str]] = []  # (ruta absoluta, id, workspace)
    for n in rows(conn.execute(
        "SELECT id, project_id, workspace_id, meta FROM graph_nodes"
        " WHERE type='use_case' AND node_kind='use_case' AND source IN ('sync','manual')"
    ).fetchall()):
        rel = (n.get("meta") or {}).get("path")
        base = roots.get(n.get("project_id") or "")
        if rel and base:
            modules.append((base / rel, n["id"], n.get("workspace_id") or "default"))
    modules.sort(key=lambda m: len(m[0].parts), reverse=True)  # el módulo más específico primero
    conn.execute("DELETE FROM graph_edges WHERE type='IMPLEMENTS' AND origin='sync'")
    linked = 0
    for c in rows(conn.execute(
        "SELECT id, project_id, workspace_id, meta FROM graph_nodes WHERE node_kind='contract'"
    ).fetchall()):
        f = (c.get("meta") or {}).get("file")
        base = roots.get(c.get("project_id") or "")
        if not f or not base:
            continue
        fp = base / f
        ws = c.get("workspace_id") or "default"
        mod = next((mid for mp, mid, mws in modules if mws == ws and mp in fp.parents), None)
        if not mod:
            continue
        conn.execute(
            "INSERT INTO graph_edges(workspace_id,source,target,type,origin,relation_label,updated_at)"
            " VALUES(?,?,?,?,?,?,?) ON CONFLICT(workspace_id,source,target,type) DO UPDATE SET updated_at=excluded.updated_at",
            (ws, mod, c["id"], "IMPLEMENTS", "sync", Path(f).name, ts))
        linked += 1
    return linked


def sync(conn, projects: list[dict]) -> dict:
    ts = now()
    summary = {}
    registered = _registered_roots(conn)
    for p in projects:
        pid, root = p["id"], Path(p["path"])
        pnode = node_id_project(pid)
        conn.execute(
            "INSERT INTO graph_nodes(id,type,node_kind,project_id,label,description,status,tags,meta,source,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET label=excluded.label, node_kind=excluded.node_kind,"
            " description=excluded.description, meta=excluded.meta, updated_at=excluded.updated_at",
            (pnode, "project", "project", pid, p["name"], p.get("description", ""), "implemented",
             json.dumps([p.get("stack") or "general"]), json.dumps({"path": p["path"]}), "sync", ts))
        info = _without_nested(analyze_project(root, p.get("analyzer") or "auto"), root,
                               _nested_roots(pid, root, registered))
        keep = []
        for name, f in info["features"].items():
            nid = node_id_feature(pid, name)
            keep.append(nid)
            tags = [*f["layers"], *(["bloc"] if f["blocs"] else []), *(["tests"] if f["has_tests"] else [])]
            existing = conn.execute("SELECT source FROM graph_nodes WHERE id=?", (nid,)).fetchone()
            if existing and existing[0] == "manual":
                continue  # Spec2Ship lo gestiona a mano
            conn.execute(
                "INSERT INTO graph_nodes(id,type,project_id,label,description,status,tags,meta,source,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status,"
                " tags=excluded.tags, meta=excluded.meta, updated_at=excluded.updated_at",
                (nid, "use_case", pid, name.replace("_", " "), f"Módulo {f['path']}", f["status"],
                 json.dumps(tags), json.dumps({k: f[k] for k in ("files", "usecases", "blocs")} |
                                              {"path": f["path"]} | f.get("meta", {})), "sync", ts))
            conn.execute(
                "INSERT INTO graph_edges(source,target,type,origin,updated_at) VALUES(?,?,?,?,?)"
                " ON CONFLICT(workspace_id,source,target,type) DO UPDATE SET updated_at=excluded.updated_at",
                (nid, pnode, "belongs_to", "sync", ts))
        # Elimina nodos de sync (solo use_case/módulos) que ya no existen en el código
        stale = conn.execute(
            "SELECT id FROM graph_nodes WHERE project_id=? AND type='use_case' AND node_kind='use_case' AND source='sync'",
            (pid,),
        ).fetchall()
        for (nid,) in stale:
            if nid not in keep:
                conn.execute("DELETE FROM graph_nodes WHERE id=?", (nid,))
        conn.execute("DELETE FROM graph_edges WHERE origin='sync' AND type='depends_on' AND source LIKE ?",
                     (f"{pid}:feature:%",))
        for a, b in sorted(info["deps"]):
            conn.execute(
                "INSERT INTO graph_edges(source,target,type,origin,relation_label,updated_at) VALUES(?,?,?,?,?,?)"
                " ON CONFLICT(workspace_id,source,target,type) DO NOTHING",
                (node_id_feature(pid, a), node_id_feature(pid, b), "depends_on", "sync", "import", ts))
        summary[pid] = {"features": len(info["features"]), "dependencies": len(info["deps"]), "analyzer": info["analyzer"]}
    knowledge = sync_knowledge_assets(conn, projects, ts=ts)
    implements = link_implementations(conn, ts)
    for pid in summary:
        summary[pid]["implements"] = implements
        summary[pid]["rules"] = knowledge["rules"]
        summary[pid]["skills"] = knowledge["skills"]
    return summary


def _slug_asset(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-") or "item"


def _md_title_and_desc(path: Path, fallback: str) -> tuple[str, str]:
    title = fallback
    desc = ""
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return title, desc
    in_fm = False
    fm_done = False
    for idx, raw in enumerate(lines):
        s = raw.strip()
        if idx == 0 and s == "---":
            in_fm = True
            continue
        if in_fm:
            if s == "---":
                in_fm = False
                fm_done = True
                continue
            if s.lower().startswith("name:") and title == fallback:
                v = s.split(":", 1)[1].strip().strip("'\"")
                if v:
                    title = v
            elif s.lower().startswith("description:") and not desc:
                v = s.split(":", 1)[1].strip().strip("'\"")
                if v and not v.startswith((">", "|")):
                    desc = v[:220]
            continue
        if s.startswith("# ") and title == fallback:
            title = re.sub(r"^[^\wÀ-ÿ]+", "", s[2:].strip()).strip() or fallback
            continue
        if s and not s.startswith(("#", ">", "---", "|", "```")) and not desc:
            desc = s[:220]
            if fm_done or title != fallback:
                break
    return title, desc


_UNIVERSAL_RULE_PREFIXES = ("00-", "01-", "02-", "03-", "04-", "10-")
_UNIVERSAL_SKILL_SLUGS = {
    "code-review",
    "find-skills",
    "global-workflow-standards",
    "grill-me",
    "task-deduplication-and-bugfix-reopen",
    "team-handoff",
}
_GENERIC_PROJECT_NAMES = {"app", "api", "backend", "frontend", "web", "mobile", "core", "common", "shared", "service", "demo", "test"}

# Reglas de detección de stack para activos en core-rules/ y skills/.
# Cada entrada: (tokens_en_slug_o_encabezado, stacks_requeridos_en_proyecto)
_STACK_ASSET_RULES: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (
        ("flutter", "dart", "bloc", "cubit", "getit", "dio", "pubspec", "pub-package", "fl-chart", "magpie", "clean-architecture-feature"),
        ("flutter", "dart"),
    ),
    (("isar",), ("isar", "flutter")),
    (("swift", "bluetooth", "ble", "proximity", "nfc"), ("ble", "nfc", "mobile", "flutter")),
    (("mobile-app", "mobile-security", "biometric", "offline-ledger", "offline-proximity"), ("mobile", "flutter")),
    (("postgresql", "postgres", "pgvector", "psql"), ("postgresql",)),
    (("spring", "spring-boot", "maven", "hibernate", "jpa"), ("spring", "java")),
    (("fastapi", "pydantic", "pytest", "sqlalchemy"), ("python", "fastapi")),
    (("react", "vite", "tailwind", "nextjs", "vue", "svelte"), ("react", "frontend")),
    (("motion-", "animation", "feedback-states", "stitch-ui"), ("frontend", "mobile", "flutter")),
]


def _project_stack_profile(project: dict[str, Any]) -> set[str]:
    """Infiere etiquetas de stack reales del proyecto (metadatos + manifiestos en raíz/subcarpetas)."""
    tags: set[str] = set()
    raw = " ".join(str(project.get(k) or "") for k in ("stack", "analyzer", "description")).lower()
    for token, mapped in (
        ("flutter", ("flutter", "dart", "mobile", "ui")),
        ("dart", ("dart", "flutter", "mobile")),
        ("isar", ("isar", "flutter", "mobile")),
        ("ble", ("ble", "mobile")),
        ("nfc", ("nfc", "mobile")),
        ("python", ("python", "backend")),
        ("fastapi", ("python", "fastapi", "backend")),
        ("django", ("python", "backend")),
        ("java", ("java", "backend")),
        ("spring", ("java", "spring", "backend")),
        ("react", ("react", "js", "frontend", "web", "ui")),
        ("vite", ("js", "frontend", "web", "ui")),
        ("vue", ("js", "frontend", "web", "ui")),
        ("next", ("react", "js", "frontend", "web", "ui")),
        ("typescript", ("js", "frontend", "web")),
        ("postgres", ("postgresql", "backend")),
        ("pgvector", ("postgresql", "backend")),
        ("go", ("go", "backend")),
    ):
        if re.search(rf"\b{re.escape(token)}\b", raw):
            tags.update(mapped)

    root = Path(str(project.get("path") or ""))
    if root.is_dir():
        pub = root / "pubspec.yaml"
        if pub.is_file():
            tags.update(("flutter", "dart", "mobile", "ui"))
            try:
                ptxt = pub.read_text(encoding="utf-8", errors="ignore").lower()
                if "isar" in ptxt:
                    tags.add("isar")
                if any(k in ptxt for k in ("blue", "ble", "nfc")):
                    tags.update(("ble", "nfc"))
            except OSError:
                pass
        for req_f in (root / "requirements.txt", root / "backend" / "requirements.txt", root / "pyproject.toml", root / "backend" / "pyproject.toml"):
            if req_f.is_file():
                tags.update(("python", "backend"))
                try:
                    rtxt = req_f.read_text(encoding="utf-8", errors="ignore").lower()
                    if "fastapi" in rtxt:
                        tags.add("fastapi")
                    if any(k in rtxt for k in ("psycopg", "asyncpg", "postgres", "pgvector")):
                        tags.add("postgresql")
                except OSError:
                    pass
        for pom_f in (root / "pom.xml", root / "backend" / "pom.xml"):
            if pom_f.is_file():
                tags.update(("java", "backend"))
                try:
                    jtxt = pom_f.read_text(encoding="utf-8", errors="ignore").lower()
                    if "spring-boot" in jtxt:
                        tags.add("spring")
                    if any(k in jtxt for k in ("postgresql", "postgres")):
                        tags.add("postgresql")
                except OSError:
                    pass
        for pkg_f in (root / "package.json", root / "frontend" / "package.json"):
            if pkg_f.is_file():
                tags.update(("js", "frontend", "web", "ui"))
                try:
                    ntxt = pkg_f.read_text(encoding="utf-8", errors="ignore").lower()
                    if "react" in ntxt:
                        tags.add("react")
                except OSError:
                    pass
    return tags


def _parse_asset_frontmatter(path: Path) -> tuple[dict[str, str], str]:
    """Lee metadatos básicos del frontmatter YAML y un fragmento de encabezado."""
    fm: dict[str, str] = {}
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return fm, ""
    lines = raw.splitlines()
    if lines and lines[0].strip() == "---":
        for line in lines[1:]:
            s = line.strip()
            if s == "---":
                break
            if ":" in s:
                k, v = s.split(":", 1)
                fm[k.strip().lower()] = v.strip().strip("'\"")
    return fm, raw[:900]


_MAX_ASSET_CONTENT_CHARS = 12000


def _read_asset_content(path: Path) -> tuple[str, int, bool]:
    """Lee el Markdown completo de una regla/skill (hasta _MAX_ASSET_CONTENT_CHARS) para almacenarlo en el grafo."""
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return "", 0, False
    total = len(raw)
    if total > _MAX_ASSET_CONTENT_CHARS:
        return raw[:_MAX_ASSET_CONTENT_CHARS], total, True
    return raw, total, False


def _infer_asset_targets(
    *,
    slug: str,
    title: str,
    desc: str,
    kind: str,
    fm: dict[str, str],
    head_text: str,
    projects: list[dict[str, Any]],
    profiles: dict[str, set[str]],
    all_projects: list[dict[str, Any]] | None = None,
) -> tuple[list[str], list[str], str]:
    """Determina a qué proyectos aplica un activo global: (target_pids, matched_stacks, scope_kind)."""
    all_pids = [p["id"] for p in projects]
    known_projects = all_projects if all_projects is not None else projects

    # 1. Frontmatter explícito
    fm_scope = fm.get("scope", "").lower()
    if fm_scope == "global":
        return all_pids, [], "global"
    if fm.get("projects"):
        wanted = {x.strip().lower() for x in re.split(r"[,;\[\]\s]+", fm["projects"]) if x.strip()}
        matched = [p["id"] for p in projects if p["id"].lower() in wanted or str(p.get("name") or "").lower() in wanted]
        return matched, [], "project"
    if fm.get("stacks"):
        wanted_stacks = [x.strip().lower() for x in re.split(r"[,;\[\]\s]+", fm["stacks"]) if x.strip()]
        matched = [pid for pid in all_pids if profiles.get(pid, set()) & set(wanted_stacks)]
        return matched, wanted_stacks, "stack"

    # 2. Reglas y skills transversales obligatorias
    if kind == "rule" and (slug == "orchestrator" or slug.startswith(_UNIVERSAL_RULE_PREFIXES)):
        return all_pids, [], "global"
    if kind == "skill" and slug in _UNIVERSAL_SKILL_SLUGS:
        return all_pids, [], "global"

    # 3. Reglas de rol/arquitectura en core-rules/ que mencionan explícitamente un proyecto concreto del workspace
    if kind == "rule":
        head_l = f"{title}\n{head_text}".lower()
        explicit_pids: list[str] = []
        for p in known_projects:
            pid = p["id"]
            pname = str(p.get("name") or "").strip().lower()
            candidates = [pid.lower()]
            if pname and pname not in candidates:
                candidates.append(pname)
            for cand in candidates:
                if len(cand) < 4 or cand in _GENERIC_PROJECT_NAMES:
                    continue
                if re.search(rf"\b(?:proyecto|de|para|en)\s+\**{re.escape(cand)}\**\b", head_l):
                    explicit_pids.append(pid)
                    break
        if explicit_pids:
            # Solo devolver aquellos proyectos presentes en la sincronización actual (evita fugas al sincronizar 1 proyecto)
            allowed = set(all_pids)
            return sorted(p for p in set(explicit_pids) if p in allowed), [], "project"

    # 4. Clasificación por firma de stack en slug + título + descripción
    haystack = f"{slug} {title} {desc}".lower()
    matched_stacks: list[str] = []
    required_sets: list[set[str]] = []
    for tokens, req_stacks in _STACK_ASSET_RULES:
        if any(
            (tok in slug) if ("-" in tok) else bool(re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", haystack))
            for tok in tokens
        ):
            required_sets.append(set(req_stacks))
            for st in req_stacks:
                if st not in matched_stacks:
                    matched_stacks.append(st)

    if required_sets:
        union_req = set().union(*required_sets)
        matched_pids = [pid for pid in all_pids if profiles.get(pid, set()) & union_req]
        return matched_pids, matched_stacks, "stack"

    # 5. Por defecto: transversal global
    return all_pids, [], "global"


def sync_knowledge_assets(conn, projects: list[dict], *, ts: str | None = None) -> dict[str, int]:
    """Sincroniza reglas/guías (business_rule) y habilidades (capability) con aristas GOVERNED_BY por stack/alcance."""
    from app.core import config as _cfg
    from app.core.context import current_workspace_id

    ts = ts or now()
    ws = current_workspace_id()
    orch_root = _cfg.ORCH_ROOT
    projects_dir = _cfg.PROJECTS_DIR
    proj_ids = [p["id"] for p in projects]
    if not proj_ids:
        return {"rules": 0, "skills": 0}

    profiles = {p["id"]: _project_stack_profile(p) for p in projects}
    all_known_projects = [
        {"id": r[0], "name": r[1]}
        for r in conn.execute("SELECT id, name FROM projects").fetchall()
    ] or [{"id": p["id"], "name": p.get("name") or p["id"]} for p in projects]
    live_rule_ids: set[str] = set()
    live_skill_ids: set[str] = set()
    live_gov_edges: set[tuple[str, str]] = set()

    def _upsert_asset(
        nid: str,
        ckey: str,
        node_kind: str,
        pid: str | None,
        label: str,
        desc: str,
        tags: list[str],
        meta: dict[str, Any],
        target_pids: list[str],
        rel_label: str,
    ) -> None:
        conn.execute(
            "INSERT INTO graph_nodes(id,workspace_id,canonical_key,type,node_kind,direction,project_id,label,description,status,tags,meta,source,updated_at) "
            "VALUES(?,?,?,'use_case',?,'internal',?,?,?,'implemented',?,?,'sync',?) "
            "ON CONFLICT(id) DO UPDATE SET label=excluded.label, description=excluded.description, "
            "tags=excluded.tags, meta=excluded.meta, updated_at=excluded.updated_at",
            (nid, ws, ckey, node_kind, pid, label, desc, json.dumps(tags, ensure_ascii=False),
             json.dumps(meta, ensure_ascii=False), ts),
        )
        for tpid in target_pids:
            src = node_id_project(tpid)
            conn.execute(
                "INSERT INTO graph_edges(workspace_id,source,target,type,relation_label,origin,updated_at) "
                "VALUES(?,?,?,'GOVERNED_BY',?,'sync',?) "
                "ON CONFLICT(workspace_id,source,target,type) DO UPDATE SET relation_label=excluded.relation_label, updated_at=excluded.updated_at",
                (ws, src, nid, rel_label, ts),
            )
            live_gov_edges.add((src, nid))

    # 1. Reglas globales / por stack (core-rules/*.md + ORCHESTRATOR.md)
    global_rule_files: list[Path] = []
    orch_md = orch_root / "ORCHESTRATOR.md"
    if orch_md.is_file():
        global_rule_files.append(orch_md)
    core_rules_dir = orch_root / "core-rules"
    if core_rules_dir.is_dir():
        global_rule_files.extend(sorted(core_rules_dir.glob("*.md")))
    for rf in global_rule_files:
        slug = _slug_asset(rf.stem)
        nid = f"rule:global:{slug}"
        live_rule_ids.add(nid)
        title, desc = _md_title_and_desc(rf, rf.stem)
        fm, head_txt = _parse_asset_frontmatter(rf)
        content_md, content_chars, content_trunc = _read_asset_content(rf)
        rel = rf.relative_to(orch_root).as_posix()
        targets, stacks, scope_kind = _infer_asset_targets(
            slug=slug, title=title, desc=desc, kind="rule", fm=fm, head_text=head_txt,
            projects=projects, profiles=profiles, all_projects=all_known_projects,
        )
        mandatory = slug == "orchestrator" or slug.startswith(_UNIVERSAL_RULE_PREFIXES)
        rel_lbl = "global rule" if scope_kind == "global" else (f"{scope_kind} rule")
        tags = sorted(set([scope_kind, "rule", *(["mandatory"] if mandatory else []), *stacks]))
        _upsert_asset(
            nid, nid, "business_rule", None, title, desc or f"Regla ({rel})",
            tags,
            {
                "scope": scope_kind,
                "kind": "rule",
                "path": rel,
                "mandatory": mandatory,
                "target_stacks": stacks,
                "matched_projects": targets,
                "content": content_md,
                "content_chars": content_chars,
                "content_truncated": content_trunc,
            },
            targets, rel_lbl,
        )

    # 2. Habilidades globales / por stack (skills/*/SKILL.md)
    skills_dir = orch_root / "skills"
    if skills_dir.is_dir():
        for sf in sorted(skills_dir.glob("*/SKILL.md")):
            folder = sf.parent.name
            slug = _slug_asset(folder)
            nid = f"cap:skill:{slug}"
            live_skill_ids.add(nid)
            title, desc = _md_title_and_desc(sf, folder)
            fm, head_txt = _parse_asset_frontmatter(sf)
            content_md, content_chars, content_trunc = _read_asset_content(sf)
            rel = sf.relative_to(orch_root).as_posix()
            targets, stacks, scope_kind = _infer_asset_targets(
                slug=slug, title=title, desc=desc, kind="skill", fm=fm, head_text=head_txt,
                projects=projects, profiles=profiles, all_projects=all_known_projects,
            )
            rel_lbl = "global skill" if scope_kind == "global" else (f"{scope_kind} skill")
            tags = sorted(set([scope_kind, "skill", *stacks]))
            _upsert_asset(
                nid, nid, "capability", None, title, desc or f"Skill ({rel})",
                tags,
                {
                    "scope": scope_kind,
                    "kind": "skill",
                    "path": rel,
                    "skill_id": f"global:{folder}",
                    "mandatory": False,
                    "target_stacks": stacks,
                    "matched_projects": targets,
                    "content": content_md,
                    "content_chars": content_chars,
                    "content_truncated": content_trunc,
                },
                targets, rel_lbl,
            )

    # 3. Reglas y habilidades propias de cada proyecto
    for pid in proj_ids:
        prules = projects_dir / pid / "rules"
        if prules.is_dir():
            for rf in sorted(prules.glob("*.md")):
                slug = _slug_asset(rf.stem)
                nid = f"rule:{pid}:{slug}"
                live_rule_ids.add(nid)
                title, desc = _md_title_and_desc(rf, rf.stem)
                content_md, content_chars, content_trunc = _read_asset_content(rf)
                rel = rf.relative_to(orch_root).as_posix()
                _upsert_asset(
                    nid, nid, "business_rule", pid, title, desc or f"Regla de {pid} ({rel})",
                    ["project", "rule", "mandatory"],
                    {
                        "scope": "project",
                        "kind": "rule",
                        "path": rel,
                        "mandatory": True,
                        "content": content_md,
                        "content_chars": content_chars,
                        "content_truncated": content_trunc,
                    },
                    [pid], "project rule",
                )
        pskills = projects_dir / pid / "skills"
        if pskills.is_dir():
            for sf in sorted(pskills.glob("*/SKILL.md")):
                folder = sf.parent.name
                slug = _slug_asset(folder)
                nid = f"cap:skill:{pid}:{slug}"
                live_skill_ids.add(nid)
                title, desc = _md_title_and_desc(sf, folder)
                content_md, content_chars, content_trunc = _read_asset_content(sf)
                rel = sf.relative_to(orch_root).as_posix()
                _upsert_asset(
                    nid, nid, "capability", pid, title, desc or f"Skill de {pid} ({rel})",
                    ["project", "skill"],
                    {
                        "scope": "project",
                        "kind": "skill",
                        "path": rel,
                        "skill_id": f"{pid}:{folder}",
                        "mandatory": False,
                        "content": content_md,
                        "content_chars": content_chars,
                        "content_truncated": content_trunc,
                    },
                    [pid], "project skill",
                )

    # 4. Podar aristas GOVERNED_BY obsoletas de los proyectos sincronizados (ej. skills de otro stack)
    synced_pnodes = {node_id_project(pid) for pid in proj_ids}
    old_gov = conn.execute(
        "SELECT id, source, target FROM graph_edges WHERE workspace_id=? AND origin='sync' AND type='GOVERNED_BY'",
        (ws,),
    ).fetchall()
    for eid, src, tgt in old_gov:
        if src in synced_pnodes and (src, tgt) not in live_gov_edges:
            conn.execute("DELETE FROM graph_edges WHERE id=?", (eid,))

    # 5. Podar reglas/skills de sync borradas del disco
    live_all = live_rule_ids | live_skill_ids
    existing_assets = conn.execute(
        "SELECT id, project_id FROM graph_nodes WHERE workspace_id=? AND source='sync' AND node_kind IN ('business_rule','capability')",
        (ws,),
    ).fetchall()
    for nid, apid in existing_assets:
        if nid not in live_all and (apid is None or apid in proj_ids):
            conn.execute("DELETE FROM graph_nodes WHERE id=?", (nid,))

    return {"rules": len(live_rule_ids), "skills": len(live_skill_ids)}
