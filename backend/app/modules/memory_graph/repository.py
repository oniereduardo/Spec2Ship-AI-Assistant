"""Capa de repositorio del dominio `memory_graph`: encapsula el acceso a BD."""
from collections.abc import Generator
from contextlib import contextmanager
import sqlite3
from typing import Any

from app.db import get_conn, now, row, rows


@contextmanager
def session() -> Generator[sqlite3.Connection, None, None]:
    """Abre una unidad de trabajo transaccional sobre la BD."""
    with get_conn() as conn:
        yield conn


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


__all__ = ["session", "fetch_one", "fetch_all", "execute", "now", "row", "rows"]
