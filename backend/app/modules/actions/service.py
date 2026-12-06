"""Motor de acciones propias y versionadas en repositorio (.spec2ship/actions.json).

Características:
- Ejecución siempre sin intérprete de shell (`subprocess.run([cmd, *args])`).
- Variables globales `{PROJECT_ROOT}`, `{PROJECT_ID}`, `{ORCH_ROOT}` y parámetros tipados `{param:<nombre>}`.
- Subcarpeta de trabajo relativa al proyecto (`subdir`) validada contra path traversal.
- Variables de entorno opcionales (`env`) con referencias a secretos del llavero (`secret:<clave>`).
- Acciones versionadas en `<proyecto>/.spec2ship/actions.json` (solo lectura en el listado; siempre exigen
  confirmación explícita antes de ejecutarse).
- Catálogo de presets por stack (`templates/actions/presets.json`) + sugerencias de `package.json` y `Makefile`.
"""
import hashlib
import json
import os
import sys
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core.config import ORCH_ROOT
from app.core import secrets as secrets_svc

REGISTRY = ORCH_ROOT / "actions" / "actions.json"
PRESETS_FILE = Path(__file__).resolve().parents[2] / "templates" / "actions" / "presets.json"
REPO_ACTIONS_REL = Path(".spec2ship") / "actions.json"

BAD_CMD = re.compile(r"[\s;|&$`<>(){}]")
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PARAM_TOKEN_RE = re.compile(r"\{param:([a-zA-Z0-9_-]+)\}")
# «target:» o «target::», pero no asignaciones «VAR := x» / «VAR ::= x».
MAKE_TARGET_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)\s*:(?!:?=)")
# Nombres de variable que suelen guardar credenciales: al compartir no se copian sus valores en claro.
SENSITIVE_ENV = re.compile(r"(token|secret|passw|pwd|api[_-]?key|apikey|auth|credential|private|cookie|session)", re.I)
MAKE_SKIP = {".PHONY", ".DEFAULT", ".SUFFIXES", ".SILENT", ".EXPORT_ALL_VARIABLES", "all"}


