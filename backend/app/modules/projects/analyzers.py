"""Analizadores declarativos: leen cualquier lenguaje a partir de una especificación JSON.

Presets incluidos en app/analyzers/*.json; los del usuario viven en ~/.ai-orchestrator/analyzers/*.json
(un archivo con el mismo id sustituye al preset). Campos de la especificación:

  id, name, description, priority (mayor = se detecta antes)
  detect: [globs]            un archivo que delata la tecnología (relativo a la raíz del proyecto)
  detect_contains: regex     opcional: alguno de esos archivos debe contener esto
  strategy: dirs | descend | marker | manifest
     dirs      → módulos = subcarpetas de cada carpeta de `roots`
     descend   → baja por `roots` mientras haya una sola subcarpeta (paquetes Java com/acme/app) y usa sus hijas
     marker    → la carpeta del primer archivo de `marker.glob` que contenga `marker.contains` (@SpringBootApplication)
     manifest  → cada carpeta que contenga un archivo de `manifest` es un módulo (*.csproj, apps.py…)
  roots: [rutas], marker: {glob: [...], contains: regex}, manifest: [globs], files_as_modules: bool
  single_manifest: "folders" → si solo hay un manifiesto, sus subcarpetas son los módulos
  extensions: [".java", …], exclude: [carpetas], bare_imports: bool, aliases: [prefijos como "crate"]
  imports: [{pattern: regex con un grupo, mode: qualified | path, sep: regex del separador}]
  include_roots: [carpetas]  para imports de tipo path (#include "x/y.h")
  tests: {dirs: [...], files: [globs de nombre], content: regex}
  tags: {etiqueta: regex}    etiquetas por contenido (controller, service, entity…)
  metrics: {nombre: regex}   recuentos que se guardan en el nodo (endpoints…)
"""
import fnmatch
import json
import re
from pathlib import Path

from app.core.config import ORCH_ROOT

PRESETS_DIR = Path(__file__).resolve().parents[2] / "analyzers"
USER_DIR = ORCH_ROOT / "analyzers"
DEFAULT_EXCLUDE = {"node_modules", "build", "target", "bin", "obj", "dist", "out", "vendor", ".git", ".gradle", ".idea",
                   ".vscode", "Pods", "DerivedData", "__pycache__", ".venv", "venv", "deps", "_build", ".dart_tool",
                   "coverage", ".next", ".nuxt", "tmp", "log", "storage", "public"}
