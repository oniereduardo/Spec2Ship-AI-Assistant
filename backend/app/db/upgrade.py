"""Mejora aditiva del esquema al arrancar (S2S-107).

`Base.metadata.create_all` crea las tablas que faltan, pero no añade columnas nuevas a tablas que ya existen. Aquí se
añaden (siempre de forma aditiva e idempotente, en SQLite y PostgreSQL) y se rellenan los datos de las que lo necesitan.
Lo usan `init_db` al arrancar y las migraciones de Alembic `0002_task_complexity` y `0003_task_required_role`.
"""
from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from .models import Base

# Rango de horas por complejidad (GLOBAL_TASK_CLASSIFICATION_STANDARD): límite superior de cada nivel
COMPLEXITY_HOURS: dict[str, tuple[float, float]] = {
    "low": (0.0, 2.0),
    "medium": (2.0, 6.0),
    "high": (6.0, 16.0),
    "critical": (16.0, 40.0),
}

_LEVELS = ["low", "medium", "high", "critical"]


def _backfill_complexity(conn: Connection) -> None:
    """Relleno al añadir la columna: la complejidad sale de las horas (o de la prioridad si no las hay). En las tareas
    abiertas se ajusta para que ninguna cambie de golpe su necesidad de aprobación, que antes dependía de la prioridad:
    prioridad alta o crítica → al menos `high`; el resto → como mucho `medium`."""
    found = conn.execute(text("SELECT id, status, priority, estimated_hours FROM tasks")).mappings().all()
    for t in found:
        level = initial_complexity(t["status"], t["priority"], t["estimated_hours"])
        conn.execute(text("UPDATE tasks SET complexity=:c WHERE id=:id"), {"c": level, "id": t["id"]})


def initial_complexity(status: str | None, priority: str | None, hours: float | None) -> str:
    """Complejidad de una tarea que no la tenía (relleno e importación desde SQLite)."""
    level = complexity_for(hours, priority)
    if status == "done":
        return level
    idx = _LEVELS.index(level)
    idx = max(idx, 2) if priority in ("high", "critical") else min(idx, 1)
    return _LEVELS[idx]


def _backfill_required_role(conn: Connection) -> None:
    """S2S-108: rol requerido de las tareas existentes, según su tipo, título y archivos (sin cambiar su agente)."""
    import json

    from app.modules.agents.assignment import infer_role
    found = conn.execute(text("SELECT id, task_type, title, files, technical_scope FROM tasks")).mappings().all()
    for t in found:
        role = infer_role(t["task_type"], t["title"], _paths(t["files"], t["technical_scope"]))
        if role != "developer":
            conn.execute(text("UPDATE tasks SET required_role=:r WHERE id=:id"), {"r": role, "id": t["id"]})


def _paths(files, scope) -> list[str]:
    import json
    out: list[str] = []
    for raw in (files, scope):
        try:
            items = json.loads(raw) if isinstance(raw, str) else (raw or [])
        except ValueError:
            items = []
        out += [i if isinstance(i, str) else (i or {}).get("path", "") for i in items]
    return [p for p in out if p]


_BACKFILL = {("tasks", "complexity"): _backfill_complexity, ("tasks", "required_role"): _backfill_required_role}


def complexity_for(hours: float | None, priority: str | None = None) -> str:
    """Complejidad que corresponde a unas horas estimadas; sin horas, la prioridad (misma regla que el relleno)."""
    if hours is None:
        return priority if priority in COMPLEXITY_HOURS else "medium"
    for level, (_low, high) in COMPLEXITY_HOURS.items():
        if hours <= high:
            return level
    return "critical"


def _column_ddl(conn: Connection, column) -> str:
    ctype = column.type.compile(dialect=conn.dialect)
    ddl = f"{column.name} {ctype}"
    default = column.server_default.arg if column.server_default is not None else None
    if default is not None:
        value = default.text if hasattr(default, "text") else str(default)
        if not (value.startswith("'") or value.replace(".", "", 1).isdigit()):
            value = "'" + value.replace("'", "''") + "'"
        ddl += f" DEFAULT {value}"
        if not column.nullable:
            ddl += " NOT NULL"
    return ddl


def add_missing_columns(conn: Connection) -> list[str]:
    """Añade a las tablas existentes las columnas de los modelos que les faltan. Devuelve `tabla.columna` añadidas."""
    insp = inspect(conn)
    existing_tables = set(insp.get_table_names())
    added: list[str] = []
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        for column in table.columns:
            if column.name in have:
                continue
            conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {_column_ddl(conn, column)}"))
            added.append(f"{table.name}.{column.name}")
            backfill = _BACKFILL.get((table.name, column.name))
            if backfill:
                backfill(conn)
    return added
