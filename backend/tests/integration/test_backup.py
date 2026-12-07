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


def test_postgres_backup_without_pg_dump_fails_loudly_and_keeps_good_copies(client, root, monkeypatch):
    """S2S-081 (auditoría QA): sin pg_dump no se guarda una copia vacía que desplace a las buenas en la retención."""
    from app.modules.system import backup_router as br

    before = {p.name for p in (root / "backups").iterdir()} if (root / "backups").exists() else set()
    monkeypatch.setattr(br, "is_postgresql", lambda: True)
    monkeypatch.setattr(br.shutil, "which", lambda _name: None)

    r = client.post("/api/backup")
    assert r.status_code == 500
    assert "pg_dump" in r.json()["detail"]
    for p in (root / "backups").iterdir():  # ninguna carpeta nueva
        assert p.name in before

    # La copia diaria al arrancar no bloquea el arranque ni deja carpeta
    monkeypatch.setattr(br, "_list_dirs", lambda: [])
    assert br.maybe_daily_backup() is None
    assert {p.name for p in (root / "backups").iterdir()} == before


def test_pg_dump_receives_password_by_env_not_argv(monkeypatch, tmp_path):
    from app.modules.system import backup_router as br

    seen = {}

    def fake_run(args, **kw):
        seen["args"], seen["env"] = args, kw["env"]
        (tmp_path / "out.sql").write_text("CREATE TABLE projects ();", encoding="utf-8")

        class P:
            returncode, stderr = 0, ""
        return P()

    monkeypatch.setattr(br, "active_database_url", lambda: "postgresql+psycopg://ana:s3cr3t@localhost:5432/spec2ship")
    monkeypatch.setattr(br.shutil, "which", lambda _name: "/usr/bin/pg_dump")
    monkeypatch.setattr(br.subprocess, "run", fake_run)
    br._pg_dump(tmp_path / "out.sql")
    assert not any("s3cr3t" in a for a in seen["args"])
    assert seen["args"][-1] == "postgresql://ana@localhost:5432/spec2ship"
    assert seen["env"]["PGPASSWORD"] == "s3cr3t"