STRATEGIES = {"dirs", "descend", "marker", "manifest"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
MAX_FILE = 300_000
MAX_FILES_PER_MODULE = 4000


class SpecError(ValueError):
    pass


# ---------------------------------------------------------------- carga y validación
def validate(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise SpecError("La especificación debe ser un objeto JSON")
    if not ID_RE.match(str(spec.get("id", ""))):
        raise SpecError("id: minúsculas, números y guiones (máx. 40)")
    if not str(spec.get("name", "")).strip():
        raise SpecError("name es obligatorio")
    if not spec.get("detect") or not isinstance(spec["detect"], list):
        raise SpecError("detect: lista de archivos que delatan la tecnología (p. ej. [\"go.mod\"])")
    if not spec.get("extensions"):
        raise SpecError("extensions: lista de extensiones de código (p. ej. [\".go\"])")
    strat = spec.get("strategy", "dirs")
    if strat not in STRATEGIES:
        raise SpecError(f"strategy debe ser una de: {', '.join(sorted(STRATEGIES))}")
    if strat in ("dirs", "descend") and not spec.get("roots"):
        raise SpecError(f"La estrategia {strat} necesita roots")
    if strat == "marker" and not (spec.get("marker") or {}).get("glob"):
        raise SpecError("La estrategia marker necesita marker.glob")
    if strat == "manifest" and not spec.get("manifest"):
        raise SpecError("La estrategia manifest necesita manifest")
    for key in ("detect", "roots", "manifest", "include_roots"):
        for g in spec.get(key, []) or []:
            if str(g).startswith("/") or ".." in str(g).split("/"):
                raise SpecError(f"{key}: rutas relativas al proyecto, sin «..» ni «/» inicial")
    regexes = [spec.get("detect_contains"), (spec.get("marker") or {}).get("contains"), (spec.get("tests") or {}).get("content")]
    regexes += [i.get("pattern") for i in spec.get("imports", []) or []] + [i.get("sep") for i in spec.get("imports", []) or []]
    regexes += list((spec.get("tags") or {}).values()) + list((spec.get("metrics") or {}).values())
    for rx in regexes:
        if rx:
            try:
                re.compile(rx, re.M)
            except re.error as e:
                raise SpecError(f"Expresión regular no válida «{rx}»: {e}")
    for imp in spec.get("imports", []) or []:
        if imp.get("mode", "qualified") not in ("qualified", "path"):
            raise SpecError("imports.mode debe ser qualified o path")
    return spec


def _load_dir(d: Path, source: str) -> dict[str, dict]:
    out = {}
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            spec = validate(json.loads(f.read_text(encoding="utf-8")))
            out[spec["id"]] = {**spec, "_source": source, "_file": str(f)}
        except (json.JSONDecodeError, SpecError):
            continue  # un archivo roto no tumba al resto
    return out


def load_all() -> dict[str, dict]:
    """Presets + analizadores del usuario (los del usuario sustituyen al preset con el mismo id)."""
    return {**_load_dir(PRESETS_DIR, "preset"), **_load_dir(USER_DIR, "user")}


# ---------------------------------------------------------------- detección
def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore") if p.stat().st_size <= MAX_FILE else ""
    except OSError:
        return ""


def _excluded(p: Path, root: Path, extra: set) -> bool:
    try:
        parts = p.relative_to(root).parts
    except ValueError:
        return True
    return any(x in DEFAULT_EXCLUDE or x in extra or (x.startswith(".") and x not in (".",)) for x in parts[:-1])


def matches(root: Path, spec: dict) -> bool:
    contains = re.compile(spec["detect_contains"]) if spec.get("detect_contains") else None
    for pat in spec["detect"]:
        for f in root.glob(pat):
            if _excluded(f, root, set()):
                continue
            if not contains or (f.is_file() and contains.search(_read(f))):
                return True
    return False


# ---------------------------------------------------------------- módulos
def _descend(d: Path, exts: set) -> Path:
    while d.is_dir():
        subs = [x for x in d.iterdir() if x.is_dir() and not x.name.startswith(".")]
        has_code = any(x.is_file() and x.suffix in exts for x in d.iterdir())
        if len(subs) == 1 and not has_code:
            d = subs[0]
        else:
            break
    return d


def _roots(root: Path, spec: dict, exts: set) -> list[Path]:
    strat = spec.get("strategy", "dirs")
    if strat == "marker":
        m = spec["marker"]
        rx = re.compile(m["contains"]) if m.get("contains") else None
        for pat in m["glob"]:
            for f in sorted(root.glob(pat)):
                if f.is_file() and not _excluded(f, root, set()) and (not rx or rx.search(_read(f))):
                    return [f.parent]
        # sin marcador: como descend sobre roots
        return [_descend(root / r, exts) for r in spec.get("roots", []) if (root / r).is_dir()]
    if strat == "descend":
        return [_descend(root / r, exts) for r in spec["roots"] if (root / r).is_dir()]
    if strat == "manifest":
        dirs = sorted({f.parent for pat in spec["manifest"] for f in root.glob(pat)
                       if not _excluded(f, root, set(spec.get("exclude", [])))})
        if len(dirs) == 1 and spec.get("single_manifest") == "folders":
            return dirs
        return [("manifest", dirs)]  # marcador especial: cada carpeta es un módulo
    out = []
    for r in spec["roots"]:
        out += [p for p in sorted(root.glob(r)) if p.is_dir()]
    return out


def _code_files(d: Path, root: Path, exts: set, extra_ex: set) -> list[Path]:
    files = []
    for f in d.rglob("*"):
        if f.suffix in exts and f.is_file() and not _excluded(f, root, extra_ex):
            files.append(f)
            if len(files) >= MAX_FILES_PER_MODULE:
                break
    return files


def modules(root: Path, spec: dict) -> tuple[dict[str, dict], list[Path]]:
    """{nombre: {"dir": Path, "files": [Path]}} y las carpetas raíz usadas."""
    exts = set(spec["extensions"])
    extra_ex = set(spec.get("exclude", []))
    roots = _roots(root, spec, exts)
    mods: dict[str, dict] = {}
    root_dirs: list[Path] = []

    def add(name: str, d: Path, files: list[Path]):
        if not files:
            return
        key = name if name not in mods else f"{d.parent.name}/{name}"
        mods[key] = {"dir": d, "files": files}

    for r in roots:
        if isinstance(r, tuple):  # manifest: cada carpeta es un módulo
            for d in r[1]:
                add(d.name, d, _code_files(d, root, exts, extra_ex))
                root_dirs.append(d.parent)
            continue
        root_dirs.append(r)
        for d in sorted(x for x in r.iterdir() if x.is_dir() and not x.name.startswith(".")
                        and x.name not in DEFAULT_EXCLUDE and x.name not in extra_ex):
            add(d.name, d, _code_files(d, root, exts, extra_ex))
        if spec.get("files_as_modules"):
            for f in sorted(r.iterdir()):
                if f.is_file() and f.suffix in exts and f.stem not in ("main", "lib", "mod", "index", "__init__"):
                    add(f.stem, f, [f])
    return mods, root_dirs


# ---------------------------------------------------------------- análisis
def _norm(s: str) -> str:
    return re.sub(r"[_\-]", "", s.lower())


def _exists_like(p: Path, exts: set) -> bool:
    """El destino de un import por ruta: el archivo tal cual, con alguna extensión del lenguaje o como carpeta/index."""
    if p.exists():
        return True
    return any(p.with_name(p.name + e).exists() or (p / f"index{e}").exists() for e in exts)


def _is_test(f: Path, root: Path, tests: dict) -> bool:
    rel = str(f.relative_to(root)).replace("\\", "/")
    if any(rel.startswith(d.rstrip("/") + "/") for d in tests.get("dirs", [])):
        return True
    return any(fnmatch.fnmatch(f.name, g) for g in tests.get("files", []))


def analyze(root: Path, spec: dict) -> dict:
    mods, root_dirs = modules(root, spec)
    if not mods:
        return {"features": {}, "deps": set()}
    tests = spec.get("tests") or {}
    test_rx = re.compile(tests["content"], re.M) if tests.get("content") else None
    names = {_norm(n.split("/")[-1]): n for n in mods}
    full_names = {n.lower(): n for n in mods}
    root_names = {_norm(d.name) for d in root_dirs} | {_norm(a) for a in spec.get("aliases", [])}
    root_prefixes = [d.name.lower() for d in root_dirs]
    imports = [{"rx": re.compile(i["pattern"], re.M), "mode": i.get("mode", "qualified"),
                "sep": re.compile(i.get("sep") or r"[./\\:]+")} for i in spec.get("imports", []) or []]
    tag_rx = {k: re.compile(v, re.M) for k, v in (spec.get("tags") or {}).items()}
    metric_rx = {k: re.compile(v, re.M) for k, v in (spec.get("metrics") or {}).items()}
    include_roots = [root / r for r in spec.get("include_roots", [])]

    # Archivos de test fuera de los módulos (src/test/java, tests/…)
    outside_tests = []
    for d in tests.get("dirs", []):
        base = root / d
        if base.is_dir():
            outside_tests += [str(f.relative_to(root)).lower() for f in base.rglob("*")
                              if f.is_file() and f.suffix in set(spec["extensions"])][:20000]

    def module_of_path(p: Path) -> str | None:
        try:
            p = p.resolve()
        except OSError:
            return None
        for n, m in mods.items():
            d = m["dir"].resolve()
            if p == d or d in p.parents or (d.is_file() and p.with_suffix("") == d.with_suffix("")):
                return n
        return None

    def module_of_qualified(q: str, current: str, sep: re.Pattern) -> str | None:
        ql = q.lower()
        for fn_, n in full_names.items():  # nombres completos con puntos (proyectos .NET)
            if "." in fn_ and (ql == fn_ or ql.startswith(fn_ + ".")) and n != current:
                return n
        segs = [s for s in sep.split(q) if s]
        for i, s in enumerate(segs):
            n = names.get(_norm(s))
            if not n or n == current:
                continue
            prev = _norm(segs[i - 1]) if i else None
            joined = ".".join(segs[:i]).lower()
            if (i == 0 and spec.get("bare_imports")) or (prev and prev in root_names) or \
                    any(joined.endswith(rp) for rp in root_prefixes if rp):
                return n
        return None

    exts = set(spec["extensions"])
    features, deps = {}, set()
    for name, m in mods.items():
        code = [f for f in m["files"] if not _is_test(f, root, tests)]
        own_tests = len(code) != len(m["files"])
        key = name.split("/")[-1].lower()
        has_tests = own_tests or any(f"/{key}/" in t or Path(t).name.startswith(key) for t in outside_tests)
        tag_counts = {k: 0 for k in tag_rx}
        metrics = {k: 0 for k in metric_rx}
        for f in code:
            src = _read(f)
            if not src:
                continue
            if test_rx and not has_tests and test_rx.search(src):
                has_tests = True
            for k, rx in tag_rx.items():
                if rx.search(src):
                    tag_counts[k] += 1
            for k, rx in metric_rx.items():
                metrics[k] += len(rx.findall(src))
            for imp in imports:
                for target in imp["rx"].findall(src):
                    target = target if isinstance(target, str) else next((t for t in target if t), "")
                    if not target:
                        continue
                    if imp["mode"] == "path":
                        dest = None
                        for base in [f.parent, *include_roots]:
                            cand = base / target
                            if not _exists_like(cand, exts):
                                continue  # solo rutas reales: evita atribuir el import al propio módulo
                            dest = module_of_path(cand)
                            if dest:
                                break
                    else:
                        dest = module_of_qualified(target, name, imp["sep"])
                    if dest and dest != name:
                        deps.add((name, dest))
        try:
            rel = str(m["dir"].relative_to(root))
        except ValueError:
            rel = str(m["dir"])
        tags = [k for k, v in tag_counts.items() if v]
        features[name] = {"status": "tested" if has_tests and code else "implemented" if code else "planned",
                          "layers": tags, "files": len(code), "path": rel, "usecases": 0, "blocs": 0,
                          "has_tests": has_tests, "meta": {**{f"n_{k}": v for k, v in tag_counts.items() if v},
                                                           **{k: v for k, v in metrics.items() if v}}}
    return {"features": features, "deps": deps}

