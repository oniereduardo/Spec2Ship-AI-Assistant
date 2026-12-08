"""S2S-117: pasar Spec2Ship de SQLite a PostgreSQL desde el panel (Ajustes › Sistema › Base de datos).

El arranque (start.sh / start.ps1 → app.db.autoselect) ya copia los datos solo cuando hay credenciales. Este módulo
cubre lo que no puede ser automático:
- Guardar la contraseña de «postgres» que escribe el usuario (se valida antes y nunca se devuelve ni se registra).
- En Windows, restablecerla con el instalador elevado: el usuario solo acepta el aviso de UAC.
Ambos terminan reiniciando Spec2Ship con scripts/switch_database.(ps1|sh), con el mismo patrón que la actualización.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from typing import Any

from app.core.config import APP_ROOT, DB_PATH, ORCH_ROOT
from app.core import events
from app.db import autoselect


def _is_windows() -> bool:
    return sys.platform == "win32"


def _postgres_installed() -> bool:
    """Hay un PostgreSQL local que el instalador puede restablecer (Windows: su servicio o su carpeta bin)."""
    if not _is_windows():
        return False
    if shutil.which("psql") or shutil.which("pg_ctl"):
        return True
    base = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "PostgreSQL")
    return os.path.isdir(base)


def status() -> dict[str, Any]:
    from app.db import is_postgresql
    state = autoselect.read_state(ORCH_ROOT)
    engine = "postgresql" if is_postgresql() else "sqlite"
    return {
        "engine": engine,
        "state": {k: v for k, v in state.items() if k != "url"},
        "switch": autoselect.read_switch(ORCH_ROOT),
        "sqlite_path": str(DB_PATH),
        "platform": "windows" if _is_windows() else sys.platform,
        "can_reset": _postgres_installed() and engine == "sqlite",
        "pid": os.getpid(),
    }


def _launch(reset: bool) -> None:
    if _is_windows():
        cmd = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(APP_ROOT / "scripts" / "switch_database.ps1"),
            "-AppRoot", str(APP_ROOT), "-OrchRoot", str(ORCH_ROOT), "-OldPid", str(os.getpid()),
        ]
        if reset:
            cmd.append("-ResetPostgres")
    else:
        cmd = ["bash", str(APP_ROOT / "scripts" / "switch_database.sh"), str(APP_ROOT), str(ORCH_ROOT), str(os.getpid())]
    log_dir = ORCH_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_fh = open(log_dir / "db_switch.log", "a", encoding="utf-8")
    subprocess.Popen(cmd, cwd=str(APP_ROOT), stdout=log_fh, stderr=subprocess.STDOUT, start_new_session=True)


def _require_sqlite() -> None:
    from app.db import is_postgresql
    if is_postgresql():
        raise ValueError("Spec2Ship ya usa PostgreSQL")
    if autoselect.read_switch(ORCH_ROOT).get("status") in ("waiting-admin", "restarting"):
        raise ValueError("Ya hay un cambio de base de datos en curso")


def save_password_and_restart(password: str, user: str = "postgres") -> dict[str, Any]:
    """Valida la contraseña contra localhost:5432, la guarda en pgpass y reinicia para que el arranque copie los datos."""
    _require_sqlite()
    if not password:
        raise ValueError("Escribe la contraseña de PostgreSQL")
    url = autoselect.with_user(autoselect.DEFAULT_PG_URL, user)
    why = autoselect.check_login(url, password)
    if why == "auth":
        raise ValueError(f"PostgreSQL rechaza la contraseña de «{user}»")
    if why == "role":
        raise ValueError(f"El usuario «{user}» no existe en PostgreSQL")
    if why == "no-server":
        raise ValueError("PostgreSQL no responde en localhost:5432: comprueba que su servicio está arrancado")
    if why:
        raise ValueError("No se pudo entrar en PostgreSQL")
    autoselect.save_credentials(user, password)
    autoselect.write_switch(ORCH_ROOT, "restarting", "Reiniciando Spec2Ship para pasar a PostgreSQL…")
    events.publish("database.switch", {"status": "restarting"})
    _launch(reset=False)
    return status()


def reset_and_restart() -> dict[str, Any]:
    """Windows: restablece la contraseña con el instalador elevado (UAC) y reinicia."""
    _require_sqlite()
    if not _is_windows():
        raise ValueError("Restablecer la contraseña desde el panel solo está disponible en Windows")
    if not _postgres_installed():
        raise ValueError("No se encuentra PostgreSQL en este equipo")
    autoselect.write_switch(ORCH_ROOT, "waiting-admin",
                            "Acepta el aviso de Windows (UAC) para restablecer la contraseña de PostgreSQL…")
    events.publish("database.switch", {"status": "waiting-admin"})
    _launch(reset=True)
    return status()


def retry() -> dict[str, Any]:
    """Reinicia Spec2Ship para volver a intentar el paso a PostgreSQL (p. ej. tras arrancar el servicio)."""
    _require_sqlite()
    autoselect.write_switch(ORCH_ROOT, "restarting", "Reiniciando Spec2Ship para pasar a PostgreSQL…")
    events.publish("database.switch", {"status": "restarting"})
    _launch(reset=False)
    return status()


def notify_startup() -> None:
    """Un aviso por cada cambio de situación: datos copiados, o PostgreSQL presente pero inaccesible."""
    from app.modules.system import notifications
    state = autoselect.read_state(ORCH_ROOT)
    if not state:
        return
    migrated = state.get("migrated") or {}
    reason = state.get("reason") or ""
    key = f"{state.get('engine')}:{reason}:{migrated.get('at', '')}"
    if state.get("notified") == key:
        return
    if migrated and state.get("engine") == "postgresql" and migrated.get("at"):
        notifications.create(
            "Datos copiados a PostgreSQL",
            f"Spec2Ship pasó a PostgreSQL con {migrated.get('projects', 0)} proyectos y {migrated.get('tasks', 0)} "
            f"tareas. SQLite queda como copia en {migrated.get('sqlite_path', '')}.",
            kind="system", level="success", link="settings:system",
        )
    elif reason in ("auth", "role", "no-db", "migration-failed"):
        notifications.create(
            "Spec2Ship sigue con SQLite",
            f"PostgreSQL está instalado, pero {state.get('message', '')}. Resuélvelo en Ajustes › Sistema › Base de datos.",
            kind="system", level="warn", link="settings:system",
        )
    state["notified"] = key
    autoselect.write_state(ORCH_ROOT, state)
