"""Artefactos generados por los agentes (informes, planes, specs…) guardados como Markdown por proyecto.

- Proyecto registrado → ~/.ai-orchestrator/projects/<id>/artifacts/<slug>.md
- Sin proyecto («general») → ~/.ai-orchestrator/artifacts/<slug>.md
Metadatos en frontmatter YAML: title, project, type, tags, author, created, updated.
"""
import re
import subprocess
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

import yaml
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..config import HOME, ORCH_ROOT, PROJECTS_DIR
from ..db import get_conn, rows
from ..events import publish
from ..services import export, standards

router = APIRouter(prefix="/api/artifacts", tags=["artifacts"])
GENERAL = "general"
GENERAL_DIR = ORCH_ROOT / "artifacts"
DOWNLOADS = HOME / "Downloads"
FRONT = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.S)
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,120}\.md$")
MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp"}


class ArtifactIn(BaseModel):
    project_id: str = GENERAL
    title: str = Field(..., min_length=1, max_length=200)
    content: str
    type: str = "documento"
    tags: list[str] = []
    author: str = ""
    name: Optional[str] = Field(None, description="nombre de archivo; si falta se deriva del título")
    overwrite: bool = False
    task_id: Optional[int] = Field(None, description="tarea a la que se relaciona el artefacto")


class ArtifactUpdate(BaseModel):
    content: Optional[str] = None
    title: Optional[str] = None
    type: Optional[str] = None
    tags: Optional[list[str]] = None


class ExportIn(BaseModel):
    format: Literal["pdf", "docx", "md"]
    reveal: bool = False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slug(text: str) -> str:
    s = text.lower()
    for a, b in zip("áéíóúüñ", "aeiouun"):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:80] or "artefacto"


def _projects() -> dict[str, dict]:
    with get_conn() as conn:
        return {p["id"]: p for p in rows(conn.execute("SELECT * FROM projects"))}


def project_prefix(project_id: str) -> str:
    """Devuelve el prefijo <PROJ-CODE> en minúsculas del proyecto (o 'orch' para general)."""
    if not project_id or project_id == GENERAL:
        return "orch"
    with get_conn() as conn:
        r = conn.execute(
            "SELECT code FROM tasks WHERE project_id=? AND code IS NOT NULL AND deleted_at IS NULL ORDER BY id LIMIT 1",
            (project_id,),
        ).fetchone()
    return standards.infer_project_prefix(project_id, r["code"] if r else None)


def _dir(project_id: str, create: bool = False) -> Path:
    if project_id == GENERAL:
        d = GENERAL_DIR
    else:
        if project_id not in _projects():
            raise HTTPException(404, f"Proyecto '{project_id}' no existe")
        d = PROJECTS_DIR / project_id / "artifacts"
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def media_dir(project_id: str, create: bool = False) -> Path:
    d = _dir(project_id, create=create) / "media"
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def _file(project_id: str, name: str) -> Path:
    if not NAME_RE.match(name):
        raise HTTPException(400, "Nombre de artefacto no válido")
    f = _dir(project_id) / name
    if not f.is_file():
        raise HTTPException(404, f"No existe el artefacto {project_id}/{name}")
    return f


def _split(text: str) -> tuple[dict, str]:
    m = FRONT.match(text)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        meta = {}
    return (meta if isinstance(meta, dict) else {}), text[m.end():]


def _compose(meta: dict, body: str) -> str:
    return "---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).strip() + "\n---\n\n" + body.lstrip("\n")


def _title_from(body: str, fallback: str) -> str:
    m = re.search(r"^#\s+(.+)$", body, re.M)
    return m.group(1).strip() if m else fallback


def _meta(project_id: str, f: Path, with_content: bool = False) -> dict:
    text = f.read_text(encoding="utf-8")
    meta, body = _split(text)
    st = f.stat()
    out = {
        "project_id": project_id, "name": f.name, "path": str(f),
        "title": str(meta.get("title") or _title_from(body, f.stem)),
        "type": str(meta.get("type") or "documento"), "tags": meta.get("tags") or [],
        "author": str(meta.get("author") or ""),
        "created": str(meta.get("created") or datetime.fromtimestamp(st.st_ctime, timezone.utc).isoformat(timespec="seconds")),
        "updated": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds"),
        "size": st.st_size, "words": len(re.findall(r"\w+", body)),
        "task": str(meta.get("task") or ""), "task_id": meta.get("task_id"),
    }
    if with_content:
        out["content"] = body
        out["raw"] = text
    return out


