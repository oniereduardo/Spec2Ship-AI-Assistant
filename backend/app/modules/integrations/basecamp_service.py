"""Publicación del reporte mensual en Basecamp desde el panel.

La publicación la hace el propio backend (services/basecamp_client.py) con las credenciales de la integración
(Ajustes › Integraciones): sin scripts externos, en macOS, Linux y Windows.
El panel prepara el JSON; la vista previa no escribe nada y publicar exige `confirm: true`.
"""
import calendar
import json
import re
import urllib.error
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core import settings
from app.core.config import PROJECTS_DIR
from .repository import session
from app.core.events import publish
from app.modules.artifacts.service import read_artifact

OUT_DIR = PROJECTS_DIR / "basecamp"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre"]
SECTION = re.compile(r"^#{2,4}\s*(?:🔹|\W)*\s*(.+?)\s*$")
TASK = re.compile(r"^\s*[*-]\s+\*\*(.+?)\s*\((\d+(?:[.,]\d+)?)\s*h\)\s*:?\s*\*\*\s*:?\s*(.*)$")
SUB = re.compile(r"^\s{2,}[*-]\s+(.+)$")


def _cfg() -> dict:
    base = settings.DEFAULTS["basecamp"]
    return {**base, **settings.load().get("basecamp", {})}


def _keychain_ok() -> bool:
    from app.modules.integrations.service import basecamp_credentials
    creds = basecamp_credentials()
    return bool(creds) and all(creds.values())


def _known_sprints(month: Optional[str] = None) -> tuple[list[str], str]:
    """Devuelve todos los sprints conocidos y el sugerido para `month` (si hay tareas cerradas ese mes)."""
    c = _cfg()
    sprint_map: dict[str, int] = dict(c.get("sprint_todosets") or {})
    with session() as conn:
        db_sprints = [r[0] for r in conn.execute(
            "SELECT DISTINCT sprint FROM tasks WHERE deleted_at IS NULL AND sprint != '' ORDER BY sprint DESC"
        )]
        suggested = ""
        if month:
            start = f"{month}-01"
            y, m = map(int, month.split("-"))
            end = f"{y + (m == 12)}-{(m % 12) + 1:02d}-01"
            row_m = conn.execute(
                "SELECT sprint, COUNT(*) n FROM tasks WHERE deleted_at IS NULL AND sprint != '' "
                "AND COALESCE(completed_at, updated_at)>=? AND COALESCE(completed_at, updated_at)<? "
                "GROUP BY sprint ORDER BY n DESC, sprint DESC LIMIT 1", (start, end)
            ).fetchone()
            if row_m:
                suggested = row_m[0]
    all_sprints = list(dict.fromkeys([*db_sprints, *sorted(sprint_map.keys(), reverse=True)]))
    if not suggested and month:
        # Si existe un sprint cuyo nombre coincide con el mes (p. ej. "2026-11"), proponerlo
        suggested = next((s for s in all_sprints if month in s), "")
    if not suggested and all_sprints:
        suggested = all_sprints[0]
    return all_sprints, suggested


def _todoset_for_sprint(sprint: str, cfg: dict) -> int:
    mapping = cfg.get("sprint_todosets") or {}
    if sprint:
        if sprint in mapping:
            return int(mapping[sprint])
        low = sprint.strip().lower()
        for k, v in mapping.items():
            if k.strip().lower() == low:
                return int(v)
    return int(cfg["todoset_id"])


def status():
    c = _cfg()
    sprints, _ = _known_sprints()
    return {"engine": "builtin", "account_ok": bool(c.get("account_id")), "keychain_ok": _keychain_ok(),
            "project_id": c["project_id"], "vault_id": c.get("vault_id"), "todoset_id": c["todoset_id"], "lista_id": c["lista_id"],
            "projects_config": c.get("projects_config") or {},
            "rules": c.get("rules", []), "exclude": c.get("exclude", []), "account_id": c.get("account_id"), "sprint_todosets": c.get("sprint_todosets") or {}, "sprints": sprints}


class GroupRule(BaseModel):
    match: list[str] = Field(..., min_length=1, description="palabras que identifican la sección del reporte")
    group: str = Field(..., min_length=1, max_length=120)


class ProjectBasecampCfg(BaseModel):
    project_id: Optional[int] = None
    vault_id: Optional[int] = None
    lista_id: Optional[int] = None
    todoset_id: Optional[int] = None


class ConfigIn(BaseModel):
    project_id: Optional[int] = None
    vault_id: Optional[int] = None
    todoset_id: Optional[int] = None
    lista_id: Optional[int] = None
    projects_config: Optional[dict[str, ProjectBasecampCfg]] = None
    sprint: Optional[str] = None
    sprint_todosets: Optional[dict[str, int]] = None
    account_id: Optional[int] = None
    user_agent: Optional[str] = Field(None, max_length=200)
    rules: Optional[list[GroupRule]] = None
    exclude: Optional[list[str]] = None


def set_config(body: ConfigIn):
    data = body.model_dump(exclude_none=True)
    sprint = (data.pop("sprint", None) or "").strip()
    extra_map = data.pop("sprint_todosets", None)
    c = {**_cfg(), **data}
    mapping = dict(c.get("sprint_todosets") or {})
    if extra_map:
        mapping.update({k.strip(): int(v) for k, v in extra_map.items() if k.strip()})
    if sprint and c.get("todoset_id"):
        mapping[sprint] = int(c["todoset_id"])
    c["sprint_todosets"] = mapping
    settings.update({"basecamp": c})
    return status()


