"""Desinstalación limpia de Spec2Ship (`orch uninstall`).

Retira en orden seguro:
1. Hooks/plugins de entrega automática instalados en los agentes conocidos.
2. Bloques de instrucciones de Spec2Ship en los archivos globales de agentes.
3. Arranque automático del sistema (LaunchAgent / systemd / Task Scheduler).
4. Secretos almacenados en el llavero del sistema o archivo local.
5. (Opcional, si `keep_data=False`) La carpeta de datos `ORCH_ROOT` (~/.ai-orchestrator).
"""
from __future__ import annotations

import shutil
from typing import Any

from app.core import settings
from app.core.config import ORCH_ROOT
from app.core import secrets
from app.modules.agents import profiles as agent_profiles
from app.modules.system import autostart
from app.modules.agents import hooks
from app.modules.agents import instructions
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


def plan_uninstall(*, keep_data: bool = False) -> dict[str, Any]:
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

    auto = autostart.status()
    secret_keys = [k for k in sorted(settings.SECRET_KEYS) if secrets.get(k)]
    return {
        "hooks": hook_actions,
        "instructions": inst_actions,
        "autostart": bool(auto.get("enabled")),
        "secrets": secret_keys,
        "remove_root": (not keep_data) and ORCH_ROOT.exists(),
        "root": str(ORCH_ROOT),
    }


def run_uninstall(*, dry_run: bool = False, keep_data: bool = False) -> dict[str, Any]:
    """Ejecuta (o simula si `dry_run=True`) la desinstalación completa de Spec2Ship."""
    summary = plan_uninstall(keep_data=keep_data)
    if dry_run:
        return {"dry_run": True, **summary, "applied": False}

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

    autostart_removed = False
    if summary["autostart"]:
        try:
            autostart.disable()
            autostart_removed = True
        except Exception:
            pass

    cleared_secrets: list[str] = []
    for key in summary["secrets"]:
        try:
            secrets.put(key, "")
            cleared_secrets.append(key)
        except Exception:
            pass

    root_removed = False
    if summary["remove_root"] and ORCH_ROOT.exists():
        shutil.rmtree(ORCH_ROOT, ignore_errors=True)
        root_removed = not ORCH_ROOT.exists()

    return {
        "dry_run": False,
        "applied": True,
        "removed_hooks": removed_hooks,
        "removed_instructions": removed_instructions,
        "autostart_removed": autostart_removed,
        "cleared_secrets": cleared_secrets,
        "root_removed": root_removed,
        "root": str(ORCH_ROOT),
    }
