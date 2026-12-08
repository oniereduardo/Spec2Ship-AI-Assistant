"""Formateo y parseo de estándares globales de tareas (GLOBAL_TASK_PLANNING_STANDARD), reportes QA (GLOBAL_QA_REPORT_STANDARD) y artefactos (GLOBAL_DOCS_AND_ARTIFACTS_STANDARD)."""
from __future__ import annotations

import platform
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any

ARTIFACT_KINDS = ("cun", "cus", "diag-cu", "diag-seq", "diag-act", "diag-er", "diag-arq", "qa", "spec", "doc")
TYPE_TO_ARTIFACT_KIND: dict[str, str] = {
    "cun": "cun",
    "cus": "cus",
    "diag-cu": "diag-cu",
    "diag-seq": "diag-seq",
    "diag-act": "diag-act",
    "diag-er": "diag-er",
    "diag-arq": "diag-arq",
    "qa": "qa",
    "spec": "spec",
    "plan": "spec",
    "contract": "spec",
    "adr": "spec",
    "doc": "doc",
    "documento": "doc",
    "map": "doc",
    "monthly": "doc",
    "release": "doc",
    "report": "doc",
    "informe": "doc",
}
_STD_STEM_RE = re.compile(
    r"^[a-z0-9]+(?:-[a-z0-9]+)*_(?:cun|cus|diag-(?:cu|seq|act|er|arq)|qa|spec|doc)_[a-z0-9]+(?:-[a-z0-9]+)*$"
)


def slugify_kebab(text: str, max_len: int = 60, fallback: str = "artefacto") -> str:
    """Convierte cualquier texto a minúsculas kebab-case ASCII sin tildes ni caracteres especiales."""
    norm = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower()
    out = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")
    if len(out) > max_len:
        out = out[:max_len].rstrip("-")
    return out or fallback


def normalize_artifact_kind(kind: str) -> str:
    k = slugify_kebab(kind or "doc", max_len=20, fallback="doc")
    return TYPE_TO_ARTIFACT_KIND.get(k, "doc")


def infer_project_prefix(project_id: str, sample_code: str | None = None) -> str:
    """Deriva el prefijo <PROJ-CODE> en minúsculas desde el código de tareas del proyecto o su id."""
    if sample_code:
        m = re.match(r"^([A-Za-z0-9]+)-\d+", str(sample_code).strip())
        if m:
            return slugify_kebab(m.group(1), max_len=16, fallback="proj")
    pid = (project_id or "").strip().lower()
    if not pid or pid == "general":
        return "orch"
    return slugify_kebab(pid, max_len=20, fallback="proj")


def standard_artifact_name(prefix: str, kind: str, descriptive: str, ext: str = "md") -> str:
    """Genera el nombre obligatorio <TASK-CODE|PROJ-CODE>_<TIPO>_<nombre-descriptivo>.<ext>."""
    p = slugify_kebab(prefix, max_len=24, fallback="orch")
    k = normalize_artifact_kind(kind)
    d = slugify_kebab(descriptive, max_len=60, fallback="documento")
    for redundant in (f"{p}-", f"{k}-"):
        if d.startswith(redundant) and len(d) > len(redundant):
            d = d[len(redundant):]
    e = re.sub(r"[^a-z0-9]+", "", str(ext or "md").lstrip(".").lower()) or "md"
    return f"{p}_{k}_{d}.{e}"


def is_standard_artifact_stem(stem: str) -> bool:
    return bool(_STD_STEM_RE.match(str(stem or "")))

