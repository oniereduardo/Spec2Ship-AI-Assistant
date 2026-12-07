"""Copias de seguridad: SQLite backup API, permisos 600 en config.json, retención de 14 y copia diaria."""
import os
import sqlite3
import stat

from app.modules.system.backup_router import MAX_BACKUPS, maybe_daily_backup


def test_backup_creates_valid_sqlite_and_keeps_last_14(client, root):
    r = client.post("/api/backup")
    assert r.status_code == 201, r.text
    info = r.json()
    assert info["has_db"] is True and info["has_config"] is True
    assert "token" not in str(info)

    bdir = root / "backups" / info["name"]
    assert (bdir / "config.json").is_file()
    # Permisos restrictivos en config.json (en Windows chmod POSIX no aplica)
    if os.name != "nt":
        mode = stat.S_IMODE(os.stat(bdir / "config.json").st_mode)
        assert mode == 0o600

    if info.get("engine") == "postgresql":
        pg_dump_file = bdir / "orchestrator.pg.sql"
        assert pg_dump_file.is_file()
        sql_txt = pg_dump_file.read_text(encoding="utf-8", errors="ignore")
        assert "CREATE TABLE" in sql_txt and "projects" in sql_txt
    else:
        assert (bdir / "orchestrator.db").is_file()
        # La copia SQLite se puede abrir y consultar
        conn = sqlite3.connect(bdir / "orchestrator.db")
        try:
            n_proj = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            assert n_proj >= 2
        finally:
            conn.close()

    # Copia diaria al arrancar no duplica si ya hay una de hoy
    assert maybe_daily_backup() is None

    # Retención: tras crear 16 copias solo quedan 14
    for _ in range(MAX_BACKUPS + 2):
        assert client.post("/api/backup").status_code == 201
    listed = client.get("/api/backup").json()
    assert len(listed["backups"]) == MAX_BACKUPS
    assert listed["retention"] == MAX_BACKUPS
