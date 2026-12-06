"""Capa de repositorio del dominio `memory_graph`: encapsula el acceso a BD vía SQLAlchemy 2."""
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from sqlalchemy.orm import Session

from app.db import SAConnection, get_conn, now, row, rows, sa_session


@contextmanager
def session() -> Generator[SAConnection, None, None]:
    """Abre una unidad de trabajo transaccional sobre SQLAlchemy 2 (PostgreSQL 16)."""
    with get_conn() as conn:
        yield conn


@contextmanager
def orm_session() -> Generator[Session, None, None]:
    """Abre una SQLAlchemy 2 ORM Session (frontera lista para futura AsyncSession)."""
    with sa_session() as s:
        yield s


def fetch_one(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with get_conn() as conn:
        return row(conn.execute(sql, params).fetchone())


def fetch_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with get_conn() as conn:
        return rows(conn.execute(sql, params).fetchall())


def execute(sql: str, params: tuple[Any, ...] = ()) -> int:
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        return cur.rowcount


__all__ = ["session", "orm_session", "fetch_one", "fetch_all", "execute", "now", "row", "rows"]
