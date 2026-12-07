"""Arranque automático del backend al iniciar sesión (desactivado por defecto).

- macOS:   ~/Library/LaunchAgents/com.ai-orchestrator.backend.plist (launchd, RunAtLoad).
- Linux:   ~/.config/systemd/user/ai-orchestrator.service (systemctl --user enable).
- Windows: «Spec2Ship Project Assistant.cmd» en la carpeta Inicio del usuario (ejecuta start.ps1 oculto).

Activarlo no arranca un segundo backend ahora: surte efecto en el próximo inicio de sesión.
"""
import os
import platform
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape

from app.core.config import APP_ROOT, ORCH_ROOT, port

LABEL = "com.ai-orchestrator.backend"


def system() -> str:
    return platform.system()


def _home() -> Path:
    return Path(os.path.expanduser("~"))


def target() -> Path | None:
    s = system()
    if s == "Darwin":
        return _home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    if s == "Linux":
        return _home() / ".config" / "systemd" / "user" / "ai-orchestrator.service"
    if s == "Windows":
        return _startup() / "Spec2Ship Project Assistant.cmd"
    return None


def _startup() -> Path:
    appdata = os.environ.get("APPDATA") or str(_home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _legacy() -> list[Path]:
    """Lanzadores con el nombre anterior del producto (se reconocen y se retiran al activar/desactivar)."""
    if system() != "Windows":
        return []
    return [_startup() / name for name in ("AI Orchestrator.cmd", "Spec2Ship AI Assistant.cmd")]


def _uvicorn() -> Path:
    venv = APP_ROOT / "backend" / ".venv"
    return venv / ("Scripts/uvicorn.exe" if system() == "Windows" else "bin/uvicorn")


def _args() -> list[str]:
    return [str(_uvicorn()), "app.main:app", "--host", "127.0.0.1", "--port", str(port()), "--timeout-graceful-shutdown", "3"]


def render() -> str:
    s, logs = system(), ORCH_ROOT / "logs"
    path = os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")
    if s == "Darwin":
        args = "".join(f"\n    <string>{escape(a)}</string>" for a in _args())
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- Creado por Spec2Ship Project Assistant: arranca el backend al iniciar sesión. Se quita desde Ajustes › Sistema. -->
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array>{args}
  </array>
  <key>WorkingDirectory</key>
  <string>{escape(str(APP_ROOT / "backend"))}</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>ORCH_ROOT</key>
    <string>{escape(str(ORCH_ROOT))}</string>
    <key>PATH</key>
    <string>{escape(path)}</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>StandardOutPath</key>
  <string>{escape(str(logs / "backend.log"))}</string>
  <key>StandardErrorPath</key>
  <string>{escape(str(logs / "backend.log"))}</string>
</dict>
</plist>
"""
    if s == "Linux":
        cmd = " ".join(f'"{a}"' if " " in a else a for a in _args())
        return f"""# Creado por Spec2Ship Project Assistant: arranca el backend al iniciar sesión. Se quita desde Ajustes › Sistema.
[Unit]
Description=Spec2Ship Project Assistant (backend local)

[Service]
WorkingDirectory={APP_ROOT / "backend"}
Environment="ORCH_ROOT={ORCH_ROOT}"
Environment="PATH={path}"
ExecStart={cmd}
StandardOutput=append:{logs / "backend.log"}
StandardError=append:{logs / "backend.log"}

[Install]
WantedBy=default.target
"""
    if s == "Windows":
        return ("@echo off\r\nrem Creado por Spec2Ship Project Assistant: arranca el backend al iniciar sesión.\r\n"
                f'set "ORCH_ROOT={ORCH_ROOT}"\r\n'
                f'powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{APP_ROOT / "start.ps1"}"\r\n')
    raise ValueError(f"El arranque automático no está disponible en {s}")


def _run(cmd: list[str]) -> None:
    """Ejecuta launchctl/systemctl sin fallar si no está disponible (los tests lo sustituyen)."""
    try:
        subprocess.run(cmd, capture_output=True, timeout=15, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def status() -> dict:
    p = target()
    return {"supported": p is not None, "enabled": bool(p and (p.exists() or any(x.exists() for x in _legacy()))), "file": str(p) if p else None,
            "os": {"Darwin": "macOS", "Linux": "Linux", "Windows": "Windows"}.get(system(), system())}


def enable() -> dict:
    p = target()
    if not p:
        raise ValueError(f"El arranque automático no está disponible en {system()}")
    (ORCH_ROOT / "logs").mkdir(parents=True, exist_ok=True)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render(), encoding="utf-8")
    for old in _legacy():
        old.unlink(missing_ok=True)
    if system() == "Linux":
        _run(["systemctl", "--user", "daemon-reload"])
        _run(["systemctl", "--user", "enable", p.name])
    return status()


def disable() -> dict:
    p = target()
    if not p:
        raise ValueError(f"El arranque automático no está disponible en {system()}")
    if system() == "Linux":
        _run(["systemctl", "--user", "disable", p.name])
    for f in (p, *_legacy()):
        f.unlink(missing_ok=True)
    if system() == "Linux":
        _run(["systemctl", "--user", "daemon-reload"])
    return status()
