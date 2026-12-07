"""Analizadores de código para la red de casos de uso: listar, crear, editar, borrar y probar contra un proyecto."""
import json
import time
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .repository import session
from app.core.events import publish
from app.modules.projects import analyzers as engine
from app.modules.memory_graph import sync as graph_sync
from app.modules.projects.service import get_project_or_404


TEMPLATE = {
    "id": "mi-lenguaje", "name": "Mi lenguaje", "priority": 60,
    "description": "Qué detecta y cómo organiza los módulos.",
    "detect": ["archivo-que-lo-delata.toml"], "strategy": "dirs", "roots": ["src"], "extensions": [".ext"],
    "imports": [{"pattern": "^\\s*import\\s+([\\w.]+)", "mode": "qualified", "sep": "\\."}],
    "tests": {"dirs": ["tests"], "files": ["*_test.ext"]},
}


def _public(a: dict) -> dict:
    out = {k: a[k] for k in ("id", "name", "priority", "source", "description")}
    if "spec" in a:
        out["detect"] = a["spec"].get("detect", [])
        out["extensions"] = a["spec"].get("extensions", [])
    out["editable"] = a["source"] == "user"
    out["overrides_preset"] = a["source"] == "user" and (engine.PRESETS_DIR / f"{a['id']}.json").exists()
    return out


def list_analyzers():
    reg = graph_sync.registry()
    items = sorted(reg.values(), key=lambda a: (-a["priority"], a["name"].lower()))
    return {"analyzers": [_public(a) for a in items], "user_dir": str(engine.USER_DIR), "template": TEMPLATE}


def get_analyzer(aid: str):
    a = graph_sync.registry().get(aid)
    if not a:
        raise HTTPException(404, f"Analizador '{aid}' no existe")
    spec = {k: v for k, v in a.get("spec", {}).items() if not k.startswith("_")}
    return {**_public(a), "spec": spec or None}


class SpecIn(BaseModel):
    spec: dict[str, Any]


def _save(spec: dict) -> dict:
    try:
        spec = engine.validate({k: v for k, v in spec.items() if not str(k).startswith("_")})
    except engine.SpecError as e:
        raise HTTPException(400, str(e))
    if spec["id"] in graph_sync.BUILTIN or spec["id"] in ("auto", "manual"):
        raise HTTPException(409, f"«{spec['id']}» está reservado")
    engine.USER_DIR.mkdir(parents=True, exist_ok=True)
    f = engine.USER_DIR / f"{spec['id']}.json"
    f.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    publish("analyzer.updated", {"id": spec["id"]})
    return _public(graph_sync.registry()[spec["id"]])


def create_analyzer(body: SpecIn):
    if (engine.USER_DIR / f"{body.spec.get('id')}.json").exists():
        raise HTTPException(409, f"Ya tienes un analizador «{body.spec.get('id')}»")
    return _save(body.spec)


def update_analyzer(aid: str, body: SpecIn):
    """Guarda en tu carpeta. Editar un preset crea tu copia, que lo sustituye."""
    if body.spec.get("id") != aid:
        raise HTTPException(400, "El id no se puede cambiar; crea un analizador nuevo")
    return _save(body.spec)


def delete_analyzer(aid: str):
    f = engine.USER_DIR / f"{aid}.json"
    if not f.exists():
        raise HTTPException(404 if aid not in graph_sync.registry() else 403,
                            "Solo se pueden borrar tus analizadores (los incluidos no se borran)")
    f.unlink()
    publish("analyzer.updated", {"id": aid, "deleted": True})
    restored = aid in graph_sync.registry()
    return {"deleted": aid, "preset_restored": restored}


class TestIn(BaseModel):
    project_id: str
    analyzer: Optional[str] = None      # id existente; vacío = el que detecte
    spec: Optional[dict[str, Any]] = None  # o una especificación sin guardar


def test_analyzer(body: TestIn):
    """Prueba un analizador contra un proyecto registrado sin cambiar la red."""
    with session() as conn:
        p = get_project_or_404(conn, body.project_id)
    root = Path(p["path"])
    if not root.is_dir():
        raise HTTPException(400, f"No existe la carpeta del proyecto: {root}")
    t0 = time.monotonic()
    if body.spec:
        try:
            spec = engine.validate({k: v for k, v in body.spec.items() if not str(k).startswith("_")})
        except engine.SpecError as e:
            raise HTTPException(400, str(e))
        detected = engine.matches(root, spec)
        out, kind = engine.analyze(root, spec), spec["id"]
    else:
        if body.analyzer and body.analyzer not in ("manual", "auto") and body.analyzer not in graph_sync.registry():
            raise HTTPException(404, f"Analizador '{body.analyzer}' no existe")
        # Raíz y subcarpetas: con el analizador elegido, donde encaje; sin él, cada componente con el suyo.
        out = graph_sync.analyze_project(root, body.analyzer or "auto")
        kind = body.analyzer if body.analyzer and body.analyzer != "auto" else out["analyzer"]
        found = graph_sync.find_components(root)
        detected = kind == "multi" or any(kind in c["matches"] for c in found)
    mods = [{"name": n, "path": f["path"], "files": f["files"], "status": f["status"], "tags": f["layers"],
             "meta": f.get("meta", {})} for n, f in sorted(out["features"].items())]
    if body.spec:
        found = [{"path": ".", "matches": [kind] if detected else []}]
    return {"project_id": body.project_id, "analyzer": kind, "detected": detected,
            "matches": list(dict.fromkeys(a for c in found for a in c["matches"])),
            "components": [{"path": c["path"], "analyzer": c["matches"][0] if c["matches"] else "manual"} for c in found],
            "modules": mods,
            "dependencies": [{"from": a, "to": b} for a, b in sorted(out["deps"])],
            "duration_ms": round((time.monotonic() - t0) * 1000)}