def _group_for(section: str, cfg: dict) -> tuple[str, bool]:
    """Grupo de Basecamp para una sección del reporte según `basecamp.rules`; `basecamp.exclude` no se publica."""
    s = section.lower()
    if any(k.lower() in s for k in cfg.get("exclude", [])):
        return "", False
    for rule in cfg.get("rules", []):
        if any(k.lower() in s for k in rule.get("match", [])):
            return rule.get("group", section), True
    return section, False


def _points(text: str) -> list[str]:
    parts = re.split(r"(?<=[.;])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", text.strip())
    return [p.strip().rstrip(".;").strip() for p in parts if p.strip()]


def parse_report(md: str) -> dict:
    """Secciones `### 🔹 Proyecto` con viñetas `* **Tarea (N h):** descripción` (formato del reporte mensual)."""
    sections, cur, last = [], None, None
    month = None
    bc = _cfg()
    for line in md.splitlines():
        if (m := re.search(r"Realizadas\s+—\s+(\w+)\s+(\d{4})", line)) and not month:
            name = m.group(1).lower()
            if name in MESES:
                month = f"{m.group(2)}-{MESES.index(name) + 1:02d}"
        if line.startswith("## ") and not line.startswith("### "):
            cur = None  # «## ⏱️ Distribución de Esfuerzo» y similares cierran la sección
            continue
        if line.startswith("###") and (m := SECTION.match(line)):
            group, include = _group_for(m.group(1), bc)
            cur = {"name": m.group(1), "group": group, "include": include, "tasks": []}
            sections.append(cur)
            continue
        if cur is None:
            continue
        if m := TASK.match(line):
            last = {"titulo": m.group(1).strip().rstrip(":"), "horas": float(m.group(2).replace(",", ".")),
                    "puntos": _points(m.group(3))}
            cur["tasks"].append(last)
        elif last and (m := SUB.match(line)):
            last["puntos"].append(m.group(1).strip())
    sections = [s for s in sections if s["tasks"]]
    if not month:
        today = datetime.now()
        prev = today.replace(day=1)
        month = f"{prev.year if prev.month > 1 else prev.year - 1}-{(prev.month - 2) % 12 + 1:02d}"
    y, mo = map(int, month.split("-"))
    working = sum(1 for d in range(1, calendar.monthrange(y, mo)[1] + 1) if calendar.weekday(y, mo, d) < 5)
    return {"month": month, "working_days": working, "sections": sections}


class DraftIn(BaseModel):
    project_id: str
    name: str
    sprint: Optional[str] = None


def draft(body: DraftIn):
    art = read_artifact(body.project_id, body.name)
    out = parse_report(art["content"])
    if not out["sections"]:
        raise HTTPException(422, "Este artefacto no tiene el formato del reporte mensual redactado "
                                 "(secciones «### 🔹 Proyecto» con viñetas «* **Tarea (N h):** …»). "
                                 "Pide al agente que redacte el reporte a partir de esta materia prima.")
    c = _cfg()
    sprints, suggested = _known_sprints(out["month"])
    sprint = (body.sprint or "").strip() or suggested
    todoset_id = _todoset_for_sprint(sprint, c)
    return {
        **out,
        "project_id": c["project_id"],
        "todoset_id": todoset_id,
        "lista_id": c["lista_id"],
        "sprint": sprint,
        "sprints": sprints,
        "sprint_todosets": c.get("sprint_todosets") or {},
    }


class Task(BaseModel):
    titulo: str
    dias: int
    puntos: list[str] = []


class Lista(BaseModel):
    nombre: str
    tareas: list[Task]


class RunIn(BaseModel):
    project_id: int
    todoset_id: int
    lista_id: Optional[int] = None
    month: str = ""
    listas: list[Lista]
    publish: bool = False
    confirm: bool = False


def run(body: RunIn):
    if body.publish and not body.confirm:
        raise HTTPException(400, "Publicar exige confirmación explícita")
    if not body.listas or not any(l.tareas for l in body.listas):
        raise HTTPException(400, "No hay tareas que publicar")
    c = _cfg()
    data = {"project_id": body.project_id, "todoset_id": body.todoset_id,
            **({"account_id": c["account_id"]} if c.get("account_id") else {}),
            **({"user_agent": c["user_agent"]} if c.get("user_agent") else {}),
            **({"lista_id": body.lista_id} if body.lista_id else {}),
            "listas": [{"nombre": l.nombre, "tareas": [{"titulo": t.titulo, "horas": max(1, t.dias) * 8, "puntos": t.puntos}
                                                       for t in l.tareas]} for l in body.listas if l.tareas]}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    f = OUT_DIR / f"basecamp-{body.month or 'reporte'}-{stamp}{'-publicado' if body.publish else ''}.json"
    f.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    from app.modules.integrations import basecamp_client
    from app.modules.integrations.service import basecamp_credentials
    try:
        output = basecamp_client.publish(data, basecamp_credentials(), publicar=body.publish)
    except basecamp_client.BasecampError as e:
        raise HTTPException(400 if "Ajustes" in str(e) else 502, str(e))
    except (urllib.error.URLError, TimeoutError, OSError):
        raise HTTPException(502, "No se pudo conectar con Basecamp. Revisa tu conexión a internet.")
    if body.publish:
        publish("basecamp.published", {"month": body.month, "file": str(f),
                                       "tasks": sum(len(l["tareas"]) for l in data["listas"])})
    return {"ok": True, "published": body.publish, "output": output, "file": str(f)}