TASK_TYPES = ("feature", "modification", "bugfix", "refactor")
TASK_TYPE_ES = {
    "feature": "Nueva Funcionalidad",
    "modification": "Modificación",
    "bugfix": "Bugfix",
    "refactor": "Refactor",
}
TASK_TYPE_EN = {
    "feature": "New Feature",
    "modification": "Modification",
    "bugfix": "Bugfix",
    "refactor": "Refactor",
}
PRIORITY_ES = {
    "critical": "Urgente",
    "high": "Alta",
    "medium": "Media",
    "low": "Baja",
}
COMPLEXITY_ES = {
    "critical": "Crítica",
    "high": "Alta",
    "medium": "Media",
    "low": "Baja",
}
# Niveles de prioridad y complejidad escritos en español o inglés (ficha del plan, CLI, API)
_LEVEL_ALIASES = {
    "low": "low", "baja": "low", "bajo": "low",
    "medium": "medium", "media": "medium", "medio": "medium", "normal": "medium",
    "high": "high", "alta": "high", "alto": "high",
    "critical": "critical", "critica": "critical", "crítica": "critical", "critico": "critical", "crítico": "critical",
    "urgente": "critical", "urgent": "critical",
}
QA_VERDICTS = ("APROBADO", "APROBADO CON OBSERVACIONES", "BLOQUEADO")
QA_INTERVENTIONS = ("Nueva Funcionalidad", "Modificación", "Ciclo QA / Regresión")

_TYPE_ALIASES = {
    "feature": "feature",
    "nueva funcionalidad": "feature",
    "new feature": "feature",
    "feat": "feature",
    "modification": "modification",
    "modificacion": "modification",
    "modificación": "modification",
    "enhancement": "modification",
    "mejora": "modification",
    "bugfix": "bugfix",
    "bug": "bugfix",
    "fix": "bugfix",
    "refactor": "refactor",
    "refactoring": "refactor",
}


def normalize_task_type(value: Any) -> str:
    if value is None:
        return "feature"
    key = str(value).strip().lower()
    if key in _TYPE_ALIASES:
        return _TYPE_ALIASES[key]
    raise ValueError(
        "Tipo de tarea no válido (usa: feature/Nueva Funcionalidad, modification/Modificación, bugfix/Bugfix, refactor/Refactor)"
    )


def normalize_level(value: Any) -> str | None:
    """`low` | `medium` | `high` | `critical` a partir del nivel en español o inglés; None si no se reconoce."""
    if value is None:
        return None
    return _LEVEL_ALIASES.get(str(value).strip().strip("*`").lower())


def _cell(value: Any) -> str:
    text = str(value if value is not None else "").replace("\r", "").replace("\n", "<br>").strip()
    return text.replace("|", "\\|") or "—"


def _format_ca(item: Any, idx: int) -> str:
    if isinstance(item, str):
        s = item.strip()
        return s if s.startswith("CA-") else f"CA-{idx:02d} [Flujo Principal]: {s}"
    if isinstance(item, dict):
        if item.get("text"):
            return str(item["text"]).strip()
        ca_id = str(item.get("id") or f"CA-{idx:02d}").strip()
        kind = str(item.get("kind") or ("Flujo Principal" if idx == 1 else "Caso Borde / Error")).strip()
        given = str(item.get("given") or "").strip()
        when = str(item.get("when") or "").strip()
        then = str(item.get("then") or "").strip()
        parts = []
        if given:
            parts.append(f"Dado {given}")
        if when:
            parts.append(f"cuando {when}")
        if then:
            parts.append(f"entonces {then}")
        body = ", ".join(parts)
        if body and not body.endswith("."):
            body += "."
        return f"{ca_id} [{kind}]: {body or 'Condición verificable pendiente.'}"
    return f"CA-{idx:02d} [Flujo Principal]: {item}"


def _format_subtask_step(sub: dict, idx: int) -> str:
    mark = "x" if sub.get("status") == "done" else " "
    title = str(sub.get("title") or "").strip()
    val = str(sub.get("validation") or "").strip()
    if not re.match(r"^Paso\s+\d+\s*:", title, re.I):
        title = f"Paso {idx}: {title}"
    if val and "Validación rápida:" not in title:
        line = f"- [{mark}] {title} -> Validación rápida: {val}"
    else:
        line = f"- [{mark}] {title}"
    if sub.get("agent"):
        line += f" — **{sub['agent']}**"
    return line


