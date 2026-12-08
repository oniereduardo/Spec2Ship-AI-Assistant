"""S2S-117: el arranque pasa solo de SQLite a PostgreSQL. Contra una base PostgreSQL temporal propia (nunca `spec2ship`).

CA-01: crea la base y copia los datos sin intervención. CA-02: una base existente pero vacía recibe los datos antes de
usarse. CA-03: si la copia falla, sigue en SQLite con el motivo. CA-06: si PostgreSQL ya tiene proyectos, no copia nada.
"""
from __future__ import annotations

import sqlite3
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

from app.db import active_database_url, get_engine, is_postgresql
from app.db import autoselect
from app.db.schema import SCHEMA

pytestmark = pytest.mark.skipif(not is_postgresql(), reason="Requiere PostgreSQL 16 activo (ORCH_DATABASE_URL)")

TS = "2026-12-08T12:00:00+00:00"


def _sqlite(path: Path, *, projects: int = 1, tasks: int = 2, orphan: bool = False) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    for i in range(projects):
        conn.execute("INSERT INTO projects(id,name,path,description,stack,color,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                     (f"p{i}", f"Proyecto {i}", f"/tmp/p{i}", "", "", "", TS, TS))
    for i in range(tasks):
        conn.execute("INSERT INTO tasks(id,project_id,code,title,status,priority,task_type,tags,files,created_at,updated_at) "
                     "VALUES(?,?,?,?,'pending','medium','feature','[]','[]',?,?)",
                     (i + 1, "p0", f"P-{i + 1:03d}", f"Tarea {i + 1}", TS, TS))
    if orphan:  # tarea de un proyecto que no existe: la migración la rechaza (integridad referencial)
        conn.commit()  # el PRAGMA no surte efecto dentro de una transacción abierta
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("INSERT INTO tasks(id,project_id,code,title,status,priority,task_type,tags,files,created_at,updated_at) "
                     "VALUES(99,'fantasma','X-099','Huérfana','pending','medium','feature','[]','[]',?,?)", (TS, TS))
    conn.commit()
    conn.close()


@pytest.fixture()
def pg_url():
    """URL a una base temporal que aún NO existe: decide() debe crearla."""
    base = active_database_url()
    name = f"s2s117_{uuid.uuid4().hex[:8]}"
    url = base.rsplit("/", 1)[0] + f"/{name}"
    yield url
    get_engine(url).dispose()
    admin = get_engine(base.rsplit("/", 1)[0] + "/postgres")
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


@pytest.fixture(autouse=True)
def _no_forced_sqlite(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("ORCH_USE_SQLITE", raising=False)


def _count(url: str, table: str) -> int:
    with get_engine(url).connect() as c:
        return int(c.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() or 0)


def test_creates_database_and_copies_data_once(tmp_path: Path, pg_url: str) -> None:
    """CA-01 + idempotencia: el segundo arranque no vuelve a copiar y conserva el resumen de la copia."""
    src = tmp_path / "orchestrator.db"
    _sqlite(src, projects=2, tasks=3)
    before = src.read_bytes()

    res = autoselect.decide(src, orch_root=tmp_path, pg_url=pg_url)
    assert res["engine"] == "postgresql", res
    assert res["url"].endswith(pg_url.rsplit("/", 1)[1])
    assert res["migrated"]["projects"] == 2 and res["migrated"]["tasks"] == 3
    assert _count(pg_url, "projects") == 2 and _count(pg_url, "tasks") == 3
    assert src.read_bytes() == before  # SQLite queda intacto como copia

    again = autoselect.decide(src, orch_root=tmp_path, pg_url=pg_url)
    assert again["engine"] == "postgresql"
    assert again["migrated"] == res["migrated"]
    assert _count(pg_url, "projects") == 2 and _count(pg_url, "tasks") == 3


def test_existing_empty_database_gets_the_data(tmp_path: Path, pg_url: str) -> None:
    """CA-02: la base existe (vacía) — antes start.sh/start.ps1 la usaban sin copiar nada."""
    admin = get_engine(pg_url.rsplit("/", 1)[0] + "/postgres")
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text(f'CREATE DATABASE "{pg_url.rsplit("/", 1)[1]}"'))
    src = tmp_path / "orchestrator.db"
    _sqlite(src, projects=1, tasks=2)
    res = autoselect.decide(src, orch_root=tmp_path, pg_url=pg_url)
    assert res["engine"] == "postgresql" and res["migrated"]["tasks"] == 2
    assert _count(pg_url, "tasks") == 2


def test_failed_copy_stays_on_sqlite(tmp_path: Path, pg_url: str) -> None:
    """CA-03: datos que la migración rechaza → SQLite, con motivo y detalle; PostgreSQL sigue sin proyectos."""
    src = tmp_path / "orchestrator.db"
    _sqlite(src, projects=1, tasks=1, orphan=True)
    res = autoselect.decide(src, orch_root=tmp_path, pg_url=pg_url)
    assert res["engine"] == "sqlite" and res["reason"] == "migration-failed"
    assert res["detail"]
    assert autoselect.read_state(tmp_path)["reason"] == "migration-failed"


def test_postgres_with_data_is_never_overwritten(tmp_path: Path, pg_url: str) -> None:
    """CA-06: PostgreSQL ya tiene proyectos → se usa tal cual; nada se copia ni se borra."""
    first = tmp_path / "primero.db"
    _sqlite(first, projects=1, tasks=1)
    assert autoselect.decide(first, orch_root=tmp_path, pg_url=pg_url)["engine"] == "postgresql"

    other = tmp_path / "otro.db"
    _sqlite(other, projects=3, tasks=5)
    (tmp_path / autoselect.STATE_NAME).unlink()
    res = autoselect.decide(other, orch_root=tmp_path, pg_url=pg_url)
    assert res["engine"] == "postgresql" and res["migrated"] is None
    assert _count(pg_url, "projects") == 1 and _count(pg_url, "tasks") == 1


def test_no_migrate_flag_reports_pending(tmp_path: Path, pg_url: str) -> None:
    src = tmp_path / "orchestrator.db"
    _sqlite(src)
    res = autoselect.decide(src, orch_root=tmp_path, pg_url=pg_url, migrate=False)
    assert res["engine"] == "sqlite" and res["reason"] == "pending-migration"


def test_empty_sqlite_goes_straight_to_postgres(tmp_path: Path, pg_url: str) -> None:
    res = autoselect.decide(tmp_path / "no-existe.db", orch_root=tmp_path, pg_url=pg_url)
    assert res["engine"] == "postgresql" and res["migrated"] is None
