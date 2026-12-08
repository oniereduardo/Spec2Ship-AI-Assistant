"""Indicaciones de Spec2Ship en el archivo global de instrucciones de cada agente.

- claude-hook      → ~/.claude/CLAUDE.md
- antigravity-hook → ~/.gemini/GEMINI.md
- opencode-plugin  → ~/.config/opencode/AGENTS.md

Se añade un bloque delimitado por marcas (una por agente) y el resto del archivo no se toca. Antes de modificar un
archivo existente se guarda una copia «<archivo>.orch-bak». Si el archivo ya apunta a Spec2Ship sin las marcas
(indicaciones escritas a mano), se informa como «manual» y no se instala nada salvo que se pida expresamente.

S2S-086: si el bloque instalado no coincide con la plantilla actual (versión anterior, otro idioma) su estado es
«outdated»; al arrancar el backend, `refresh_outdated` lo reescribe en su sitio (solo lo que hay entre las marcas).
"""
import os
import platform
import re
import shutil
from pathlib import Path

from app.core import settings
from app.core.config import ORCH_ROOT
from app.modules.agents import profiles as agent_profiles
FILES = {
    "claude-hook": "~/.claude/CLAUDE.md",
    "antigravity-hook": "~/.gemini/GEMINI.md",
    "opencode-plugin": "~/.config/opencode/AGENTS.md",
}


def target(delivery: str) -> Path | None:
    prof = agent_profiles.get_profile(delivery)
    rel = (prof or {}).get("instructions_file") or FILES.get(delivery)
    return Path(os.path.expanduser(rel)) if rel else None


def _start(agent: str) -> str:
    return f'<!-- ai-orchestrator:start agent="{agent}" -->'


def _end(agent: str) -> str:
    return f'<!-- ai-orchestrator:end agent="{agent}" -->'


def _block_re(agent: str) -> re.Pattern:
    return re.compile(r"\n*" + re.escape(_start(agent)) + r".*?" + re.escape(_end(agent)) + r"\n*", re.S)