def render_task_plan_markdown(
    task: dict,
    subtasks: list[dict] | None = None,
    blocked_by: list[dict] | None = None,
    extra_notes: str = "",
) -> str:
    """Renderiza el plan técnico siguiendo estrictamente las 5 secciones de GLOBAL_TASK_PLANNING_STANDARD."""
    code = task.get("code") or f"#{task.get('id', '')}"
    title = str(task.get("title") or "").strip()
    t_type = TASK_TYPE_ES.get(str(task.get("task_type") or "feature"), "Nueva Funcionalidad")
    prio = PRIORITY_ES.get(str(task.get("priority") or "medium"), str(task.get("priority") or "Media"))
    cx = COMPLEXITY_ES.get(str(task.get("complexity") or "medium"), "Media")
    hours = task.get("estimated_hours")
    est_txt = f"{hours:g} h" if hours is not None else "No registrada"
    obj_lines = [ln.strip() for ln in str(task.get("description") or "").splitlines() if ln.strip()]
    objective = " ".join(obj_lines[:2]) if obj_lines else title

    deps_parts: list[str] = []
    if blocked_by:
        deps_parts.append(
            "Bloqueada por: " + ", ".join(f"{d.get('code') or '#' + str(d.get('id'))} ({d.get('title', '')})" for d in blocked_by)
        )
    prereq = str(task.get("prerequisites") or "").strip()
    if prereq:
        deps_parts.append(prereq)
    deps_txt = "; ".join(deps_parts) if deps_parts else "Sin dependencias bloqueantes registradas."

    scope_items = task.get("technical_scope") or []
    scope_lines: list[str] = []
    if scope_items:
        for item in scope_items:
            if isinstance(item, dict):
                p = str(item.get("path") or "").strip()
                r = str(item.get("responsibility") or "").strip()
                if p:
                    scope_lines.append(f"- `{p}`: {r}" if r else f"- `{p}`")
            elif str(item).strip():
                scope_lines.append(f"- `{str(item).strip()}`")
    elif task.get("files"):
        for f in task["files"]:
            if str(f).strip():
                scope_lines.append(f"- `{str(f).strip()}`: Archivo afectado por la tarea.")
    if not scope_lines:
        scope_lines.append("- Pendiente de definición detallada de archivos al iniciar implementación.")

    out_of_scope = str(task.get("out_of_scope") or "").strip() or (
        "Módulos, endpoints y vistas fuera del alcance técnico listado."
    )

    cas = task.get("acceptance_criteria") or []
    if cas:
        ca_lines = [f"- `{_format_ca(c, i)}`" for i, c in enumerate(cas, 1)]
    else:
        ca_lines = [
            f"- `CA-01 [Flujo Principal]: Dado el estado operativo actual, cuando se ejecuta el cambio de {code}, entonces se cumple el objetivo definido sin regresiones.`",
            f"- `CA-02 [Caso Borde / Error]: Dado un dato inválido o condición de error en {code}, cuando se invoca el flujo afectado, entonces se maneja de forma controlada sin corromper estado.`",
        ]

    subs = subtasks if subtasks is not None else (task.get("subtasks") or [])
    if subs:
        step_lines = [_format_subtask_step(s, i) for i, s in enumerate(subs, 1)]
    else:
        mark = "x" if task.get("status") == "done" else " "
        step_lines = [
            f"- [{mark}] Paso 1: Ejecutar e integrar el alcance técnico definido para {code} -> Validación rápida: Verificar estado y pruebas del módulo afectado."
        ]

    val_strategy = str(task.get("validation_strategy") or "").strip() or (
        "Ejecutar la suite de pruebas automatizadas y análisis estático del proyecto antes de mover a PRUEBAS / QA."
    )

    lines = [
        "## 1. Ficha de la Tarea",
        "",
        f"- **Código y Título:** `{code}` — {title}",
        f"- **Tipo:** `{t_type}`",
        f"- **Estimación, Complejidad y Prioridad:** {est_txt} · Complejidad **{cx}** · Prioridad **{prio}**",
        f"- **Objetivo / Valor:** {objective}",
        f"- **Dependencias / Prerrequisitos:** {deps_txt}",
        "",
        "## 2. Alcance Técnico e Impacto",
        "",
        "**Archivos a crear / modificar:**",
        *scope_lines,
        "",
        f"**Fuera de alcance (Out of Scope):** {out_of_scope}",
        "",
        "## 3. Criterios de Aceptación Verificables (Contrato de Prueba)",
        "",
        *ca_lines,
        "",
        "## 4. Plan de Ejecución Atómico (Subtareas)",
        "",
        *step_lines,
        "",
        "## 5. Estrategia de Validación",
        "",
        val_strategy,
    ]
    if extra_notes.strip():
        lines += ["", "### Contexto y Notas Técnicas Previas", "", extra_notes.strip()]
    return "\n".join(lines).strip() + "\n"


