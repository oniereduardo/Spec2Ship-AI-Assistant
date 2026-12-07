"""PROJECT_MAP.md: mapa del código de un proyecto para que los agentes no lo exploren a ciegas (Map-First).

Sirve para cualquier lenguaje con analizador (Flutter, JS/TS, Python y los declarativos: Spring Boot, Go, .NET…):
- usa los componentes detectados en la raíz y en las subcarpetas (monorepos: backend/ + frontend/…);
- dibuja el árbol de las carpetas de código de cada componente con las extensiones de su lenguaje;
- añade la tabla de módulos (casos de uso) y sus dependencias.
Sin analizador, dibuja el árbol de la raíz con todas las extensiones de código conocidas.
No escribe en el repositorio salvo que se pida (write_to_repo).
"""
import os
from pathlib import Path

from app.modules.memory_graph import sync as graph_sync
# Carpetas que nunca se dibujan (además de las ocultas): dependencias, compilados, cachés y plataformas de Flutter.
IGNORE_DIRS = {"node_modules", "build", "dist", "out", "target", "bin", "obj", "vendor", "__pycache__", ".venv", "venv",
               "coverage", "generated", "Pods", "DerivedData", "deps", "_build", ".next", ".nuxt", "tmp", "log"}
FLUTTER_IGNORE = {"ios", "android", "web", "windows", "macos", "linux", "test"}
GENERATED = (".g.dart", ".freezed.dart", ".mocks.dart", ".min.js", ".min.css", ".pb.go", ".designer.cs")
MAX_FILES = 4000

TEXT = {
    "es": {"structure": "## 📂 Estructura del código", "flutter": "## 📂 Architecture Structure (Clean Architecture)",
           "stack": "## 🧭 Tecnologías detectadas", "none": "Sin analizador: árbol de la raíz con las extensiones de código conocidas.",
           "modules": "## 🧩 Módulos (casos de uso)", "cols": "| Módulo | Ruta | Archivos | Estado | Depende de |",
           "more": "… {n} archivos más (mapa recortado a {max})", "empty": "No se encontraron archivos de código.",
           "rules": "## ⚡ Core Rules for Agents",
           "r1": "1. No escanear todo el proyecto. Consultar este mapa primero.",
           "r2": "2. Leer únicamente los archivos del módulo afectado por la tarea.",
           "r3": "3. Si agregas, eliminas o mueves archivos/módulos, regenera el mapa: {hint}",
           "status": {"tested": "con tests", "implemented": "implementado", "planned": "planificado"}},
    "en": {"structure": "## 📂 Code structure", "flutter": "## 📂 Architecture Structure (Clean Architecture)",
           "stack": "## 🧭 Detected technologies", "none": "No analyzer: tree of the root with all known code extensions.",
           "modules": "## 🧩 Modules (use cases)", "cols": "| Module | Path | Files | Status | Depends on |",
           "more": "… {n} more files (map capped at {max})", "empty": "No code files found.",
           "rules": "## ⚡ Core Rules for Agents",
           "r1": "1. Do not scan the whole project. Read this map first.",
           "r2": "2. Only read the files of the module affected by the task.",
           "r3": "3. If you add, delete or move files/modules, regenerate the map: {hint}",
           "status": {"tested": "tested", "implemented": "implemented", "planned": "planned"}},
}


def _lang() -> str:
    try:
        from app.core import settings
        return "en" if settings.load().get("language") == "en" else "es"
    except Exception:  # noqa: BLE001 — el idioma nunca debe impedir generar el mapa
        return "es"


