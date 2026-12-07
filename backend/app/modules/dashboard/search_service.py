"""Búsqueda de texto completo en el contenido: tareas (título, descripción, plan), mensajes, guías .md,
habilidades y artefactos. Todas las palabras deben aparecer (sin distinguir mayúsculas ni tildes)."""
import re
import unicodedata
from pathlib import Path

from fastapi import APIRouter, Query

from app.core.config import ORCH_ROOT, PROJECTS_DIR
from .repository import session, rows
from app.modules.artifacts.service import GENERAL_DIR, _split
from app.modules.rules.docs_router import EXCLUDE_PARTS, ROOTS

MAX_FILE = 400_000


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def snippet(text: str, terms: list[str], width: int = 90) -> str:
    """Fragmento alrededor de la primera coincidencia (en una línea)."""
    flat = re.sub(r"\s+", " ", text)
    folded = fold(flat)
    pos = min((folded.find(t) for t in terms if folded.find(t) >= 0), default=0)
    start = max(0, pos - width // 3)
    end = min(len(flat), start + width)
    return ("…" if start else "") + flat[start:end].strip() + ("…" if end < len(flat) else "")


def _hit(text: str, terms: list[str]) -> bool:
    f = fold(text)
    return all(t in f for t in terms)


def _files() -> list[tuple[str, Path]]:
    out = []
    for root in ROOTS:
        base = ORCH_ROOT / root
        files = [base] if base.is_file() else base.rglob("*.md") if base.is_dir() else []
        for f in files:
            if not EXCLUDE_PARTS & set(f.parts):
                out.append(("skill" if root == "skills" or "/skills/" in str(f) else "doc", f))
    for f in GENERAL_DIR.glob("*.md"):
        out.append(("artifact", f))
    for f in PROJECTS_DIR.glob("*/artifacts/*.md"):
        out.append(("artifact", f))
    return out


def search(q: str = Query(..., min_length=2), project_id: str | None = None, limit: int = Query(40, le=200)):
    terms = [fold(t) for t in q.split() if t.strip()]
    results: list[dict] = []

    with session() as conn:
        if project_id:
            tasks = rows(conn.execute(
                "SELECT id, code, title, description, plan, status, project_id, parent_id FROM tasks "
                "WHERE deleted_at IS NULL AND project_id=? ORDER BY updated_at DESC", (project_id,)))
        else:
            tasks = rows(conn.execute(
                "SELECT id, code, title, description, plan, status, project_id, parent_id FROM tasks "
                "WHERE deleted_at IS NULL ORDER BY updated_at DESC"))
        for t in tasks:
            fields = [("título", t["title"]), ("descripción", t["description"] or ""), ("plan", t["plan"] or "")]
            whole = " ".join(v for _, v in fields) + " " + (t["code"] or "")
            if not _hit(whole, terms):
                continue
            where, text = next(((k, v) for k, v in fields if any(x in fold(v) for x in terms)), fields[0])
            results.append({"kind": "task", "title": t["title"], "sub": f"{t['code'] or '#' + str(t['id'])} · {where}",
                            "snippet": snippet(text, terms), "project_id": t["project_id"], "status": t["status"],
                            "view": "tasks", "arg": f"{t['parent_id'] or t['id']}:plan",
                            "score": 3 if _hit(t["title"], terms) else 1})
        if project_id:
            msgs = rows(conn.execute(
                "SELECT m.id, m.body, m.sender, m.recipient, m.task_id, m.project_id, m.created_at, t.code, t.title task_title "
                "FROM messages m LEFT JOIN tasks t ON t.id=m.task_id WHERE (m.project_id=? OR m.project_id IS NULL) "
                "ORDER BY m.created_at DESC LIMIT 2000", (project_id,)))
        else:
            msgs = rows(conn.execute(
                "SELECT m.id, m.body, m.sender, m.recipient, m.task_id, m.project_id, m.created_at, t.code, t.title task_title "
                "FROM messages m LEFT JOIN tasks t ON t.id=m.task_id "
                "ORDER BY m.created_at DESC LIMIT 2000"))
        for m in msgs:
            if not _hit(m["body"], terms):
                continue
            results.append({"kind": "message", "title": f"{m['sender']} → {m['recipient'] if m['recipient'] != '*' else 'cualquier agente'}",
                            "sub": f"{m['code'] or m['task_title'] or 'mensaje general'}", "snippet": snippet(m["body"], terms),
                            "project_id": m["project_id"], "view": "tasks" if m["task_id"] else "agents",
                            "arg": f"{m['task_id']}:chat" if m["task_id"] else "", "score": 1})

    for kind, f in _files():
        try:
            if f.stat().st_size > MAX_FILE:
                continue
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if not _hit(text, terms):
            continue
        rel = f.relative_to(ORCH_ROOT)
        if kind == "artifact":
            meta, body = _split(text)
            pid = "general" if f.parent == GENERAL_DIR else f.parent.parent.name
            if project_id and pid not in (project_id, "general"):
                continue
            title = str(meta.get("title") or f.stem)
            results.append({"kind": "artifact", "title": title, "sub": f"{pid} · {meta.get('type', 'documento')}",
                            "snippet": snippet(body, terms), "project_id": pid, "view": "artifacts",
                            "arg": f"{pid}/{f.name}", "score": 3 if _hit(title, terms) else 1})
        else:
            pid = rel.parts[1] if rel.parts[0] == "projects" and len(rel.parts) > 2 else None
            if project_id and pid and pid != project_id:
                continue
            m = re.search(r"^# (.+)$", text, re.M)
            title = m.group(1).strip() if m else f.stem
            results.append({"kind": kind, "title": title, "sub": str(rel), "snippet": snippet(text, terms),
                            "project_id": pid, "view": "docs", "arg": str(rel),
                            "score": 3 if _hit(title + " " + f.name, terms) else 1})

    # Búsqueda híbrida en el Grafo de Memoria (contratos, eventos y paquetes canónicos)
    try:
        from app.modules.memory_graph.hybrid_search import hybrid_search_graph

        hs = hybrid_search_graph(q, project_id=project_id, limit=min(10, limit))
        for it in hs["items"]:
            if it["node_kind"] in ("contract", "event", "package", "business_rule"):
                results.append(
                    {
                        "kind": "contract",
                        "title": it["label"],
                        "sub": f"{it['project_id'] or 'global'} · {it['canonical_key'] or it['node_kind']}",
                        "snippet": it["description"] or it["canonical_key"],
                        "project_id": it["project_id"] or None,
                        "view": "network",
                        "arg": it["id"],
                        "score": 2 if it["signals"]["lexical"] > 0 else 1,
                    }
                )
    except Exception:  # noqa: BLE001
        pass

    results.sort(key=lambda r: -r["score"])
    counts: dict[str, int] = {}
    for r in results:
        counts[r["kind"]] = counts.get(r["kind"], 0) + 1
    return {"q": q, "total": len(results), "counts": counts, "results": results[:limit]}
