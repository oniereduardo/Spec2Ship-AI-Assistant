"""Plantillas de módulo: generan la estructura de carpetas y archivos de un módulo nuevo dentro de un proyecto.

Cada plantilla es una carpeta `~/.ai-orchestrator/templates/<id>/` con:

- `template.json`: {name, description, analyzers: [...], variables: [{name, label, pattern, default, detect,
  example}], next_steps: [...]}
- `files/`: el árbol que se crea, relativo a la raíz del componente (p. ej. `lib/features/{{name_snake}}/…` o
  `src/main/java/{{package_path}}/{{name_flat}}/…`). Los marcadores valen en rutas y contenidos.

Marcadores: `{{var}}` (tal cual), `{{var_snake}}`, `{{var_kebab}}`, `{{var_camel}}`, `{{var_pascal}}`,
`{{var_flat}}` (minúsculas sin separadores), `{{var_upper}}` (MAYÚSCULAS_CON_GUIONES_BAJOS), `{{var_path}}`
(a.b.c → a/b/c) y `{{Var}}` (= `{{var_pascal}}`, p. ej. `{{Name}}`). Sin barras verticales: los nombres de archivo
tienen que valer también en Windows.

Nunca se sobrescribe un archivo existente. Las plantillas de serie (app/defaults/templates) se copian a la carpeta
de datos si faltan; las del usuario se editan allí.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.core.config import ORCH_ROOT
from app.modules.memory_graph import sync as graph_sync
TEMPLATES_DIR = ORCH_ROOT / "templates"
_TOKEN = re.compile(r"\{\{\s*([A-Za-z][A-Za-z0-9_]*)\s*\}\}")
FILTERS = ("snake", "kebab", "camel", "pascal", "flat", "upper", "path")
MAX_FILES = 200


class TemplateError(Exception):
    pass


def _words(text: str) -> list[str]:
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(text))
    return [w.lower() for w in re.split(r"[^A-Za-z0-9]+", text) if w]


def transform(value: str, how: str) -> str:
    w = _words(value)
    if how == "snake":
        return "_".join(w)
    if how == "kebab":
        return "-".join(w)
    if how == "pascal":
        return "".join(x[:1].upper() + x[1:] for x in w)
    if how == "camel":
        p = "".join(x[:1].upper() + x[1:] for x in w)
        return p[:1].lower() + p[1:]
    if how == "flat":
        return "".join(w)
    if how == "upper":
        return "_".join(w).upper()
    if how == "path":
        return str(value).replace(".", "/")
    return value


def render(text: str, values: dict[str, str]) -> str:
    def sub(m):
        tok = m.group(1)
        if tok in values:
            return values[tok]
        base, _, how = tok.rpartition("_")
        if base in values and how in FILTERS:
            return transform(values[base], how)
        if tok[:1].isupper() and tok.lower() in values:
            return transform(values[tok.lower()], "pascal")
        raise TemplateError(f"Marcador sin valor: {{{{{tok}}}}}")
    return _TOKEN.sub(sub, text)


# ───────────────────────── catálogo ─────────────────────────

def _read(d: Path) -> dict | None:
    f = d / "template.json"
    try:
        meta = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return {"id": d.name, "name": meta.get("name") or d.name, "description": meta.get("description", ""),
            "analyzers": meta.get("analyzers", []), "variables": meta.get("variables", []),
            "next_steps": meta.get("next_steps", []), "dir": str(d),
            "files": sum(1 for p in (d / "files").rglob("*") if p.is_file()) if (d / "files").is_dir() else 0}


def all_templates() -> list[dict]:
    if not TEMPLATES_DIR.is_dir():
        return []
    return [t for d in sorted(TEMPLATES_DIR.iterdir()) if d.is_dir() and (t := _read(d))]


def get(tid: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", tid or "") or tid.startswith("."):
        raise KeyError(tid)
    t = _read(TEMPLATES_DIR / tid)
    if not t:
        raise KeyError(tid)
    return t


# ───────────────────────── destino y variables detectadas ─────────────────────────

def _dart_package(root: Path) -> str:
    f = root / "pubspec.yaml"
    if f.is_file():
        m = re.search(r"^name:\s*([A-Za-z0-9_]+)", f.read_text(encoding="utf-8", errors="ignore"), re.M)
        if m:
            return m.group(1)
    return ""


def _java_base_package(root: Path) -> str:
    src = root / "src" / "main"
    for f in list(src.rglob("*.java"))[:3000] + list(src.rglob("*.kt"))[:3000] if src.is_dir() else []:
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if "@SpringBootApplication" in text:
            m = re.search(r"^\s*package\s+([\w.]+)", text, re.M)
            if m:
                return m.group(1)
    return ""


def _npm_name(root: Path) -> str:
    try:
        return json.loads((root / "package.json").read_text(encoding="utf-8")).get("name", "")
    except (OSError, json.JSONDecodeError):
        return ""


DETECTORS = {"dart_package": _dart_package, "java_base_package": _java_base_package, "npm_name": _npm_name}


def targets(t: dict, project_root: Path, analyzer: str = "auto") -> list[dict]:
    """Componentes del proyecto donde encaja la plantilla (raíz o subcarpetas), con sus variables detectadas."""
    wanted = set(t["analyzers"])
    out = []
    for c in graph_sync.components_for(project_root, analyzer or "auto"):
        if wanted and not (wanted & ({c["analyzer"]} | set(c.get("matches") or []))):
            continue
        detected = {v["name"]: DETECTORS[v["detect"]](c["dir"]) for v in t["variables"] if v.get("detect") in DETECTORS}
        out.append({"path": c["path"], "analyzer": c["analyzer"], "detected": detected})
    if not out and not wanted:
        out.append({"path": ".", "analyzer": "", "detected": {}})
    return out


def _values(t: dict, given: dict, detected: dict) -> dict[str, str]:
    values: dict[str, str] = {}
    for v in t["variables"]:
        name = v["name"]
        raw = str(given.get(name) or "").strip() or detected.get(name) or ""
        if not raw and v.get("default"):
            raw = render(v["default"], values)
        if not raw:
            raise TemplateError(f"Falta «{v.get('label') or name}»")
        if v.get("pattern") and not re.fullmatch(v["pattern"], raw):
            example = f" (ej.: {v['example']})" if v.get("example") else ""
            raise TemplateError(f"«{v.get('label') or name}» no es válido: {raw}{example}")
        values[name] = raw
    return values


def plan(t: dict, project_root: Path, target: str, given: dict, analyzer: str = "auto") -> dict:
    """Archivos que se crearían (sin escribir nada)."""
    comps = {c["path"]: c for c in targets(t, project_root, analyzer)}
    if not comps:
        raise TemplateError(f"La plantilla «{t['name']}» no encaja con ningún componente del proyecto ({', '.join(t['analyzers'])})")
    comp = comps.get(target or "") or (next(iter(comps.values())) if len(comps) == 1 or not target else None)
    if comp is None:
        raise TemplateError(f"La carpeta «{target}» no es un componente válido para esta plantilla")
    base = (project_root / comp["path"]).resolve()
    values = _values(t, given, comp["detected"])
    src = Path(t["dir"]) / "files"
    files = []
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        if f.name == ".DS_Store":
            continue
        rel = render(f.relative_to(src).as_posix(), values)
        if rel.endswith(".tmpl"):
            rel = rel[:-5]
        dest = (base / rel).resolve()
        if base not in dest.parents:
            raise TemplateError(f"Ruta fuera del componente: {rel}")
        try:
            content = render(f.read_text(encoding="utf-8"), values)
        except UnicodeDecodeError:
            content = None  # binario: se copia tal cual
        files.append({"path": dest.relative_to(project_root.resolve()).as_posix(), "exists": dest.exists(),
                      "_dest": dest, "_src": f, "_content": content})
        if len(files) > MAX_FILES:
            raise TemplateError(f"La plantilla genera más de {MAX_FILES} archivos")
    return {"template": t["id"], "target": comp["path"], "values": values, "files": files,
            "next_steps": [render(s, values) for s in t["next_steps"]]}


def public(p: dict) -> dict:
    return {**p, "files": [{"path": f["path"], "exists": f["exists"]} for f in p["files"]]}


def generate(p: dict) -> dict:
    created, skipped = [], []
    for f in p["files"]:
        dest: Path = f["_dest"]
        if dest.exists():
            skipped.append(f["path"])
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if f["_content"] is None:
            dest.write_bytes(f["_src"].read_bytes())
        else:
            dest.write_text(f["_content"], encoding="utf-8")
        created.append(f["path"])
    return {"template": p["template"], "target": p["target"], "values": p["values"],
            "created": created, "skipped": skipped, "next_steps": p["next_steps"]}