class ActionParam(BaseModel):
    name: str = Field(..., min_length=1, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    label: str = Field("", max_length=80)
    type: str = Field("text", pattern="^(text|select|bool)$")
    required: bool = False
    default: str | bool = ""
    options: list[str] = Field(default_factory=list)
    placeholder: str = Field("", max_length=120)
    flag: str = Field("", max_length=80)
    allow_dash: bool = False  # permite valores que empiezan por «-» (por defecto no: evita inyectar opciones)


class ActionIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str = Field("", max_length=400)
    command: str = Field(..., min_length=1, max_length=200)
    args: list[str] = Field(default_factory=list)
    needs_project: bool = Field(False, description="preguntar el proyecto al ejecutar")
    project_id: Optional[str] = Field(None, description="proyecto fijo por defecto")
    cwd: str = Field("project", pattern="^(project|orch)$")
    subdir: str = Field("", max_length=200)
    params: list[ActionParam] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    external: bool = Field(False, description="toca servicios externos: exige confirmación al ejecutar")
    save_artifact: bool = False
    timeout: int = Field(120, ge=5, le=600)


class ActionPatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    description: Optional[str] = Field(None, max_length=400)
    command: Optional[str] = Field(None, min_length=1, max_length=200)
    args: Optional[list[str]] = None
    needs_project: Optional[bool] = None
    project_id: Optional[str] = None
    cwd: Optional[str] = Field(None, pattern="^(project|orch)$")
    subdir: Optional[str] = Field(None, max_length=200)
    params: Optional[list[ActionParam]] = None
    env: Optional[dict[str, str]] = None
    external: Optional[bool] = None
    save_artifact: Optional[bool] = None
    timeout: Optional[int] = Field(None, ge=5, le=600)


def slug_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "accion"


def check_command(cmd: str) -> None:
    if not cmd or BAD_CMD.search(cmd):
        raise HTTPException(400, "El comando debe ser un único ejecutable (los argumentos van aparte, sin ; | & $ …)")


def check_subdir(subdir: str) -> str:
    clean = (subdir or "").strip()
    if not clean:
        return ""
    # Se valida con las reglas de POSIX y de Windows a la vez: en Windows «/tmp» no es absoluta (no tiene unidad) y
    # en POSIX «C:\\x» tampoco; ninguna de las dos debe valer como subcarpeta, ni «..» con cualquier separador.
    parts = re.split(r"[\\/]+", clean)
    if (clean[0] in "/\\" or PureWindowsPath(clean).drive or PurePosixPath(clean).is_absolute()
            or PureWindowsPath(clean).is_absolute() or ".." in parts):
        raise HTTPException(400, "La subcarpeta debe ser relativa al proyecto y sin «..»")
    return "/".join(x for x in parts if x and x != ".")


def check_params(params: list[dict[str, Any]]) -> None:
    seen: set[str] = set()
    for p in params:
        name = p.get("name", "")
        if name in seen:
            raise HTTPException(400, f"Parámetro duplicado: {name}")
        seen.add(name)
        if p.get("type") == "select" and not p.get("options"):
            raise HTTPException(400, f"El parámetro «{name}» de tipo lista necesita al menos una opción")


def check_env(env: dict[str, str]) -> None:
    for k in env:
        if not ENV_KEY_RE.match(k):
            raise HTTPException(400, f"Variable de entorno no válida: {k}")


def validate_action_dict(data: dict[str, Any]) -> None:
    check_command(data.get("command", ""))
    if data.get("subdir"):
        data["subdir"] = check_subdir(data["subdir"])
    if data.get("params"):
        check_params(data["params"])
    if data.get("env"):
        check_env(data["env"])


def load_local(registry: Path = REGISTRY) -> list[dict[str, Any]]:
    if not registry.exists():
        return []
    try:
        raw = json.loads(registry.read_text(encoding="utf-8"))
        return raw.get("actions", []) if isinstance(raw, dict) else []
    except (json.JSONDecodeError, AttributeError, OSError):
        return []


def save_local(actions: list[dict[str, Any]], registry: Path = REGISTRY) -> None:
    registry.parent.mkdir(parents=True, exist_ok=True)
    if registry.exists():
        shutil.copy2(registry, registry.with_suffix(".json.bak"))
    registry.write_text(json.dumps({"actions": actions}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _is_path_cmd(cmd: str) -> bool:
    return cmd.startswith(("./", ".\\")) or "/" in cmd or "\\" in cmd


def resolve_command(cmd: str, workdir: Optional[Path] = None, project_root: Optional[Path] = None) -> Optional[list[str]]:
    """argv inicial para ejecutar `cmd` sin shell, o None si no se encuentra.

    - Un ejecutable del PATH: tal cual.
    - Una ruta relativa (./mvnw, scripts/x.sh): se busca en la carpeta de trabajo (proyecto + subdir) y debe quedar
      dentro del proyecto. Si no tiene permiso de ejecución (repos clonados sin +x), se lanza con el intérprete de su
      línea «#!» o con `sh` si es un .sh.
    """
    if not cmd:
        return None
    if os.path.isabs(cmd):
        return [cmd] if shutil.which(cmd) else None
    if not _is_path_cmd(cmd):
        return [cmd] if shutil.which(cmd) else None
    if not workdir:
        return [cmd] if shutil.which(cmd) else None
    root = (project_root or workdir).resolve()
    cand = (workdir / cmd).resolve()
    if not cand.is_relative_to(root) or not cand.is_file():
        return None
    if sys.platform == "win32" or os.access(cand, os.X_OK):
        return [str(cand)]
    try:
        first = cand.open("rb").readline(200).decode("utf-8", "ignore").strip()
    except OSError:
        return None
    if first.startswith("#!"):
        interp = first[2:].split()
        if interp and (shutil.which(interp[0]) or Path(interp[0]).is_file()):
            return [*interp, str(cand)]
    if cand.suffix == ".sh" and shutil.which("sh"):
        return ["sh", str(cand)]
    return None


def command_available(cmd: str, project_path: Optional[Path] = None, subdir: str = "") -> bool:
    workdir = (project_path / subdir) if (project_path and subdir) else project_path
    return resolve_command(cmd, workdir, project_path) is not None


def _uses_project_var(action: dict[str, Any]) -> bool:
    if any("{PROJECT_" in x for x in action.get("args", [])):
        return True
    if any("{PROJECT_" in str(v) for v in (action.get("env") or {}).values()):
        return True
    return bool(action.get("subdir"))


def fingerprint(entry: dict[str, Any]) -> str:
    """Huella de lo que se ejecuta (comando, argumentos, carpeta, env…): lo confirmado debe ser lo ejecutado."""
    keys = ("command", "args", "cwd", "subdir", "params", "env", "external", "timeout")
    return hashlib.sha256(json.dumps({k: entry.get(k) for k in keys}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def uses_secrets(env: dict[str, Any] | None) -> list[str]:
    return [k for k, v in (env or {}).items() if isinstance(v, str) and v.strip().startswith("secret:")]


def shareable_env(env: dict[str, Any] | None, *, for_repo: bool) -> tuple[dict[str, str], list[str]]:
    """Variables que se pueden compartir. Se omiten los valores en claro de nombres sensibles (TOKEN, PASSWORD…) y,
    en el repositorio, también las referencias `secret:` (allí no se permiten)."""
    keep, omitted = {}, []
    for k, v in (env or {}).items():
        ref = isinstance(v, str) and v.strip().startswith("secret:")
        if (ref and for_repo) or (not ref and SENSITIVE_ENV.search(k)):
            omitted.append(k)
        else:
            keep[k] = v
    return keep, omitted


def public_action(a: dict[str, Any], *, source: str = "local", project_path: Optional[Path] = None,
                  repo_project_id: Optional[str] = None) -> dict[str, Any]:
    if source == "repo":
        mode = "fixed"
        req_proj = False
        req_confirm = True
    else:
        mode = "ask" if a.get("needs_project") else ("fixed" if a.get("project_id") else "none")
        req_proj = mode == "ask" or (mode == "none" and _uses_project_var(a))
        req_confirm = bool(a.get("external"))
    return {
        "subdir": "",
        "params": [],
        "env": {},
        **a,
        "source": source,
        "repo_project_id": repo_project_id,
        "available": command_available(a.get("command", ""), project_path, a.get("subdir", "")),
        "project_mode": mode,
        "requires_project": req_proj,
        "requires_confirm": req_confirm,
        **({"fingerprint": fingerprint(a)} if source == "repo" else {}),
    }


def load_repo_actions(projects: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Descubre acciones en <PROJECT_ROOT>/.spec2ship/actions.json para los proyectos indicados."""
    found: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []
    for p in projects:
        root = Path(p["path"])
        f = root / REPO_ACTIONS_REL
        if not f.is_file():
            continue
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append({"project_id": p["id"], "file": REPO_ACTIONS_REL.as_posix(), "message": str(exc)})
            continue
        entries = raw.get("actions", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else None)
        if not isinstance(entries, list):
            warnings.append({"project_id": p["id"], "file": REPO_ACTIONS_REL.as_posix(),
                             "message": "Formato no válido (se esperaba una lista o {\"actions\": [...]})"})
            continue
        seen_ids: set[str] = set()
        for idx, item in enumerate(entries):
            if not isinstance(item, dict):
                warnings.append({"project_id": p["id"], "file": REPO_ACTIONS_REL.as_posix(),
                                 "message": f"Entrada #{idx + 1} ignorada: no es un objeto"})
                continue
            try:
                parsed = ActionIn.model_validate(item)
                d = parsed.model_dump()
                validate_action_dict(d)
            except Exception as exc:  # noqa: BLE001
                warnings.append({"project_id": p["id"], "file": REPO_ACTIONS_REL.as_posix(),
                                 "message": f"Entrada «{item.get('name', idx + 1)}» ignorada: {getattr(exc, 'detail', exc)}"})
                continue
            if uses_secrets(d.get("env")):
                warnings.append({"project_id": p["id"], "file": REPO_ACTIONS_REL.as_posix(),
                                 "message": f"Entrada «{d['name']}» ignorada: las acciones del repositorio no pueden leer "
                                            f"secretos del llavero ({', '.join(uses_secrets(d.get('env')))}); cópiala a tus acciones"})
                continue
            raw_id = slug_id(str(item.get("id") or d["name"]))
            if raw_id in seen_ids:
                warnings.append({"project_id": p["id"], "file": REPO_ACTIONS_REL.as_posix(),
                                 "message": f"Entrada «{d['name']}» ignorada: id «{raw_id}» repetido"})
                continue
            seen_ids.add(raw_id)
            d["id"] = f"repo:{p['id']}:{raw_id}"
            d["raw_id"] = raw_id
            d["project_id"] = p["id"]
            d["needs_project"] = False
            found.append(public_action(d, source="repo", project_path=root, repo_project_id=p["id"]))
    return found, warnings


def export_action_to_repo(action: dict[str, Any], project: dict[str, Any], *, overwrite: bool = False) -> dict[str, Any]:
    root = Path(project["path"])
    if not root.is_dir():
        raise HTTPException(404, f"No existe la carpeta del proyecto: {root}")
    target = root / REPO_ACTIONS_REL
    existing: list[dict[str, Any]] = []
    if target.is_file():
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            existing = raw.get("actions", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(400, f"{REPO_ACTIONS_REL.as_posix()} no es JSON válido; corrígelo antes de instalar ({exc})")

    raw_id = slug_id(action.get("raw_id") or action.get("id") or action["name"])
    env, omitted = shareable_env(action.get("env"), for_repo=True)
    clean_entry = {
        "id": raw_id,
        "name": action["name"],
        "description": action.get("description", ""),
        "command": action["command"],
        "args": action.get("args", []),
        "cwd": action.get("cwd", "project"),
        "subdir": action.get("subdir", ""),
        "params": action.get("params", []),
        "env": env,
        "external": bool(action.get("external", False)),
        "save_artifact": bool(action.get("save_artifact", False)),
        "timeout": int(action.get("timeout", 120)),
    }
    idx = next((i for i, x in enumerate(existing) if slug_id(str(x.get("id") or x.get("name", ""))) == raw_id), None)
    if idx is not None:
        if not overwrite:
            raise HTTPException(409, f"Ya existe una acción con id '{raw_id}'")
        existing[idx] = clean_entry
    else:
        existing.append(clean_entry)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"actions": existing}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"file": str(target), "relative": REPO_ACTIONS_REL.as_posix(), "action_id": f"repo:{project['id']}:{raw_id}",
            "omitted_env": omitted}


def _resolve_params(action: dict[str, Any], supplied: dict[str, Any]) -> dict[str, str]:
    resolved: dict[str, str] = {}
    for p in action.get("params", []):
        name = p["name"]
        ptype = p.get("type", "text")
        raw_val = supplied[name] if name in supplied and supplied[name] is not None else p.get("default", "")
        if ptype == "bool":
            truthy = raw_val if isinstance(raw_val, bool) else str(raw_val).strip().lower() in ("1", "true", "yes", "si", "sí", "on")
            resolved[name] = (p.get("flag") or "true") if truthy else ""
            continue
        sval = str(raw_val).strip() if raw_val is not None else ""
        if p.get("required") and not sval:
            raise HTTPException(400, f"Falta el parámetro obligatorio «{p.get('label') or name}»")
        if ptype == "text" and sval.startswith("-") and not p.get("allow_dash"):
            raise HTTPException(400, f"«{p.get('label') or name}» no puede empezar por «-» (se interpretaría como una opción del comando)")
        if ptype == "select" and sval and p.get("options") and sval not in p["options"]:
            raise HTTPException(400, f"Valor no permitido para «{name}»: {sval}")
        resolved[name] = sval
    return resolved


def _substitute(text: str, variables: dict[str, str], param_vals: dict[str, str]) -> str:
    out = text
    for k, v in variables.items():
        out = out.replace("{" + k + "}", v)
    def repl(m: re.Match[str]) -> str:
        pname = m.group(1)
        if pname not in param_vals:
            raise HTTPException(400, f"Parámetro desconocido en los argumentos: {pname}")
        return param_vals[pname]
    out = PARAM_TOKEN_RE.sub(repl, out)
    if re.search(r"\{(PROJECT_ROOT|PROJECT_ID|ORCH_ROOT)\}", out):
        raise HTTPException(400, "Esta acción necesita un proyecto")
    return out


def execute_action(action: dict[str, Any], *, source: str, project: Optional[dict[str, Any]],
                   confirm: bool, supplied_params: dict[str, Any], orch_root: Path = ORCH_ROOT) -> dict[str, Any]:
    if source == "repo" and not confirm:
        raise HTTPException(409, "Esta acción viene del repositorio; reenvía con confirm=true")
    if source == "repo" and uses_secrets(action.get("env")):
        raise HTTPException(403, "Las acciones del repositorio no pueden leer secretos del llavero; cópiala a tus acciones")
    if action.get("external") and not confirm:
        raise HTTPException(409, "Esta acción toca servicios externos; reenvía con confirm=true")

    project_root = Path(project["path"]) if project else None
    if not project and _uses_project_var(action):
        raise HTTPException(400, "Esta acción necesita un proyecto")

    variables: dict[str, str] = {"ORCH_ROOT": str(orch_root)}
    if project:
        variables["PROJECT_ROOT"] = project["path"]
        variables["PROJECT_ID"] = project["id"]

    param_vals = _resolve_params(action, supplied_params or {})

    args: list[str] = []
    for raw_arg in action.get("args", []):
        is_pure_param = bool(PARAM_TOKEN_RE.fullmatch(raw_arg.strip()))
        val = _substitute(raw_arg, variables, param_vals)
        if is_pure_param and val == "":
            continue
        args.append(val)

    # Directorio de trabajo (con soporte para subcarpeta segura dentro del proyecto).
    if project and action.get("cwd", "project") == "project":
        base = Path(project["path"]).resolve()
        sub = check_subdir(action.get("subdir", ""))
        cwd_path = (base / sub).resolve() if sub else base
        if not cwd_path.is_relative_to(base):
            raise HTTPException(400, "La subcarpeta debe ser relativa al proyecto y sin «..»")
        if not cwd_path.is_dir():
            raise HTTPException(404, f"No existe la carpeta {cwd_path}")
        cwd = str(cwd_path)
    else:
        cwd_path = Path(orch_root)
        cwd = str(orch_root)
    argv0 = resolve_command(action["command"], cwd_path if project_root else None, project_root)
    if argv0 is None:
        raise HTTPException(400, f"No se encuentra '{action['command']}' en este equipo")

    # Variables de entorno + secretos resueltos solo en el backend.
    proc_env = os.environ.copy()
    for ek, ev in (action.get("env") or {}).items():
        if not ENV_KEY_RE.match(ek):
            raise HTTPException(400, f"Variable de entorno no válida: {ek}")
        if isinstance(ev, str) and ev.startswith("secret:"):
            skey = ev[len("secret:"):].strip()
            sval = secrets_svc.get(skey)
            if not sval:
                raise HTTPException(400, f"No se encontró el secreto «{skey}» en el llavero")
            proc_env[ek] = sval
        else:
            proc_env[ek] = _substitute(str(ev), variables, param_vals)

    t0 = time.monotonic()
    timeout_s = int(action.get("timeout", 120))
    try:
        p = subprocess.run([*argv0, *args], cwd=cwd, env=proc_env, capture_output=True, text=True, timeout=timeout_s)
        code, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        code = None
        out = (e.stdout or b"").decode(errors="ignore") if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = f"Se superó el tiempo límite de {timeout_s} s"
    except OSError as e:
        raise HTTPException(400, f"No se pudo ejecutar '{action['command']}': {e.strerror or e}")

    result: dict[str, Any] = {
        "id": action["id"],
        "source": source,
        "ok": code == 0,
        "exit_code": code,
        "duration_ms": round((time.monotonic() - t0) * 1000),
        "command": [action["command"], *args],
        "cwd": cwd,
        "stdout": out[-20000:],
        "stderr": err[-5000:],
    }
    if action.get("save_artifact") and code == 0:
        from app.modules.artifacts.service import project_prefix, upsert
        from app.modules.tasks import qa_standards as standards
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        aid_slug = slug_id(action.get("raw_id") or action["id"])
        pid = project["id"] if project else "general"
        art_name = standards.standard_artifact_name(project_prefix(pid), "doc", f"accion-{aid_slug}", "md")
        body_md = f"# {action['name']}\n\n> Generado por una acción el {stamp} UTC.\n\n```text\n{out[-20000:]}\n```\n"
        art = upsert(pid, art_name, action["name"], "documento", body_md,
                     author="acción propia", tags=["accion"])
        result["artifact"] = art["path"]
    return result


def _components(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Componentes del proyecto (raíz y subcarpetas: backend/, frontend/…) según los analizadores."""
    from app.modules.memory_graph import sync as graph_sync
    root = Path(project["path"])
    if not root.is_dir():
        return []
    try:
        comps = graph_sync.components_for(root, project.get("analyzer") or "auto")
    except OSError:
        comps = []
    out = [{"subdir": "" if c["path"] in ("", ".") else c["path"], "dir": c["dir"],
            "kinds": {c["analyzer"], *(c.get("matches") or [])}} for c in comps]
    if not any(c["subdir"] == "" for c in out):
        out.insert(0, {"subdir": "", "dir": root, "kinds": set()})
    return out


def _suffix(subdir: str) -> str:
    return f" ({subdir})" if subdir else ""


def _detect_repo_suggestions(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Scripts de package.json y targets de Makefile de la raíz y de cada componente (solo lectura), con su subcarpeta."""
    root = Path(project["path"])
    out: list[dict[str, Any]] = []
    base = {"project_id": project["id"], "needs_project": False, "cwd": "project", "params": [], "timeout": 240,
            "recommended": True}
    for comp in _components(project):
        d, sub = comp["dir"], comp["subdir"]
        tag = f"{slug_id(sub)}-" if sub else ""
        pkg = d / "package.json"
        if pkg.is_file():
            try:
                scripts = json.loads(pkg.read_text(encoding="utf-8")).get("scripts") or {}
            except (OSError, json.JSONDecodeError):
                scripts = {}
            if isinstance(scripts, dict):
                npm_ok = command_available("npm", root, sub)
                for sname, scmd in list(scripts.items())[:25]:
                    if not isinstance(sname, str) or not re.match(r"^[A-Za-z0-9:._-]+$", sname):
                        continue
                    desc = f"{(sub + '/') if sub else ''}package.json → {str(scmd)[:120]}"
                    out.append({**base, "id": f"pkg-{tag}{slug_id(sname)}", "name": f"npm-{sname}{_suffix(sub)}",
                                "name_en": f"npm-{sname}{_suffix(sub)}", "description": desc, "description_en": desc,
                                "origin": "package.json", "command": "npm", "args": ["run", sname], "subdir": sub,
                                "available": npm_ok})
        mk = d / "Makefile"
        if mk.is_file():
            try:
                lines = mk.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                lines = []
            make_ok = command_available("make", root, sub)
            seen: set[str] = set()
            for line in lines:
                m = MAKE_TARGET_RE.match(line)
                if not m:
                    continue
                tgt = m.group(1)
                if tgt in MAKE_SKIP or tgt in seen or tgt.startswith("."):
                    continue
                seen.add(tgt)
                desc = f"{(sub + '/') if sub else ''}Makefile → make {tgt}"
                out.append({**base, "id": f"make-{tag}{slug_id(tgt)}", "name": f"make-{tgt}{_suffix(sub)}",
                            "name_en": f"make-{tgt}{_suffix(sub)}", "description": desc, "description_en": desc,
                            "origin": "Makefile", "command": "make", "args": [tgt], "subdir": sub, "available": make_ok})
                if len(seen) >= 20:
                    break
    return out


def load_presets(project: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Presets del catálogo. Con proyecto, cada preset que encaja con un componente sale una vez por componente, con
    su subcarpeta (Spring en backend/, npm en frontend/…) y la disponibilidad comprobada allí."""
    raw = json.loads(PRESETS_FILE.read_text(encoding="utf-8")) if PRESETS_FILE.is_file() else {"presets": []}
    root = Path(project["path"]) if project else None
    comps = _components(project) if project else []
    raw_an = (project.get("analyzer") or "").lower() if project else ""
    det_an = (project.get("detected_analyzer") or "").lower() if project else ""
    analyzer = det_an if (not raw_an or raw_an == "auto") else raw_an

    presets: list[dict[str, Any]] = []
    for p in raw.get("presets", []):
        an = {x.lower() for x in p.get("analyzers", [])}
        base = {"params": [], "subdir": "", "external": False, "save_artifact": False, **p, "origin": "preset"}
        hits = [c for c in comps if an & c["kinds"]]
        if not hits:
            presets.append({**base, "available": command_available(p.get("command", ""), root),
                            "recommended": bool(project and "any" in an)})
            continue
        for c in hits:
            sub = c["subdir"]
            presets.append({**base, "id": f"{p['id']}-{slug_id(sub)}" if sub else p["id"],
                            "name": f"{p['name']}{_suffix(sub)}",
                            **({"name_en": f"{p['name_en']}{_suffix(sub)}"} if p.get("name_en") else {}),
                            "subdir": sub, "available": command_available(p.get("command", ""), root, sub),
                            "recommended": True})
    presets.sort(key=lambda x: (not x["recommended"], not x["available"], x["name"]))
    suggestions = _detect_repo_suggestions(project) if project else []
    return {"presets": presets, "suggestions": suggestions, "analyzer": analyzer or None}
