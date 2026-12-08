"""Contenido inicial de una instalación nueva (carpeta defaults/ del repositorio).

Solo se copia lo que falta en la carpeta de datos: nunca se sobrescribe nada del usuario.
- core-rules/ y skills/ se crean enteras si no existen. Si ya existen, son del usuario y no se toca nada suyo: solo
  se añaden las reglas (archivos) y skills (carpetas) de serie que **nunca** se copiaron (p. ej. la regla 05 de
  S2S-107 en una instalación anterior). `.orch-seeded.json` recuerda lo copiado, para que lo que el usuario borre a
  propósito no vuelva a aparecer.
- ORCHESTRATOR.md y mcps/mcps.json, si faltan.
- templates/<id>/: cada plantilla de módulo de serie que falte (las existentes son del usuario y no se tocan).
"""
import json
import shutil

from ..core.config import APP_ROOT, ORCH_ROOT

DEFAULTS_DIR = APP_ROOT / "defaults"
# Reglas y skills de serie añadidas desde que existe `.orch-seeded.json` (S2S-107). En una instalación anterior sin
# ese registro, todo lo demás cuenta como ya copiado (si falta, es porque el usuario lo borró) y solo se añaden estas.
INTRODUCED_WITH_REGISTRY = {"core-rules/05-task-classification-standard.md", "skills/task-classification",
                            "core-rules/06-multi-agent-coordination-standard.md"}  # 06: S2S-108


def seed() -> list[str]:
    created = []
    if not DEFAULTS_DIR.is_dir():
        return created
    seeded_file = ORCH_ROOT / ".orch-seeded.json"
    try:
        seeded = set(json.loads(seeded_file.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        seeded = set()
    if not seeded_file.exists():
        for name in ("core-rules", "skills"):
            src, dst = DEFAULTS_DIR / name, ORCH_ROOT / name
            if src.is_dir() and dst.exists():
                seeded |= {f"{name}/{p.name}" for p in src.iterdir()
                           if (p.is_file() and p.suffix == ".md") or p.is_dir()} - INTRODUCED_WITH_REGISTRY
    known = set(seeded)
    for name in ("core-rules", "skills"):
        src, dst = DEFAULTS_DIR / name, ORCH_ROOT / name
        if not src.is_dir():
            continue
        entries = sorted(p for p in src.iterdir() if (p.is_file() and p.suffix == ".md") or p.is_dir())
        if not dst.exists():
            shutil.copytree(src, dst)
            created.append(f"{name}/")
            known |= {f"{name}/{p.name}" for p in entries}
            continue
        for item in entries:
            rel = f"{name}/{item.name}"
            target = dst / item.name
            if rel in seeded or target.exists():
                known.add(rel)
                continue
            if item.is_dir():
                shutil.copytree(item, target)
            else:
                shutil.copy2(item, target)
            created.append(rel)
            known.add(rel)
    if known != seeded:
        seeded_file.write_text(json.dumps(sorted(known), ensure_ascii=False, indent=1), encoding="utf-8")
    for rel in ("ORCHESTRATOR.md", "mcps/mcps.json"):
        src, dst = DEFAULTS_DIR / rel, ORCH_ROOT / rel
        if src.is_file() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            created.append(rel)
    tpl = DEFAULTS_DIR / "templates"
    if tpl.is_dir():
        for src in sorted(d for d in tpl.iterdir() if d.is_dir()):
            dst = ORCH_ROOT / "templates" / src.name
            if not dst.exists():
                shutil.copytree(src, dst)
                created.append(f"templates/{src.name}/")
    return created
