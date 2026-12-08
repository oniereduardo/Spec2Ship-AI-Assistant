"""Desinstalación limpia de Spec2Ship (`orch uninstall`, `uninstall.ps1`, `uninstall.sh`).

Retira en orden seguro:
1. Hooks/plugins de entrega automática instalados en los agentes conocidos.
2. Bloques de instrucciones de Spec2Ship en los archivos globales de agentes.
3. El MCP `spec2ship-memory-graph` de la configuración de los agentes donde se instaló.
4. Los hooks de git de la protección de commits (`pre-commit`, `commit-msg`) en los repositorios de los proyectos.
   Un hook ajeno (sin la marca de Spec2Ship) nunca se toca.
5. Arranque automático del sistema (LaunchAgent / systemd / carpeta Inicio de Windows).
6. Lo que el instalador dejó fuera de la carpeta de datos: entrada del PATH, accesos directos, tarea programada
   de reanudación, enlaces en /usr/local/bin, líneas del perfil de shell y el estado del instalador.
7. Secretos almacenados en el llavero del sistema o archivo local.
8. (Opcional, `drop_database=True`) La base `spec2ship` de PostgreSQL.
9. (Opcional, si `keep_data=False`) La carpeta de datos `ORCH_ROOT` (~/.ai-orchestrator). En Windows no se puede
   borrar mientras se ejecuta su propio Python: queda pendiente y la borra `uninstall.ps1` al terminar.

Nunca desinstala Python, Node.js, Git, PostgreSQL ni WSL.
"""
from __future__ import annotations

import importlib
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from app.core import settings
from app.core.config import ORCH_ROOT
from app.core import secrets
from app.modules.agents import profiles as agent_profiles
from app.modules.system import autostart
from app.modules.agents import hooks
from app.modules.agents import instructions

SPEC2SHIP_MCP = "spec2ship-memory-graph"
# Marcas con las que install.sh añade `export PATH=…` al perfil de shell (incluidos nombres anteriores del producto)
RC_MARKERS = ("# AI Orchestrator", "# Spec2Ship AI Orquestor", "# Spec2Ship AI Assistant", "# Spec2Ship Project Assistant")
RC_FILES = (".zshrc", ".bashrc", ".profile")
WINDOWS_TASKS = ("OrchestratorInstallResume",)
LAUNCHER_NAME = "Spec2Ship Project Assistant"


def _configured_agents() -> list[dict[str, Any]]:
    try:
        return list(settings.load().get("agents", []))
    except Exception:
        return []


def _candidate_agents() -> list[tuple[str, str]]:
    """Devuelve pares (delivery, agent_name) a revisar: agentes configurados + perfiles integrados."""
    seen: set[tuple[str, str]] = set()
    out: list[tuple[str, str]] = []
    for a in _configured_agents():
        d, n = a.get("delivery", ""), a.get("name", "")
        if d and n and (d, n) not in seen:
            seen.add((d, n))
            out.append((d, n))
    for pid, prof in agent_profiles.all_profiles().items():
        pair = (pid, prof["name"])
        if pair not in seen:
            seen.add(pair)
            out.append(pair)
    return out


# ---------------------------------------------------------------- hooks de git y MCP de los agentes

def _git_hooks() -> tuple[list[dict[str, str]], str]:
    """Hooks de la protección de commits instalados por Spec2Ship en los repositorios de los proyectos."""
    try:
        from app.modules.tasks import git_guard
        found: list[dict[str, str]] = []
        for p in git_guard._projects():
            st = git_guard._status(p)
            if not st:
                continue
            for name, hs in (("pre-commit", st), ("commit-msg", st["commit_msg"])):
                if hs["enabled"] and not hs["foreign_hook"]:
                    found.append({"project": p["id"], "name": name, "file": hs["hook"]})
        return found, ""
    except Exception as e:  # sin base de datos accesible no se conocen los proyectos
        return [], (str(e).splitlines() or [type(e).__name__])[0]


def _mcp_agents() -> list[str]:
    try:
        from app.modules.integrations import mcps_service
        _, server = mcps_service._find(SPEC2SHIP_MCP)
        return [c for c in (server.get("clients") or []) if c]
    except Exception:
        return []


# ---------------------------------------------------------------- lo que el instalador dejó fuera de ORCH_ROOT