def upsert(project_id: str, name: str, title: str, type: str, body: str, **extra) -> dict:
    """Crea o reemplaza un artefacto generado automáticamente (plan, QA, mapa, mensual…)."""
    d = _dir(project_id, create=True)
    f = d / name
    created = _now()
    if f.exists():
        created = _split(f.read_text(encoding="utf-8"))[0].get("created") or created
    meta = {"title": title, "project": project_id, "type": type, "tags": extra.pop("tags", []),
            "author": extra.pop("author", "Spec2Ship AI Assistant"), **extra, "created": created, "updated": _now()}
    f.write_text(_compose(meta, body), encoding="utf-8")
    m = _meta(project_id, f)
    publish("artifact.updated" if created != meta["updated"] else "artifact.created", m)
    return m


def slug(text: str) -> str:
    return _slug(text)


EXAMPLES = [
    ("plan", "Plan técnico · Ejemplo de caso de uso",
     "# Plan técnico · Ejemplo de caso de uso\n\n## 1. Ficha de la Tarea\n\n- **Código y Título:** `PRJ-001` — Implementar caso de uso de ejemplo\n- **Tipo:** `Nueva Funcionalidad`\n- **Estimación y Prioridad:** 4 h · Prioridad **Media**\n- **Objetivo / Valor:** Mostrar un plan estructurado bajo `GLOBAL_TASK_PLANNING_STANDARD`.\n- **Dependencias / Prerrequisitos:** Sin dependencias bloqueantes registradas.\n\n## 2. Alcance Técnico e Impacto\n\n**Archivos a crear / modificar:**\n- `src/use_case.py`: Lógica del caso de uso.\n- `tests/test_use_case.py`: Pruebas unitarias.\n\n**Fuera de alcance (Out of Scope):** Módulos no relacionados.\n\n## 3. Criterios de Aceptación Verificables (Contrato de Prueba)\n\n- `CA-01 [Flujo Principal]: Dado un entorno válido, cuando se ejecuta el caso de uso, entonces retorna el resultado esperado.`\n- `CA-02 [Caso Borde / Error]: Dado un parámetro inválido, cuando se invoca el caso de uso, entonces devuelve error controlado.`\n\n## 4. Plan de Ejecución Atómico (Subtareas)\n\n- [x] Paso 1: Implementar lógica y acceso a datos -> Validación rápida: Pruebas unitarias en verde — **Claude Code**\n- [ ] Paso 2: Integrar UI y cerrar QA -> Validación rápida: Suite E2E sin regresiones — **Antigravity**\n\n## 5. Estrategia de Validación\n\nEjecutar pruebas unitarias y de integración del proyecto antes de mover a `PRUEBAS / QA`.\n"),
    ("qa", "Reporte QA · Ejemplo de ejecución",
     "# Reporte QA · PRJ-001 — Ejemplo de ejecución\n\n## 1. Encabezado y Resumen Ejecutivo\n\n- **Código de Tarea:** `PRJ-001`\n- **Fecha:** 2026-12-06\n- **Tipo de Intervención:** `Nueva Funcionalidad`\n- **Entorno de Ejecución:** Local · Suite automatizada\n- **Veredicto:** **APROBADO**\n\n> [!TIP]\n> Validación completada con 12 pruebas en verde, 0 fallidas y 0 omitidas.\n\n## 2. Trazabilidad de Cambios (Código vs. Plan)\n\n| Commit | Archivo | Tipo (Nuevo/Modificado/Fix) | Descripción del cambio |\n| :--- | :--- | :--- | :--- |\n| `a1b2c3d` | `src/use_case.py` | Nuevo | Implementación del caso de uso |\n\n## 3. Matriz de Pruebas Ejecutadas (Vinculada a los Criterios de Aceptación)\n\n| ID / CA | Escenario / Flujo | Precondición / Datos | Resultado Esperado | Estado (PASS/FAIL/SKIP) | Evidencia (Captura / Log) |\n| :--- | :--- | :--- | :--- | :--- | :--- |\n| `CA-01` | Flujo Principal | Datos válidos | Resultado esperado sin errores | **PASS** | `make test` |\n\n## 4. Hallazgos y Correcciones Aplicadas Durante QA\n\n### Resueltos en el ciclo\n\n#### Hallazgo 1: Manejo de entrada vacía en el caso de uso\n\n- **Archivo:** `src/use_case.py:L10-L14` · **Prueba de regresión:** `tests/test_use_case.py::test_empty_input` · **Commit:** `a1b2c3d`\n\n**Código donde se detectó el error (`src/use_case.py:L10-L14`):**\n\n```python\ndef execute(value: str) -> str:\n    return value.strip().upper()\n```\n\n**Solución aplicada:**\n\n```python\ndef execute(value: str) -> str:\n    if not value or not value.strip():\n        raise ValueError(\"Entrada vacía\")\n    return value.strip().upper()\n```\n\n### Pendientes / Riesgos / Limitaciones de entorno\n\n- Sin limitaciones pendientes.\n\n## 5. Validación Técnica y Evidencias\n\n```text\n$ make test\n12 passed, 0 failed, 0 skipped\n```\n\n### Capturas y artefactos vinculados\n\n- `CA-01` → Log de `make test`\n"),
    ("release", "Notas de versión · Ejemplo 1.0.0",
     "# Notas de versión · Ejemplo 1.0.0\n\n## Novedades\n\n- Primera versión de ejemplo\n\n## Correcciones\n\n- Ninguna\n"),
]


