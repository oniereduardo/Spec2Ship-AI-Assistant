"""Helpers de serialización y marcas temporales para persistencia."""
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

JSON_COLUMNS = {
    "tags",
    "files",
    "data",
    "meta",
    "technical_scope",
    "acceptance_criteria",
    "changes_trace",
    "test_matrix",
    "findings_resolved",
    "findings_pending",
    "evidence_links",
    "screenshots",
}
JSON_LIST_COLUMNS = JSON_COLUMNS - {"data", "meta"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def row(r: sqlite3.Row | None) -> dict[str, Any] | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLUMNS & d.keys():
        try:
            d[k] = json.loads(d[k]) if d[k] else ([] if k in JSON_LIST_COLUMNS else {})
        except (TypeError, json.JSONDecodeError):
            pass
    return d


def rows(rs) -> list[dict[str, Any]]:
    return [d for r in rs if (d := row(r)) is not None]