def _state_dir(system: str, home: Path) -> Path:
    if os.environ.get("ORCH_STATE_DIR"):
        return Path(os.environ["ORCH_STATE_DIR"])
    if system == "Windows":
        return Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "orquestador"
    return home / ".local" / "state" / "orquestador"


def _windows_folder(name: str, fallback: Path) -> Path:
    """Carpeta de usuario de Windows (Escritorio, Programas), también si está redirigida a OneDrive."""
    try:
        winreg: Any = importlib.import_module("winreg")
        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            value, _ = winreg.QueryValueEx(k, name)
        return Path(os.path.expandvars(value))
    except Exception:
        return fallback


def _windows_path_entries(bin_dir: Path) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    try:
        winreg: Any = importlib.import_module("winreg")
    except ImportError:
        return found
    want = os.path.normcase(os.path.normpath(str(bin_dir)))
    locations = (("User", winreg.HKEY_CURRENT_USER, r"Environment"),
                 ("Machine", winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"))
    for scope, hive, key in locations:
        try:
            with winreg.OpenKey(hive, key) as k:
                value, _ = winreg.QueryValueEx(k, "Path")
        except OSError:
            continue
        if any(os.path.normcase(os.path.normpath(os.path.expandvars(p))) == want for p in str(value).split(";") if p):
            found.append({"kind": "path_entry", "target": str(bin_dir), "scope": scope})
    return found


def _remove_windows_path_entry(bin_dir: str, scope: str) -> bool:
    winreg: Any = importlib.import_module("winreg")
    hive, key = ((winreg.HKEY_CURRENT_USER, r"Environment") if scope == "User" else
                 (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"))
    want = os.path.normcase(os.path.normpath(bin_dir))
    with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:  # Machine: necesita administrador
        value, kind = winreg.QueryValueEx(k, "Path")
        parts = [p for p in str(value).split(";") if p and os.path.normcase(os.path.normpath(os.path.expandvars(p))) != want]
        winreg.SetValueEx(k, "Path", 0, kind, ";".join(parts))
    try:  # avisa a Explorer para que las terminales nuevas vean el PATH sin reiniciar sesión
        import ctypes
        getattr(ctypes, "windll").user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 2000, None)
    except Exception:
        pass
    return True


def _windows_task_exists(name: str) -> bool:
    try:
        return subprocess.run(["schtasks", "/Query", "/TN", name], capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _rc_lines(home: Path) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for name in RC_FILES:
        rc = home / name
        if not rc.is_file():
            continue
        try:
            text = rc.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            if "PATH" in line and any(m in line for m in RC_MARKERS):
                found.append({"kind": "rc_line", "target": str(rc), "line": line, "label": "línea del PATH en el perfil de shell"})
    return found


def _remove_rc_line(rc: str, line: str) -> bool:
    p = Path(rc)
    lines = p.read_text(encoding="utf-8", errors="replace").split("\n")
    out: list[str] = []
    for i, ln in enumerate(lines):
        if ln == line:
            if out and out[-1] == "":  # install.sh la añadió precedida de una línea en blanco
                out.pop()
            continue
        out.append(ln)
    p.write_text("\n".join(out), encoding="utf-8")
    return True


def os_items(*, system: str | None = None, home: Path | None = None, root: Path | None = None) -> list[dict[str, str]]:
    """Lo que la instalación dejó fuera de la carpeta de datos, según el sistema."""
    system = system or platform.system()
    home = home or Path.home()
    root = root or ORCH_ROOT
    items: list[dict[str, str]] = []
    state = _state_dir(system, home)
    if state.exists():
        items.append({"kind": "dir", "target": str(state), "label": "estado del instalador"})
    if system == "Windows":
        desktop = _windows_folder("Desktop", home / "Desktop")
        programs = _windows_folder("Programs", home / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs")
        for f, label in ((desktop / f"{LAUNCHER_NAME}.lnk", "acceso directo del Escritorio"),
                         (programs / LAUNCHER_NAME, "carpeta del menú Inicio")):
            if f.exists():
                items.append({"kind": "dir" if f.is_dir() else "file", "target": str(f), "label": label})
        items += _windows_path_entries(root / "bin")
        items += [{"kind": "task", "target": t, "label": "tarea programada"} for t in WINDOWS_TASKS if _windows_task_exists(t)]
        return items
    if system == "Darwin":
        app = home / "Applications" / f"{LAUNCHER_NAME}.app"
        if app.exists():
            items.append({"kind": "dir", "target": str(app), "label": "aplicación"})
    else:
        desk = home / ".local" / "share" / "applications" / "spec2ship.desktop"
        if desk.exists():
            items.append({"kind": "file", "target": str(desk), "label": "lanzador del escritorio"})
    for cmd in ("org", "orch"):
        link = Path("/usr/local/bin") / cmd
        try:
            if link.is_symlink() and Path(os.readlink(link)).resolve().is_relative_to(root.resolve()):
                items.append({"kind": "symlink", "target": str(link), "label": f"comando global {cmd}"})
        except OSError:
            pass
    items += _rc_lines(home)
    return items


def _remove_os_item(item: dict[str, str]) -> bool:
    kind, target = item["kind"], item["target"]
    if kind == "dir":
        shutil.rmtree(target)
    elif kind in ("file", "symlink"):
        os.remove(target)
    elif kind == "rc_line":
        return _remove_rc_line(target, item["line"])
    elif kind == "path_entry":
        return _remove_windows_path_entry(target, item["scope"])
    elif kind == "task":
        return subprocess.run(["schtasks", "/Delete", "/TN", target, "/F"], capture_output=True, timeout=15).returncode == 0
    return True


# ---------------------------------------------------------------- base de datos PostgreSQL

def database_url() -> str:
    """URL de PostgreSQL en uso, o "" con SQLite."""
    url = os.environ.get("ORCH_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
    return url if url.startswith("postgresql") else ""


def drop_postgres_database(url: str) -> str:
    """Borra la base de la URL conectándose a la base de mantenimiento `postgres`. Devuelve el nombre borrado."""
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo
    from sqlalchemy.engine import make_url
    u = make_url(url)
    name = u.database or "spec2ship"
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise ValueError(f"Nombre de base no válido: {name}")
    parts = {"host": u.host, "port": str(u.port) if u.port else None, "user": u.username, "password": u.password}
    conninfo = make_conninfo("", dbname="postgres", connect_timeout="5", **{k: v for k, v in parts.items() if v})
    with psycopg.connect(conninfo, autocommit=True) as conn:  # WITH (FORCE) cierra las conexiones que queden abiertas
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
    return name


# ---------------------------------------------------------------- plan y ejecución

def _root_in_use() -> bool:
    """Windows no deja borrar el Python del venv mientras se ejecuta: la carpeta la borra uninstall.ps1 después."""
    try:
        return platform.system() == "Windows" and Path(sys.executable).resolve().is_relative_to(ORCH_ROOT.resolve())
    except (OSError, ValueError):
        return False


def _schedule_root_removal() -> None:
    """Borra ORCH_ROOT desde un proceso aparte cuando este Python haya terminado (Windows bloquea su propio .exe)."""
    tmp = os.environ.get("TEMP") or str(Path.home())
    # Reintenta durante unos 30 s: un archivo que aún tiene abierto un proceso que termina impide el primer rmdir
    cmd = (f'for /l %i in (1,1,15) do @(ping -n 3 127.0.0.1 >nul & '
           f'if exist "{ORCH_ROOT}" rmdir /s /q "{ORCH_ROOT}" 2>nul)')
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(["cmd.exe", "/c", cmd], cwd=tmp, creationflags=flags, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def plan_uninstall(*, keep_data: bool = False, drop_database: bool = False) -> dict[str, Any]:
    """Devuelve todo lo que `run_uninstall` retiraría, sin modificar nada."""
    hook_actions: list[dict[str, Any]] = []
    inst_actions: list[dict[str, Any]] = []

    for delivery, agent_name in _candidate_agents():
        try:
            hp = hooks.plan(delivery, agent_name, install=False)
            if hp["changes"]:
                hook_actions.append({"delivery": delivery, "agent": agent_name, "file": hp["file"]})
        except (ValueError, OSError):
            pass
        try:
            if instructions.status(delivery, agent_name) in ("installed", "outdated"):
                ip = instructions.plan(delivery, agent_name, install=False)
                if ip["changes"]:
                    inst_actions.append({"delivery": delivery, "agent": agent_name, "file": ip["file"]})
        except (ValueError, OSError):
            pass

    git_hooks, git_hooks_error = _git_hooks()
    auto = autostart.status()
    secret_keys = [k for k in sorted(settings.SECRET_KEYS) if secrets.get(k)]
    url = database_url()
    return {
        "hooks": hook_actions,
        "instructions": inst_actions,
        "mcp_agents": _mcp_agents(),
        "git_hooks": git_hooks,
        "git_hooks_error": git_hooks_error,
        "autostart": bool(auto.get("enabled")),
        "os_items": os_items(),
        "secrets": secret_keys,
        "database": "postgresql" if url else "sqlite",
        "drop_database": bool(drop_database and url),
        "remove_root": (not keep_data) and ORCH_ROOT.exists(),
        "root": str(ORCH_ROOT),
    }


def run_uninstall(*, dry_run: bool = False, keep_data: bool = False, drop_database: bool = False) -> dict[str, Any]:
    """Ejecuta (o simula si `dry_run=True`) la desinstalación completa de Spec2Ship."""
    summary = plan_uninstall(keep_data=keep_data, drop_database=drop_database)
    if dry_run:
        return {"dry_run": True, **summary, "applied": False}

    errors: list[str] = []
    removed_hooks: list[str] = []
    for item in summary["hooks"]:
        try:
            hooks.apply(item["delivery"], item["agent"], install=False)
            removed_hooks.append(item["file"])
        except (ValueError, OSError):
            pass

    removed_instructions: list[str] = []
    for item in summary["instructions"]:
        try:
            instructions.apply(item["delivery"], item["agent"], install=False)
            removed_instructions.append(item["file"])
        except (ValueError, OSError):
            pass

    removed_mcp: list[str] = []
    if summary["mcp_agents"]:
        from app.modules.integrations import mcps_service
        for agent in summary["mcp_agents"]:
            try:
                if mcps_service.uninstall_mcp_from_agent(SPEC2SHIP_MCP, agent).get("removed"):
                    removed_mcp.append(agent)
            except Exception as e:
                errors.append(f"MCP de {agent}: {e}")

    removed_git_hooks: list[str] = []
    for item in summary["git_hooks"]:
        f = Path(item["file"])
        try:  # se vuelve a comprobar la marca justo antes de borrar: un hook ajeno nunca se toca
            if f.is_file() and "spec2ship-git-guard" in f.read_text(encoding="utf-8", errors="replace"):
                f.unlink()
                removed_git_hooks.append(item["file"])
        except OSError as e:
            errors.append(f"{f}: {e}")
    if summary["git_hooks"] or summary["git_hooks_error"] == "":
        try:
            settings.update({"git_guard": False})
        except Exception:
            pass

    autostart_removed = False
    if summary["autostart"]:
        try:
            autostart.disable()
            autostart_removed = True
        except Exception:
            pass

    removed_os: list[str] = []
    for item in summary["os_items"]:
        try:
            if _remove_os_item(item):
                removed_os.append(item["target"] if item["kind"] != "path_entry" else f"PATH ({item['scope']})")
        except Exception as e:
            errors.append(f"{item['target']}: {e}")

    cleared_secrets: list[str] = []
    for key in summary["secrets"]:
        try:
            secrets.put(key, "")
            cleared_secrets.append(key)
        except Exception:
            pass

    database_dropped = ""
    if summary["drop_database"]:
        try:
            database_dropped = drop_postgres_database(database_url())
        except Exception as e:
            errors.append(f"base de datos: {e}")

    root_removed = False
    root_pending = False
    if summary["remove_root"] and ORCH_ROOT.exists():
        if _root_in_use():
            # S2S-121: uninstall.ps1 la borra él mismo al terminar este proceso y comprueba que no quede nada
            if os.environ.get("ORCH_UNINSTALL_ROOT_BY_CALLER") == "1":
                root_pending = True
            else:
                try:
                    _schedule_root_removal()
                    root_pending = True
                except OSError as e:
                    errors.append(f"No se pudo programar el borrado de {ORCH_ROOT}: {e}")
        else:
            shutil.rmtree(ORCH_ROOT, ignore_errors=True)
            root_removed = not ORCH_ROOT.exists()

    return {
        "dry_run": False,
        "applied": True,
        "removed_hooks": removed_hooks,
        "removed_instructions": removed_instructions,
        "removed_mcp": removed_mcp,
        "removed_git_hooks": removed_git_hooks,
        "autostart_removed": autostart_removed,
        "removed_os_items": removed_os,
        "cleared_secrets": cleared_secrets,
        "database_dropped": database_dropped,
        "root_removed": root_removed,
        "root_pending": root_pending,
        "root": str(ORCH_ROOT),
        "errors": errors,
    }