@router.post("/seed-examples")
def seed_examples(body: dict | None = None):
    pid = (body or {}).get("project_id") or GENERAL
    made = [upsert(pid, f"ejemplo-{t}.md", title, t, content, tags=["ejemplo"], author="ejemplo")["name"] for t, title, content in EXAMPLES]
    return {"created": made, "project_id": pid}


@router.delete("/seed-examples")
def remove_examples():
    n = 0
    for pid in [GENERAL, *_projects()]:
        d = _dir(pid)
        for f in d.glob("ejemplo-*.md") if d.is_dir() else []:
            if "ejemplo" in (_split(f.read_text(encoding="utf-8"))[0].get("tags") or []):
                f.unlink()
                n += 1
    publish("artifact.deleted", {"bulk": True})
    return {"deleted": n}


@router.get("")
def list_artifacts(project_id: Optional[str] = None, q: Optional[str] = None, type: Optional[str] = None):
    ids = [project_id] if project_id else [GENERAL, *sorted(_projects())]
    out = []
    for pid in ids:
        d = _dir(pid)
        if d.is_dir():
            for f in sorted(d.glob("*.md")):
                m = _meta(pid, f)
                if type and m["type"] != type:
                    continue
                if q and q.lower() not in f"{m['title']} {m['name']} {' '.join(map(str, m['tags']))}".lower():
                    continue
                out.append(m)
    out.sort(key=lambda m: m["updated"], reverse=True)
    return out


@router.get("/{project_id}/media/{media_path:path}")
def read_artifact_media(project_id: str, media_path: str):
    root = media_dir(project_id).resolve()
    rel = urllib.parse.unquote(media_path).lstrip("/")
    if rel.startswith("media/"):
        rel = rel[len("media/"):]
    if not rel:
        raise HTTPException(400, "Imagen no válida")
    target = (root / rel).resolve()
    if root not in target.parents or target.suffix.lower() not in MEDIA_EXTS:
        raise HTTPException(400, "Imagen no válida")
    if not target.is_file():
        raise HTTPException(404, "Imagen no encontrada en el proyecto")
    return FileResponse(target)


@router.get("/{project_id}/{name}")
def read_artifact(project_id: str, name: str):
    return _meta(project_id, _file(project_id, name), with_content=True)


@router.post("", status_code=201)
def create_artifact(body: ArtifactIn):
    d = _dir(body.project_id, create=True)
    task_row = None
    if body.task_id is not None:
        with get_conn() as conn:
            task_row = conn.execute("SELECT id, code, title FROM tasks WHERE id = ?", (body.task_id,)).fetchone()
        if not task_row:
            raise HTTPException(404, f"La tarea {body.task_id} no existe")
    if body.name:
        name = body.name
    else:
        prefix = (
            (task_row["code"] or f"{project_prefix(body.project_id)}-{task_row['id']}")
            if task_row is not None
            else project_prefix(body.project_id)
        )
        name = standards.standard_artifact_name(prefix, body.type, body.title, "md")
    if not name.endswith(".md"):
        name += ".md"
    if not NAME_RE.match(name):
        raise HTTPException(400, "Nombre de archivo no válido (minúsculas, números, - _ .)")
    f = d / name
    if f.exists() and not body.overwrite:
        stem, i = f.stem, 2
        while (d / f"{stem}-{i}.md").exists():
            i += 1
        f = d / f"{stem}-{i}.md"
    meta_in, content = _split(body.content)  # si el contenido ya traía frontmatter, se fusiona
    meta = {**meta_in, "title": body.title, "project": body.project_id, "type": body.type,
            "tags": body.tags or meta_in.get("tags", []), "author": body.author or meta_in.get("author", ""),
            "created": meta_in.get("created") or _now(), "updated": _now()}
    if task_row is not None:
        meta["task_id"] = task_row["id"]
        meta["task"] = f"{task_row['code'] or '#' + str(task_row['id'])} · {task_row['title']}"
    f.write_text(_compose(meta, content), encoding="utf-8")
    m = _meta(body.project_id, f)
    publish("artifact.created", m)
    return m


