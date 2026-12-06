"""Asistente de primer uso: escanear el workspace y registrar proyectos."""
import json
import os
import re
import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from typing import Optional

from pydantic import BaseModel, Field

from .. import settings
from ..config import ORCH_ROOT, PROJECTS_DIR
from ..db import get_conn, now, rows
from ..events import publish

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])

PALETTE = ["#7C7CF0", "#2FB67C", "#E5A04B", "#E06C9F", "#4CB8C4", "#82AAFF", "#F5B17A"]
MARKERS = [
    ".git", "pubspec.yaml", "package.json", "pom.xml", "build.gradle", "build.gradle.kts",
    "go.mod", "pyproject.toml", "requirements.txt", "Cargo.toml", "composer.json",
    "Gemfile", "mix.exs", "CMakeLists.txt", "AGENTS.md",
]
SKIP = {"node_modules", ".Trash", "Library", "Applications"}


class ScanIn(BaseModel):
    path: str


class RegisterItem(BaseModel):
    name: str
    path: str
    stack: str = ""
    analyzer: str = "auto"


class RegisterIn(BaseModel):
    projects: list[RegisterItem]
    workspace: str | None = None


def _stack(d: Path) -> str:
    if (d / "pubspec.yaml").exists():
        txt = (d / "pubspec.yaml").read_text(encoding="utf-8", errors="ignore")
        extras = [label for key, label in [("isar", "Isar"), ("flutter_blue", "BLE"), ("nfc_manager", "NFC")] if key in txt]
        return " · ".join(["Flutter", *extras[:2]])
    if (d / "package.json").exists():
        try:
            deps = json.loads((d / "package.json").read_text()).get("dependencies", {})
        except json.JSONDecodeError:
            deps = {}
        for k, label in [("@nestjs/core", "NestJS"), ("next", "Next.js"), ("react", "React"), ("vue", "Vue"), ("express", "Express")]:
            if k in deps:
                return label
        return "Node.js"
    if (d / "pom.xml").exists() or (d / "build.gradle").exists() or (d / "build.gradle.kts").exists():
        for mf in ("pom.xml", "build.gradle", "build.gradle.kts"):
            if (d / mf).exists() and "spring-boot" in (d / mf).read_text(encoding="utf-8", errors="ignore").lower():
                return "Spring Boot"
        return "Java"
    if (d / "go.mod").exists():
        return "Go"
    if (d / "pyproject.toml").exists() or (d / "requirements.txt").exists():
        return "Python"
    if (d / "Cargo.toml").exists():
        return "Rust"
    if (d / "composer.json").exists():
        return "Laravel" if (d / "artisan").exists() else "PHP"
    if (d / "Gemfile").exists():
        return "Ruby"
    if any(d.glob("*.sln")) or any(d.glob("*.csproj")):
        return ".NET"
    return ""


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "project"


@router.get("/detect-agents")
def detect_agents():
    """Detecta qué herramientas de agentes están instaladas en el equipo para preseleccionarlas en el onboarding."""
    home = Path.home()
    checks = {
        "claude": bool(shutil.which("claude") or (home / ".claude").exists()),
        "antigravity": bool((home / ".gemini").exists() or shutil.which("agy")),
        "opencode": bool(shutil.which("opencode") or (home / ".config" / "opencode").exists()),
        "copilot": bool(shutil.which("copilot") or shutil.which("gh") or (home / ".copilot").exists()),
        "codex": bool(shutil.which("codex") or (home / ".codex").exists()),
        "cursor": bool(shutil.which("cursor") or (home / ".cursor").exists()),
    }
    return {"detected": checks}


@router.post("/scan")
def scan(body: ScanIn):
    root = Path(body.path).expanduser().resolve()
    if not root.is_dir():
        raise HTTPException(400, f"No existe la carpeta {root}")
    with get_conn() as conn:
        registered = {r["path"]: r["id"] for r in rows(conn.execute("SELECT id, path FROM projects"))}
    from ..services.graph_sync import detect as detect_analyzer
    from .projects import find_project_icon
    found = []
    for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name not in SKIP):
        markers = [m for m in MARKERS if (d / m).exists()]
        reg_id = registered.get(str(d))
        found.append({
            "name": d.name, "path": str(d), "stack": _stack(d), "markers": markers,
            "detected_analyzer": detect_analyzer(d),
            "registered": str(d) in registered, "project_id": reg_id,
            "has_icon": find_project_icon(reg_id or "", str(d)) is not None,
            "hint": "" if markers else "sin manifiesto de proyecto",
        })
    return {"root": str(root), "found": found}