def slug(agent: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", agent.lower()).strip("-")


def _short(p: Path) -> str:
    """Ruta con ~ en lugar de la carpeta personal (más legible para el agente y para el usuario)."""
    home = str(Path.home())
    s = str(p)
    return "~" + s[len(home):] if s == home or s.startswith(home + os.sep) else s


def block(agent: str, lang: str | None = None) -> str:
    root = _short(ORCH_ROOT)
    is_win = platform.system() == "Windows"
    rules = f"{root}/core-rules/{slug(agent)}.md"
    orch_projects = "orch projects" if is_win else f"{root}/bin/orch projects"
    orch = f"orch" if is_win else f'ORCH_AGENT="{agent}" {root}/bin/orch'
    start_cmd = f"{root}\\start.ps1" if is_win else f"{root}/start.sh --api"
    # S2S-099: el hook commit-msg comprueba el Memory-First del agente que hace el commit (ORCH_AGENT)
    git_commit = f'$env:ORCH_AGENT="{agent}"; git commit' if is_win else f'ORCH_AGENT="{agent}" git commit'
    lang = lang or settings.load().get("language", "es")
    if lang == "en":
        body = f"""## Spec2Ship Project Assistant

You are **{agent}**. In the projects registered in Spec2Ship (`{orch_projects}`):

1. Read `{root}/ORCHESTRATOR.md` and follow `{root}/core-rules/00-orchestrator-protocol.md` plus the mandatory global standards (`01-task-planning-standard.md`, `02-commit-standard.md`, `03-qa-report-standard.md`, `04-docs-and-artifacts-standard.md`, `05-task-classification-standard.md`, `06-multi-agent-coordination-standard.md`).
2. **Memory-First, per task**: when you take a task and before exploring the code, ask Spec2Ship's memory for its context: `spec2ship-memory-graph` MCP → `get_task_context` (`task` = its code, `role`) or `{orch} context <CODE> --role <role>`. It brings the modules and contracts the task touches, what happened before in them (decisions, reopenings, QA failures, commits) and the mandatory rules as references (you already have them). Keep its `version` and send it as `since_version` (`--since`) when asking again: if nothing changed you only get "unchanged". Expand only what you need with `read_memory_node` (also `task:<code>`), `inspect_contract` or `search_memory_graph`. Without a task: `get_project_context` with `known_rules="*"`. If memory does not cover something, explore the code and note it in the task log. Spec2Ship also hands it to you when you claim a task, move it to in progress or get an inbox message about it, and the git hook rejects a commit `[CODE]` whose context you never received: commit with `{git_commit} …`.
3. **Every task you write comes with its plan**: classify its complexity (time and whether the plan needs approval), its priority (order) and its required role with `05-task-classification-standard.md` (skill `task-classification`), and create it with `{orch} task new "Title" -f plan.md --complexity <level> --priority <level> --role <role> --hours <N>`, without `--agent`: Spec2Ship assigns it to the right agent. No task starts without a plan; high and critical complexity wait for "APPROVED". Next task to implement: `{orch} next`.
4. **Several agents at once** (`06-multi-agent-coordination-standard.md`): before modifying a file, run `{orch} files check <paths>`; do not modify files reserved by another agent's task in progress (coordinate with `{orch} ask` or a handoff) nor uncommitted changes that are not yours. If you inherit a task from a disabled agent, check its status and decide the order with `{orch} next`.
5. Your role rules: `{rules}` (plus `{root}/projects/<id>/rules/` if it exists). Skills: `{root}/skills/`. Code map: `{root}/projects/<id>/context/PROJECT_MAP.md`.
6. Report every task, plan, status change, test result and handoff with `{orch} …`.
   If Spec2Ship does not answer: `{start_cmd}`.
7. Documents the user asks for (reports, plans, specs…): save them as `.md` with
   `{orch} artifact save -t "Title" -f file.md --type <type>`.

Outside those projects, this block does not apply."""
    else:
        body = f"""## Spec2Ship Project Assistant

Eres **{agent}**. En los proyectos registrados en Spec2Ship (`{orch_projects}`):

1. Lee `{root}/ORCHESTRATOR.md` y sigue `{root}/core-rules/00-orchestrator-protocol.md` junto con los estándares globales obligatorios (`01-task-planning-standard.md`, `02-commit-standard.md`, `03-qa-report-standard.md`, `04-docs-and-artifacts-standard.md`, `05-task-classification-standard.md`, `06-multi-agent-coordination-standard.md`).
2. **Memory-First, por tarea**: al tomar una tarea y antes de explorar el código, pide su contexto a la memoria de Spec2Ship: MCP `spec2ship-memory-graph` → `get_task_context` (`task` = su código, `role`) o `{orch} context <CÓDIGO> --role <rol>`. Trae los módulos y contratos que toca la tarea, lo que pasó antes en ellos (decisiones, reaperturas, fallos de QA, commits) y las reglas obligatorias como referencia (ya las tienes). Guarda su `version` y envíala como `since_version` (`--since`) al volver a pedirlo: si nada cambió recibes solo «sin cambios». Amplía solo lo que necesites con `read_memory_node` (también `task:<código>`), `inspect_contract` o `search_memory_graph`. Sin tarea: `get_project_context` con `known_rules="*"`. Si la memoria no cubre algo, explóralo en el código y anótalo en el log de la tarea. Spec2Ship también te lo entrega al tomar una tarea, pasarla a en curso o recibir un mensaje del buzón sobre ella, y el hook de git rechaza un commit `[CÓDIGO]` cuyo contexto nunca recibiste: haz los commits con `{git_commit} …`.
3. **Toda tarea que redactes llega con su plan**: clasifica su complejidad (tiempo y si el plan necesita aprobación), su prioridad (orden) y su rol requerido con `05-task-classification-standard.md` (skill `task-classification`), y créala con `{orch} task new "Título" -f plan.md --complexity <nivel> --priority <nivel> --role <rol> --hours <N>`, sin `--agent`: Spec2Ship la asigna al agente adecuado. Ninguna tarea se empieza sin plan; las de complejidad alta y crítica esperan «APROBADO». Siguiente tarea a implementar: `{orch} next`.
4. **Varios agentes a la vez** (`06-multi-agent-coordination-standard.md`): antes de modificar un archivo, ejecuta `{orch} files check <rutas>`; no modifiques archivos reservados por la tarea en curso de otro agente (coordínalo con `{orch} ask` o un relevo) ni cambios sin commitear que no sean tuyos. Si heredas una tarea de un agente deshabilitado, verifica su estado y decide el orden con `{orch} next`.
5. Tus reglas de rol: `{rules}` (más `{root}/projects/<id>/rules/` si existe). Skills: `{root}/skills/`. Mapa del código: `{root}/projects/<id>/context/PROJECT_MAP.md`.
6. Reporta cada tarea, plan, cambio de estado, resultado de test y relevo con `{orch} …`.
   Si Spec2Ship no responde: `{start_cmd}`.
7. Documentos que pida el usuario (informes, planes, specs…): guárdalos como `.md` con
   `{orch} artifact save -t "Título" -f archivo.md --type <tipo>`.

Fuera de esos proyectos, este bloque no aplica."""
    return f"{_start(agent)}\n{body}\n{_end(agent)}\n"


def _manual(text: str, agent: str) -> bool:
    """El archivo ya apunta a Spec2Ship sin nuestras marcas (indicaciones escritas a mano)."""
    rest = _block_re(agent).sub("\n", text)
    rest = re.sub(r"<!-- ai-orchestrator:start.*?<!-- ai-orchestrator:end[^>]*-->", "", rest, flags=re.S)
    needles = ("ORCHESTRATOR.md", "core-rules/00-orchestrator-protocol", str(ORCH_ROOT), _short(ORCH_ROOT) + "/")
    return any(n in rest for n in needles)


def _installed_block(text: str, agent: str) -> str | None:
    m = re.search(re.escape(_start(agent)) + r".*?" + re.escape(_end(agent)), text, re.S)
    return m.group(0) if m else None


def status(delivery: str, agent: str) -> str:
    """installed | outdated | manual | missing | unsupported"""
    p = target(delivery)
    if not p:
        return "unsupported"
    try:
        text = p.read_text(encoding="utf-8")
    except OSError:
        return "missing"
    current = _installed_block(text, agent)
    if current is not None:
        return "installed" if current.strip() == block(agent).strip() else "outdated"
    return "manual" if _manual(text, agent) else "missing"


def _render(old: str | None, agent: str, install: bool) -> str | None:
    m = _block_re(agent).search(old or "") if install else None
    if m:
        # Actualizar: el bloque nuevo ocupa el sitio del anterior y el resto del archivo queda igual
        before, after = old[:m.start()].rstrip("\n"), old[m.end():].lstrip("\n")
        return (before + "\n\n" if before else "") + block(agent) + ("\n" + after if after else "")
    text = _block_re(agent).sub("\n\n", old or "").strip("\n")
    if install:
        text = (text + "\n\n" if text else "") + block(agent)
    elif not text:
        return None
    else:
        text += "\n"
    return text


def plan(delivery: str, agent: str, install: bool = True) -> dict:
    p = target(delivery)
    if not p:
        raise ValueError(f"El tipo de entrega «{delivery}» no tiene archivo de instrucciones conocido; añádelas a mano")
    old = p.read_text(encoding="utf-8") if p.exists() else None
    new = _render(old, agent, install)
    return {"file": str(p), "exists": old is not None, "changes": new != old, "action": "install" if install else "uninstall",
            "status": status(delivery, agent), "old_content": old, "content": new,
            "backup": str(p.with_name(p.name + ".orch-bak")) if old is not None else None}


def apply(delivery: str, agent: str, install: bool = True, force: bool = False) -> dict:
    out = plan(delivery, agent, install)
    if install and out["status"] == "manual" and not force:
        raise PermissionError("Este archivo ya tiene indicaciones de Spec2Ship escritas a mano; no se añade otra copia")
    p = Path(out["file"])
    if out["changes"]:
        if p.exists():
            shutil.copy2(p, p.with_name(p.name + ".orch-bak"))
        if out["content"] is None:
            p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(out["content"], encoding="utf-8")
    out.pop("content", None)
    out.pop("old_content", None)
    out["status"] = status(delivery, agent)
    return out


def refresh_outdated(agents: list[dict]) -> list[dict]:
    """Reescribe los bloques desactualizados de los agentes configurados (S2S-086). No toca archivos sin bloque ni
    indicaciones escritas a mano. Devuelve [{agent, file}] de lo actualizado."""
    done = []
    for a in agents:
        name, delivery = a.get("name") or "", a.get("delivery") or ""
        if not name or not target(delivery):
            continue
        try:
            if status(delivery, name) == "outdated":
                out = apply(delivery, name, install=True)
                done.append({"agent": name, "file": out["file"]})
        except (OSError, ValueError, PermissionError):
            continue
    return done
