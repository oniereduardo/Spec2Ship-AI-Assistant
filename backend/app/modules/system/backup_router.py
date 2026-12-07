"""Copias de seguridad locales de orchestrator.db (SQLite backup API) y config.json (600)."""
import os
import re
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter

from app.core.config import DB_PATH, ORCH_ROOT
from app.db import active_database_url, is_postgresql
from app.core.events import publish
from app.core.settings import CONFIG_FILE

router = APIRouter(prefix="/api/backup", tags=["backup"])
MAX_BACKUPS = 14
STAMP_RE = re.compile(r"^(\d{8})-(\d{6})(?:-\d+)*$")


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

    # Respaldo de base de datos: pg_dump en PostgreSQL 16 o copia atómica sqlite3 en rollback
    if is_postgresql():
        pg_url = active_database_url().replace("postgresql+psycopg://", "postgresql://")
        pg_dump_bin = shutil.which("pg_dump")
        if pg_dump_bin:
            dst_sql = dest / "orchestrator.pg.sql"
            proc = subprocess.run(
                [pg_dump_bin, "--no-owner", "--no-privileges", "--file", str(dst_sql), pg_url],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if proc.returncode == 0 and dst_sql.exists():
                try:
                    os.chmod(dst_sql, 0o600)
                except OSError:
                    pass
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
    return create_backup()


@router.get("")
def list_backups():
    items = [_describe(d) for d in _list_dirs()]
    return {"retention": MAX_BACKUPS, "dir": str(_backups_dir()), "backups": items}


@router.post("", status_code=201)
def run_backup():
    res = create_backup()
    publish("backup.created", {"name": res["name"], "created_at": res["created_at"], "size": res["size"]})
    return res