@router.get("/icon")
def onboarding_icon(path: str):
    """Sirve el icono detectado para un directorio escaneado en onboarding antes de registrarlo."""
    from .projects import find_project_icon
    p = Path(path).expanduser().resolve()
    if not p.is_dir():
        raise HTTPException(404, "Proyecto sin icono")
    icon = find_project_icon("", str(p))
    if not icon:
        raise HTTPException(404, "Proyecto sin icono")
    return FileResponse(icon)


@router.post("/register")
def register(body: RegisterIn):
    created, skipped = [], []
    with get_conn() as conn:
        existing = rows(conn.execute("SELECT id, path, color FROM projects"))
        paths = {p["path"] for p in existing}
        ids = {p["id"] for p in existing}
        used = [p["color"] for p in existing if p["color"]]
        for item in body.projects:
            path = str(Path(item.path).expanduser().resolve())
            if path in paths or not Path(path).is_dir():
                skipped.append(item.name)
                continue
            pid = slugify(item.name)
            while pid in ids:
                pid += "-2"
            color = next((c for c in PALETTE if c not in used), PALETTE[len(used) % len(PALETTE)])
            used.append(color)
            ts = now()
            from ..services.graph_sync import registry as _reg
            analyzer = item.analyzer if item.analyzer in ("auto", "manual", *_reg()) else "auto"
            conn.execute("INSERT INTO projects(id,name,path,description,stack,color,analyzer,created_at,updated_at)"
                         " VALUES(?,?,?,?,?,?,?,?,?)", (pid, item.name, path, "", item.stack, color, analyzer, ts, ts))
            d = PROJECTS_DIR / pid
            (d / "context").mkdir(parents=True, exist_ok=True)
            (d / "project.json").write_text(json.dumps({"id": pid, "name": item.name, "path": path, "description": "",
                                                        "stack": item.stack, "color": color, "analyzer": analyzer}, indent=2, ensure_ascii=False))
            ids.add(pid)
            paths.add(path)
            created.append({"id": pid, "name": item.name, "color": color})
    patch = {"onboarded": True}
    if body.workspace:
        patch["workspace"] = str(Path(body.workspace).expanduser())
    settings.update(patch)
    if created:
        publish("project.created", {"bulk": True, "ids": [c["id"] for c in created]})
    return {"created": created, "skipped": skipped}


# ---------------------------------------------------------------- reglas de partida
PACKS_DIR = Path(__file__).resolve().parents[1] / "templates" / "rules"


def _packs() -> list[dict]:
    meta = json.loads((PACKS_DIR / "packs.json").read_text(encoding="utf-8"))["packs"]
    for p in meta:
        p["files"] = [{"name": f.name, "preview": f.read_text(encoding="utf-8")}
                      for f in sorted((PACKS_DIR / p["id"]).glob("*.md"))] if (PACKS_DIR / p["id"]).is_dir() else []
    return meta


@router.get("/rule-packs")
def rule_packs():
    """Paquetes de reglas iniciales (neutro, Flutter, web, Python) con vista previa de cada archivo."""
    return {"packs": _packs()}


class PackIn(BaseModel):
    pack: str
    project_id: Optional[str] = Field(None, description="vacío = reglas globales (core-rules)")


@router.post("/rule-packs/apply")
def apply_rule_pack(body: PackIn):
    """Copia el paquete en core-rules o en projects/<id>/rules. Nunca sobrescribe archivos existentes."""
    pack = next((p for p in _packs() if p["id"] == body.pack), None)
    if not pack:
        raise HTTPException(404, f"No existe el paquete «{body.pack}»")
    if body.project_id:
        with get_conn() as conn:
            if not conn.execute("SELECT 1 FROM projects WHERE id=?", (body.project_id,)).fetchone():
                raise HTTPException(404, f"Proyecto '{body.project_id}' no existe")
        dest = PROJECTS_DIR / body.project_id / "rules"
    else:
        dest = ORCH_ROOT / "core-rules"
    dest.mkdir(parents=True, exist_ok=True)
    created, skipped = [], []
    for f in pack["files"]:
        target = dest / f["name"]
        if target.exists():
            skipped.append(target.relative_to(ORCH_ROOT).as_posix())
        else:
            target.write_text(f["preview"], encoding="utf-8")
            created.append(target.relative_to(ORCH_ROOT).as_posix())
    publish("doc.updated", {"created": created})
    return {"pack": body.pack, "created": created, "skipped": skipped}
