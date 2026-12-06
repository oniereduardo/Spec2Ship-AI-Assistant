"""Gestión de sesiones SQLite (WAL) e inicialización del esquema."""
import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager

from ..core import config as _config
from .helpers import now
from .schema import MIGRATIONS, SCHEMA

# Referencias actualizables (también usadas por tests vía monkeypatch)
DB_PATH = _config.DB_PATH
PROJECTS_DIR = _config.PROJECTS_DIR


def connect() -> sqlite3.Connection:
    db_path = DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def get_conn() -> Generator[sqlite3.Connection, None, None]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        for stmt in MIGRATIONS:
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError as e:  # columna ya existente
                if "duplicate column" not in str(e):
                    raise
    seed_projects()


def seed_projects() -> None:
    """Registra en la BD los proyectos descritos en projects/<slug>/project.json."""
    with get_conn() as conn:
        for meta_file in sorted(PROJECTS_DIR.glob("*/project.json")):
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            exists = conn.execute(
                "SELECT 1 FROM projects WHERE id=? OR path=?",
                (meta["id"], meta["path"]),
            ).fetchone()
            if not exists:
                ts = now()
                conn.execute(
                    "INSERT INTO projects(id,name,path,description,stack,color,created_at,updated_at)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    (
                        meta["id"],
                        meta["name"],
                        meta["path"],
                        meta.get("description", ""),
                        meta.get("stack", "flutter"),
                        meta.get("color", ""),
                        ts,
                        ts,
                    ),
                )
