"""Copias de seguridad locales de orchestrator.db (SQLite backup API) y config.json (600)."""
import logging
import os
import re
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.core.config import DB_PATH, ORCH_ROOT
from app.db import active_database_url, is_postgresql
from app.core.events import publish
from app.core.settings import CONFIG_FILE

router = APIRouter(prefix="/api/backup", tags=["backup"])
MAX_BACKUPS = 14
STAMP_RE = re.compile(r"^(\d{8})-(\d{6})(?:-\d+)*$")
log = logging.getLogger("spec2ship.backup")
PG_DUMP_MISSING = ("No se pudo copiar PostgreSQL: falta pg_dump (instala las herramientas cliente de PostgreSQL 16 "
                   "o añade su carpeta bin al PATH)")


class BackupError(RuntimeError):
    """La copia no incluye la base de datos: no se guarda, para que no desplace a las buenas en la retención."""


def _pg_dump(dst: Path) -> None:
    """Vuelca PostgreSQL con pg_dump. La contraseña va por PGPASSWORD, no en los argumentos (visibles con `ps`)."""
    from sqlalchemy.engine import make_url

    pg_dump_bin = shutil.which("pg_dump")
    if not pg_dump_bin:
        raise BackupError(PG_DUMP_MISSING)
    url = make_url(active_database_url())
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = str(url.password)
    # URL.set(password=None) no borra la contraseña (None = «sin cambios»): se usa _replace de la namedtuple
    dsn = url.set(drivername="postgresql")._replace(password=None).render_as_string(hide_password=False)
    try:
        proc = subprocess.run(
            [pg_dump_bin, "--no-owner", "--no-privileges", "--file", str(dst), dsn],
            capture_output=True, text=True, timeout=120, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BackupError(f"No se pudo copiar PostgreSQL con pg_dump: {exc}") from exc
    if proc.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
        detail = (proc.stderr or "").strip().splitlines()[:1] or [f"código {proc.returncode}"]
        raise BackupError(f"No se pudo copiar PostgreSQL con pg_dump: {detail[0]}")
    try:
        os.chmod(dst, 0o600)
    except OSError:
        pass


def _backups_dir() -> Path:
    d = ORCH_ROOT / "backups"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _list_dirs() -> list[Path]:
    d = _backups_dir()
    dirs = [p for p in d.iterdir() if p.is_dir() and STAMP_RE.match(p.name)]
    dirs.sort(key=lambda p: p.name, reverse=True)
    return dirs


def _describe(d: Path) -> dict:
    db_file = d / "orchestrator.db"
    pg_file = d / "orchestrator.pg.sql"
    cfg_file = d / "config.json"
    size = sum(f.stat().st_size for f in (db_file, pg_file, cfg_file) if f.is_file())
    st = d.stat()
    m = STAMP_RE.match(d.name)
    if m:
        created = datetime.strptime(f"{m.group(1)}{m.group(2)}", "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc).isoformat(timespec="seconds")
    else:
        created = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds")
    return {
        "name": d.name,
        "created_at": created,
        "size": size,
        "has_db": db_file.is_file() or pg_file.is_file(),
        "has_config": cfg_file.is_file(),
        "engine": "postgresql" if pg_file.is_file() else "sqlite",
    }


def create_backup(max_keep: int = MAX_BACKUPS) -> dict:
    """Crea una copia consistente de orchestrator.db y config.json, y conserva las `max_keep` últimas."""
    root = _backups_dir()
    base = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    dest = root / base
    seq = 1
    while dest.exists():
        dest = root / f"{base}-{seq:02d}"
        seq += 1
    dest.mkdir(parents=True, exist_ok=False)
    try:
        os.chmod(dest, 0o700)
    except OSError:
        pass

    # Respaldo de base de datos: pg_dump en PostgreSQL 16 o copia atómica sqlite3 en rollback.
    # Si la base no se puede copiar, no se guarda una copia solo con config.json (S2S-081).
    if is_postgresql():
        try:
            _pg_dump(dest / "orchestrator.pg.sql")
        except BackupError:
            shutil.rmtree(dest, ignore_errors=True)
            raise
    elif DB_PATH.exists():
        src = sqlite3.connect(DB_PATH, timeout=10)
        dst_path = dest / "orchestrator.db"
        dst = sqlite3.connect(dst_path, timeout=10)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        try:
            os.chmod(dst_path, 0o600)
        except OSError:
            pass

    if CONFIG_FILE.exists():
        dst_cfg = dest / "config.json"
        shutil.copy2(CONFIG_FILE, dst_cfg)
        try:
            os.chmod(dst_cfg, 0o600)
        except OSError:
            pass

    pruned = 0
    for old in _list_dirs()[max_keep:]:
        shutil.rmtree(old, ignore_errors=True)
        pruned += 1

    info = _describe(dest)
    return {**info, "total": len(_list_dirs()), "pruned": pruned, "retention": max_keep}


def maybe_daily_backup() -> dict | None:
    """Ejecuta una copia automática al arrancar si aún no existe ninguna hoy (UTC)."""
    today = datetime.now(timezone.utc).strftime("%Y%m%d-")
    if any(p.name.startswith(today) for p in _list_dirs()):
        return None
    try:
        return create_backup()
    except BackupError as exc:  # el arranque no se bloquea: se avisa en el log y se reintenta al próximo arranque
        log.warning("Copia diaria omitida: %s", exc)
        return None


@router.get("")
def list_backups():
    items = [_describe(d) for d in _list_dirs()]
    return {"retention": MAX_BACKUPS, "dir": str(_backups_dir()), "backups": items}


@router.post("", status_code=201)
def run_backup():
    try:
        res = create_backup()
    except BackupError as exc:
        raise HTTPException(500, str(exc)) from exc
    publish("backup.created", {"name": res["name"], "created_at": res["created_at"], "size": res["size"]})
    return res