def parse_plan_markdown(md: str) -> dict[str, Any]:
    """Extrae de forma tolerante campos estructurados desde un plan escrito en GLOBAL_TASK_PLANNING_STANDARD."""
    if not md or not md.strip():
        return {}
    out: dict[str, Any] = {}
    m_type = re.search(r"\*\*Tipo:\*\*\s*`?([^`\n]+)`?", md, re.I)
    if m_type:
        try:
            out["task_type"] = normalize_task_type(m_type.group(1).strip())
        except ValueError:
            pass
    # Ficha: «**Estimación, Complejidad y Prioridad:** 12 h · Complejidad **Alta** · Prioridad **Media**»
    for m_cx in re.finditer(r"Complejidad[:*\s]*\*{0,2}\s*([A-Za-zÁÉÍÓÚáéíóú]+)", md):
        if normalize_level(m_cx.group(1)):
            out["complexity"] = normalize_level(m_cx.group(1))
            break
    m_pr = re.search(r"·\s*Prioridad[:*\s]*\*{0,2}\s*([A-Za-zÁÉÍÓÚáéíóú]+)", md) or re.search(
        r"\*\*Prioridad:\*\*\s*\*{0,2}([A-Za-zÁÉÍÓÚáéíóú]+)", md)
    if m_pr and normalize_level(m_pr.group(1)):
        out["priority"] = normalize_level(m_pr.group(1))
    m_est = re.search(r"\*\*Estimaci[oó]n[^:\n]*:\*\*\s*(\d+(?:[.,]\d+)?)\s*h\b", md, re.I)
    if m_est:
        out["estimated_hours"] = float(m_est.group(1).replace(",", "."))
    m_pre = re.search(r"\*\*Dependencias\s*/\s*Prerrequisitos:\*\*\s*(.+)", md, re.I)
    if m_pre:
        out["prerequisites"] = m_pre.group(1).strip()
    m_oos = re.search(r"\*\*Fuera de alcance(?:\s*\(Out of Scope\))?:\*\*\s*(.+)", md, re.I)
    if m_oos:
        out["out_of_scope"] = m_oos.group(1).strip()

    # S2S-108: «- **Rol requerido:** `developer`» (rol del catálogo de Agentes que necesita la tarea)
    m_role = re.search(r"\*\*Rol(?: requerido)?:\*\*\s*`?([A-Za-z0-9_-]+)`?", md)
    if m_role:
        out["required_role"] = m_role.group(1).strip().lower()

    # Criterios CA-XX
    cas: list[dict[str, str]] = []
    for m in re.finditer(r"^\s*[-*]\s*`?(CA-\d+)\s*\[([^\]]+)\]\s*:\s*([^`\n]+)`?\s*$", md, re.M):
        ca_id, kind, text = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        cas.append({"id": ca_id, "kind": kind, "text": f"{ca_id} [{kind}]: {text}"})
    if cas:
        out["acceptance_criteria"] = cas

    # Archivos a crear / modificar dentro de sección 2
    sec2 = re.search(r"##\s*2\.\s*Alcance[^\n]*\n(.*?)(?=\n##\s*\d+\.|\Z)", md, re.S | re.I)
    if sec2:
        scope: list[dict[str, str]] = []
        for m in re.finditer(r"^\s*[-*]\s*`([^`\n]+)`\s*(?:[:—-]\s*(.+))?$", sec2.group(1), re.M):
            p = m.group(1).strip()
            if "/" in p or "." in p:
                scope.append({"path": p, "responsibility": (m.group(2) or "").strip()})
        if scope:
            out["technical_scope"] = scope

    # Estrategia de validación dentro de sección 5
    sec5 = re.search(r"##\s*5\.\s*Estrategia de Validaci[oó]n[^\n]*\n(.*?)(?=\n##\s|\n###\s|\Z)", md, re.S | re.I)
    if sec5 and sec5.group(1).strip():
        out["validation_strategy"] = sec5.group(1).strip()

    return out