@router.put("/{project_id}/{name}")
def update_artifact(project_id: str, name: str, body: ArtifactUpdate):
    f = _file(project_id, name)
    meta, content = _split(f.read_text(encoding="utf-8"))
    if body.content is not None:
        extra, content = _split(body.content)
        meta.update(extra)
    for k in ("title", "type", "tags"):
        v = getattr(body, k)
        if v is not None:
            meta[k] = v
    meta["updated"] = _now()
    f.write_text(_compose(meta, content), encoding="utf-8")
    m = _meta(project_id, f)
    publish("artifact.updated", m)
    return m


@router.delete("/{project_id}/{name}")
def delete_artifact(project_id: str, name: str):
    f = _file(project_id, name)
    trash = ORCH_ROOT / "artifacts" / ".trash"
    trash.mkdir(parents=True, exist_ok=True)
    dest = trash / f"{project_id}__{datetime.now():%Y%m%d-%H%M%S}__{name}"
    f.rename(dest)  # papelera: se puede recuperar a mano
    publish("artifact.deleted", {"project_id": project_id, "name": name})
    return {"deleted": name, "trash": str(dest)}


def _unique(dest: Path) -> Path:
    if not dest.exists():
        return dest
    i = 1
    while (dest.with_name(f"{dest.stem} ({i}){dest.suffix}")).exists():
        i += 1
    return dest.with_name(f"{dest.stem} ({i}){dest.suffix}")


@router.post("/{project_id}/{name}/export")
def export_artifact(project_id: str, name: str, body: ExportIn):
    """Convierte el artefacto y lo copia a ~/Downloads con el formato pedido."""
    f = _file(project_id, name)
    m = _meta(project_id, f, with_content=True)
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    if standards.is_standard_artifact_stem(f.stem):
        export_name = f"{f.stem}.{body.format}"
    else:
        task_prefix = ""
        if m.get("task"):
            mt = re.match(r"^([A-Za-z0-9]+-\d+(?:\.\d+)?)", str(m["task"]).strip())
            if mt:
                task_prefix = mt.group(1)
        export_name = standards.standard_artifact_name(
            task_prefix or project_prefix(project_id), m.get("type") or "doc", m["title"], body.format
        )
    dest = _unique(DOWNLOADS / export_name)
    proj = _projects().get(project_id, {}).get("name", "General")
    meta_line = f"{proj} · {m['type']} · actualizado {m['updated'][:10]}"
    from .. import settings as _settings
    from .projects import find_project_report_icon
    import base64
    import mimetypes
    design = _settings.load().get("report")
    proj_obj = _projects().get(project_id, {})
    icon_file = find_project_report_icon(project_id, proj_obj.get("path", "")) if project_id != "general" else None
    logo_data_uri = ""
    if icon_file and icon_file.is_file():
        mime = mimetypes.guess_type(str(icon_file))[0] or "image/png"
        b64 = base64.b64encode(icon_file.read_bytes()).decode("ascii")
        logo_data_uri = f"data:{mime};base64,{b64}"
    try:
        if body.format == "pdf":
            export.to_pdf(m["content"], m["title"], dest, meta_line, design=design, logo_data_uri=logo_data_uri, base_dir=_dir(project_id))
        elif body.format == "docx":
            export.to_docx(m["content"], m["title"], dest, meta_line, base_dir=_dir(project_id))
        else:
            dest.write_text(m["raw"], encoding="utf-8")
    except (RuntimeError, subprocess.SubprocessError, OSError) as e:
        raise HTTPException(500, f"No se pudo exportar: {e}")
    if body.reveal:
        subprocess.run(["open", "-R", str(dest)], capture_output=True, timeout=5)
    publish("artifact.exported", {"project_id": project_id, "name": name, "format": body.format, "path": str(dest)})
    return {"path": str(dest), "format": body.format, "size": dest.stat().st_size}


@router.post("/reveal")
def reveal(body: dict):
    """Muestra un archivo exportado en Finder (solo dentro de ~/Downloads)."""
    p = Path(str(body.get("path", ""))).expanduser().resolve()
    if DOWNLOADS.resolve() not in p.parents or not p.exists():
        raise HTTPException(400, "Solo archivos dentro de ~/Downloads")
    subprocess.run(["open", "-R", str(p)], capture_output=True, timeout=5)
    return {"revealed": str(p)}