def _tree(src: Path, project_root: Path, exts: set[str], skip: set[str], budget: list[int]) -> list[str]:
    """Árbol de `src` con los archivos de código; las carpetas sin código no se dibujan."""
    if not src.is_dir():
        return []
    keep = lambda d: not d.startswith(".") and d not in IGNORE_DIRS and d not in skip and \
        Path(d).suffix not in graph_sync.BUNDLE_SUFFIXES  # noqa: E731
    is_code = lambda f: Path(f).suffix in exts and not f.endswith(GENERATED)  # noqa: E731
    # Carpetas que contienen código en algún nivel (para no dibujar ramas vacías).
    with_code: set[Path] = set()
    for cur, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if keep(d)]
        if any(is_code(f) for f in files):
            p = Path(cur)
            while p not in with_code:
                with_code.add(p)
                if p == src:
                    break
                p = p.parent
    if src not in with_code:
        return []
    rel_src = src.relative_to(project_root).as_posix()
    lines = [f"- `/{rel_src}`" if rel_src != "." else "- `/`"]
    for cur, dirs, files in os.walk(src):
        here = Path(cur)
        dirs[:] = sorted(d for d in dirs if keep(d) and here / d in with_code)
        level = len(here.relative_to(src).parts)
        if level:
            lines.append(f"{'  ' * level}- `{here.name}/`")
        for f in sorted(x for x in files if is_code(x)):
            if budget[0] <= 0:
                budget[1] += 1
                continue
            budget[0] -= 1
            lines.append(f"{'  ' * (level + 1)}- `{f}`")
    return lines


def generate_tree(project_root: Path, orch_hint: str, analyzer: str = "auto") -> str:
    t = TEXT[_lang()]
    info = graph_sync.analyze_project(project_root, analyzer or "auto") if project_root.is_dir() else \
        {"features": {}, "deps": set(), "components": [], "analyzer": "manual"}
    comps = info.get("components") or []
    names = {k: v["name"] for k, v in graph_sync.registry().items()}
    only_flutter = len(comps) == 1 and comps[0]["analyzer"] == "flutter" and comps[0]["path"] == "."
    lines = ["# 🗺️ Project Global Map & Context\n"]

    if comps and not only_flutter:
        lines.append(t["stack"] + "\n")
        for c in comps:
            where = "/" if c["path"] == "." else f"/{c['path']}"
            lines.append(f"- `{where}` → {names.get(c['analyzer'], c['analyzer'])}")
        lines.append("")
    lines.append((t["flutter"] if only_flutter else t["structure"]) + "\n")

    budget = [MAX_FILES, 0]  # [archivos que quedan, archivos omitidos]
    drawn: list[Path] = []
    body: list[str] = []
    targets = [(project_root / c["path"], c["analyzer"]) for c in comps] or [(project_root, None)]
    if not comps:
        body.append(f"_{t['none']}_\n")
    for comp_dir, kind in targets:
        roots, exts = graph_sync.source_roots(kind, comp_dir) if kind else ([comp_dir], graph_sync.all_code_extensions())
        skip = FLUTTER_IGNORE if kind in ("flutter", "dart") else set()
        for src in roots:
            src = src.resolve() if src.exists() else src
            if any(src == d or d in src.parents for d in drawn):
                continue
            drawn.append(src)
            body += _tree(src, project_root.resolve(), exts, skip, budget)
    if budget[1]:
        body.append(f"\n_{t['more'].format(n=budget[1], max=MAX_FILES)}_")
    lines += body or [t["empty"]]

    if info["features"]:
        deps: dict[str, list[str]] = {}
        for a, b in sorted(info["deps"]):
            deps.setdefault(a, []).append(b)
        lines += ["", t["modules"] + "\n", t["cols"], "| --- | --- | ---: | --- | --- |"]
        for n, f in sorted(info["features"].items()):
            lines.append(f"| `{n}` | `{f['path']}` | {f['files']} | {t['status'].get(f['status'], f['status'])} | "
                         f"{', '.join(f'`{d}`' for d in deps.get(n, [])) or '—'} |")

    lines += ["", t["rules"], t["r1"], t["r2"], t["r3"].format(hint=orch_hint)]
    return "\n".join(lines) + "\n"