_EXT_LANG = {
    ".py": "python",
    ".jsx": "jsx",
    ".tsx": "tsx",
    ".ts": "ts",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".dart": "dart",
    ".java": "java",
    ".kt": "kotlin",
    ".go": "go",
    ".rs": "rust",
    ".sql": "sql",
    ".sh": "bash",
    ".zsh": "bash",
    ".ps1": "powershell",
    ".css": "css",
    ".html": "html",
    ".json": "json",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".toml": "toml",
    ".md": "markdown",
}


def _lang_from_file(path: str, explicit: str = "") -> str:
    if explicit and explicit.strip():
        return explicit.strip().lower()
    p = (path or "").strip().lower()
    for ext, lang in _EXT_LANG.items():
        if p.endswith(ext):
            return lang
    return "text"


def _render_finding_entry(item: Any, idx: int, *, is_resolved: bool = True) -> list[str]:
    if not isinstance(item, dict):
        text = str(item).strip()
        return [f"- {text}"] if text else []
    defect = str(item.get("defect") or item.get("description") or ("Hallazgo resuelto" if is_resolved else "Hallazgo pendiente")).strip()
    file_path = str(item.get("file") or "").strip()
    lines_ref = str(item.get("lines") or "").strip()
    loc = f"{file_path}:{lines_ref}" if (file_path and lines_ref) else file_path
    reg = str(item.get("regression_test") or "").strip()
    cm = str(item.get("commit") or "").strip()
    err_snip = str(item.get("error_snippet") or item.get("before") or item.get("before_code") or "").rstrip()
    fix_snip = str(item.get("fix_snippet") or item.get("solution_snippet") or item.get("after") or item.get("after_code") or "").rstrip()
    lang = _lang_from_file(file_path, str(item.get("language") or ""))

    meta_parts: list[str] = []
    if loc:
        meta_parts.append(f"**Archivo:** `{loc}`")
    if reg:
        meta_parts.append(f"**Prueba de regresión:** `{reg}`")
    if cm:
        meta_parts.append(f"**Commit:** `{cm}`")

    if not err_snip and not fix_snip:
        suffix = f" ({'; '.join(meta_parts)})" if meta_parts else ""
        return [f"- {defect}{suffix}"]

    out = [f"#### Hallazgo {idx}: {defect}", ""]
    if meta_parts:
        out += [f"- {' · '.join(meta_parts)}", ""]
    if err_snip:
        safe_err = err_snip.replace("```", "ˋˋˋ")
        loc_hint = f" (`{loc}`)" if loc else ""
        out += [f"**Código donde se detectó el error{loc_hint}:**", "", f"```{lang}", safe_err, "```", ""]
    if fix_snip:
        safe_fix = fix_snip.replace("```", "ˋˋˋ")
        lbl = "**Solución aplicada:**" if is_resolved else "**Solución propuesta:**"
        out += [lbl, "", f"```{lang}", safe_fix, "```", ""]
    return out


_IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp")


def _is_image_ref(val: str) -> bool:
    clean = str(val or "").strip().split("?")[0].split("#")[0].lower()
    return clean.endswith(_IMG_EXTS)


def _caption_for_shot(path: str, custom_label: str = "") -> str:
    if custom_label and custom_label.strip():
        return custom_label.strip()
    norm = str(path or "").strip().replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    fname = parts[-1] if parts else norm
    stem = fname.rsplit(".", 1)[0] if "." in fname else fname
    label = re.sub(r"[-_]+", " ", stem).strip() or fname
    if len(parts) >= 2 and parts[-2].lower() != "media":
        return f"{parts[-2]} · {label}"
    return label


def render_qa_report_markdown(
    task: dict,
    qa: dict | None,
    runs: list[dict],
    commits: list[dict] | None = None,
    auto_findings: list[dict[str, Any]] | None = None,
    discovered_screenshots: list[str] | None = None,
    media_root: Path | None = None,
) -> str:
    """Renderiza el reporte QA siguiendo estrictamente las 5 secciones y tablas de GLOBAL_QA_REPORT_STANDARD."""
    qa = qa or {}
    code = task.get("code") or f"#{task.get('id', '')}"
    title = str(task.get("title") or "").strip()
    last = runs[0] if runs else None
    date_str = (
        str(qa.get("updated_at") or (last["created_at"] if last else "") or datetime.now(timezone.utc).isoformat(timespec="seconds"))[:10]
    )
    intervention = str(qa.get("intervention_type") or "").strip()
    if not intervention:
        tt = str(task.get("task_type") or "feature")
        intervention = "Nueva Funcionalidad" if tt == "feature" else "Modificación"
    env = str(qa.get("environment") or "").strip() or (
        f"{platform.system()} {platform.release()} · Python {platform.python_version()}"
    )
    verdict = str(qa.get("verdict") or "").strip()
    if not verdict:
        if last and last.get("status") == "passed" and not last.get("failed"):
            verdict = "APROBADO"
        elif last and last.get("status") in ("failed", "error"):
            verdict = "BLOQUEADO"
        else:
            verdict = "APROBADO CON OBSERVACIONES"

    summary = str(qa.get("summary") or "").strip()
    if not summary:
        if last:
            dur = f" en {last['duration_ms'] / 1000:.1f} s" if last.get("duration_ms") else ""
            summary = (
                f"Validación de `{code}` con veredicto **{verdict}**. "
                f"Última ejecución ({last.get('suite') or 'general'}): "
                f"{last.get('passed', 0)} pasados, {last.get('failed', 0)} fallidos, {last.get('skipped', 0)} omitidos{dur}."
            )
        else:
            summary = f"Reporte QA registrado para `{code}` con veredicto **{verdict}**."

    # 2. Trazabilidad de Cambios
    changes = list(qa.get("changes_trace") or [])
    if not changes:
        commit_ref = commits[0]["short"] if commits else "—"
        scope = task.get("technical_scope") or []
        if scope:
            for s in scope:
                if isinstance(s, dict) and s.get("path"):
                    changes.append({
                        "commit": commit_ref,
                        "file": s["path"],
                        "change_type": "Modificado",
                        "description": s.get("responsibility") or "Cambio planificado en la tarea",
                    })
        elif task.get("files"):
            for f in task["files"]:
                changes.append({
                    "commit": commit_ref,
                    "file": f,
                    "change_type": "Modificado",
                    "description": "Archivo vinculado a la tarea",
                })
    change_rows = []
    if changes:
        for ch in changes:
            change_rows.append(
                f"| `{_cell(ch.get('commit') or '—')}` | `{_cell(ch.get('file') or '—')}` | "
                f"{_cell(ch.get('change_type') or 'Modificado')} | {_cell(ch.get('description') or '—')} |"
            )
    else:
        change_rows.append("| `—` | `—` | Modificado | Sin cambios de archivo registrados todavía |")

    # Recolectar capturas QA deduplicadas (qa.screenshots, runs[*].screenshots, evidence_links de imagen y descubiertas)
    shots: list[tuple[str, str]] = []
    seen_shots: set[str] = set()

    def _add_shot(raw_path: str, label: str = "") -> None:
        p = str(raw_path or "").strip().replace("\\", "/")
        if p.startswith("./"):
            p = p[2:]
        if not p or not _is_image_ref(p) or p in seen_shots:
            return
        if media_root is not None and not re.match(r"^(?:https?:|data:|/)", p):
            rel = p[len("media/"):] if p.startswith("media/") else p
            if not (media_root / rel).is_file():
                return
        seen_shots.add(p)
        shots.append((p, _caption_for_shot(p, label)))

    for s in (qa.get("screenshots") or []):
        _add_shot(str(s))
    for r in runs:
        for s in (r.get("screenshots") or []):
            _add_shot(str(s))
    for ev in (qa.get("evidence_links") or []):
        if isinstance(ev, dict):
            art = str(ev.get("artifact") or ev.get("path") or "").strip()
            if _is_image_ref(art):
                ca = str(ev.get("ca_id") or "").strip()
                note = str(ev.get("note") or "").strip()
                lbl = " — ".join(x for x in (ca, note) if x)
                _add_shot(art, lbl)
        elif _is_image_ref(str(ev)):
            _add_shot(str(ev))
    for s in (discovered_screenshots or []):
        _add_shot(str(s))

    # 3. Matriz de Pruebas Ejecutadas
    matrix = list(qa.get("test_matrix") or [])
    if not matrix:
        cas = task.get("acceptance_criteria") or []
        default_status = "PASS" if (last and last.get("status") == "passed") else ("FAIL" if (last and last.get("status") in ("failed", "error")) else "SKIP")
        shot_suffix = f" · {len(shots)} captura(s)" if shots else ""
        default_ev = f"run #{last['id']} ({last.get('suite') or 'tests'}){shot_suffix}" if last else (f"{len(shots)} captura(s)" if shots else "Pendiente de evidencia")
        if cas:
            for i, c in enumerate(cas, 1):
                formatted = _format_ca(c, i)
                cid = c.get("id") if isinstance(c, dict) and c.get("id") else f"CA-{i:02d}"
                kind = c.get("kind") if isinstance(c, dict) and c.get("kind") else "Flujo"
                matrix.append({
                    "ca_id": cid,
                    "scenario": kind,
                    "precondition": "Entorno configurado según plan",
                    "expected": formatted,
                    "status": default_status,
                    "evidence": default_ev,
                })
        elif runs:
            for i, r in enumerate(runs[:10], 1):
                st = "PASS" if r["status"] == "passed" else ("SKIP" if r["status"] == "skipped" else "FAIL")
                matrix.append({
                    "ca_id": f"CA-{i:02d}",
                    "scenario": r.get("suite") or "Suite automatizada",
                    "precondition": f"`{r.get('command') or 'comando de pruebas'}`",
                    "expected": f"0 fallos ({r.get('passed', 0)} pasados, {r.get('failed', 0)} fallidos, {r.get('skipped', 0)} omitidos)",
                    "status": st,
                    "evidence": f"run #{r['id']} ({r['created_at'][:16].replace('T', ' ')} UTC)",
                })
    matrix_rows = []
    if matrix:
        for row_item in matrix:
            matrix_rows.append(
                f"| `{_cell(row_item.get('ca_id') or 'CA-01')}` | {_cell(row_item.get('scenario'))} | "
                f"{_cell(row_item.get('precondition'))} | {_cell(row_item.get('expected'))} | "
                f"**{_cell(row_item.get('status') or 'SKIP')}** | {_cell(row_item.get('evidence'))} |"
            )
    else:
        matrix_rows.append("| `CA-01` | Validación general | Sin ejecuciones registradas | Cumplimiento de criterios | **SKIP** | Pendiente |")

    # 4. Hallazgos y Correcciones
    resolved = list(qa.get("findings_resolved") or []) or list(auto_findings or [])
    if not resolved and runs:
        failed_prev = next((r for r in runs if r.get("status") in ("failed", "error") and (r.get("output") or "").strip()), None)
        if failed_prev and runs[0].get("status") == "passed":
            excerpt = "\n".join(failed_prev["output"].strip().splitlines()[-25:])
            resolved.append({
                "defect": f"Fallo previo en suite `{failed_prev.get('suite') or 'tests'}` resuelto en ejecución posterior",
                "language": "text",
                "error_snippet": excerpt,
                "regression_test": failed_prev.get("command") or failed_prev.get("suite") or "tests",
            })
    resolved_lines: list[str] = []
    for idx, item in enumerate(resolved, 1):
        resolved_lines.extend(_render_finding_entry(item, idx, is_resolved=True))
    if not resolved_lines:
        resolved_lines = ["- Sin defectos bloqueantes detectados durante el ciclo."]

    pending = list(qa.get("findings_pending") or [])
    pending_lines: list[str] = []
    for idx, item in enumerate(pending, 1):
        pending_lines.extend(_render_finding_entry(item, idx, is_resolved=False))
    if not pending_lines:
        pending_lines = ["- Sin riesgos ni limitaciones pendientes reportadas."]

    # 5. Validación Técnica y Evidencias
    cmd_output = str(qa.get("commands_output") or "").strip()
    if not cmd_output and runs:
        blocks = []
        for r in runs[:5]:
            hdr = (
                f"$ {r.get('command') or r.get('suite') or 'tests'}\n"
                f"# {r['status'].upper()}: {r.get('passed', 0)} passed, {r.get('failed', 0)} failed, {r.get('skipped', 0)} skipped"
                + (f" ({r['duration_ms'] / 1000:.2f}s)" if r.get("duration_ms") else "")
            )
            if r.get("output"):
                hdr += "\n" + r["output"][-2500:].rstrip()
            blocks.append(hdr)
        cmd_output = "\n\n".join(blocks)
    if not cmd_output:
        cmd_output = "# Sin salida de comandos registrada."
    cmd_output = cmd_output.replace("```", "ˋˋˋ")

    ev_links = qa.get("evidence_links") or []
    ev_lines = []
    for ev in ev_links:
        if isinstance(ev, dict):
            ev_lines.append(f"- `{ev.get('ca_id') or 'CA-01'}` → `{ev.get('artifact') or ev.get('path') or '—'}`" + (f" ({ev['note']})" if ev.get("note") else ""))
        elif str(ev).strip():
            ev_lines.append(f"- {str(ev).strip()}")
    if not ev_lines:
        ev_lines = [f"- `CA-01` → Log de ejecución registrado en Spec2Ship (`test_runs`: {len(runs)} ejecución(es))."]
        for spath, caption in shots:
            ev_lines.append(f"- `{spath}` → {caption}")

    visual_lines: list[str] = []
    if shots:
        visual_lines.extend(["", "### Evidencias Visuales (Capturas QA)", ""])
        for spath, caption in shots:
            md_src = spath.replace(" ", "%20")
            safe_cap = caption.replace("]", "").replace("[", "")
            visual_lines.append(f"![{safe_cap}]({md_src})")
            visual_lines.append("")

    callout_kind = "TIP" if verdict == "APROBADO" else ("WARNING" if verdict == "APROBADO CON OBSERVACIONES" else "CAUTION")

    body = [
        f"# Reporte QA · {code} — {title}",
        "",
        "## 1. Encabezado y Resumen Ejecutivo",
        "",
        f"- **Código de Tarea:** `{code}`",
        f"- **Fecha:** {date_str}",
        f"- **Tipo de Intervención:** `{intervention}`",
        f"- **Entorno de Ejecución:** {env}",
        f"- **Veredicto:** **{verdict}**",
        "",
        f"> [!{callout_kind}]",
        f"> {summary}",
        "",
        "## 2. Trazabilidad de Cambios (Código vs. Plan)",
        "",
        "| Commit | Archivo | Tipo (Nuevo/Modificado/Fix) | Descripción del cambio |",
        "| :--- | :--- | :--- | :--- |",
        *change_rows,
        "",
        "## 3. Matriz de Pruebas Ejecutadas (Vinculada a los Criterios de Aceptación)",
        "",
        "| ID / CA | Escenario / Flujo | Precondición / Datos | Resultado Esperado | Estado (PASS/FAIL/SKIP) | Evidencia (Captura / Log) |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
        *matrix_rows,
        "",
        "## 4. Hallazgos y Correcciones Aplicadas Durante QA",
        "",
        "### Resueltos en el ciclo",
        "",
        *resolved_lines,
        "",
        "### Pendientes / Riesgos / Limitaciones de entorno",
        "",
        *pending_lines,
        "",
        "## 5. Validación Técnica y Evidencias",
        "",
        "```text",
        cmd_output,
        "```",
        "",
        "### Capturas y artefactos vinculados",
        "",
        *ev_lines,
        *visual_lines,
    ]
    return "\n".join(body).strip() + "\n"
