"""Pruebas del servicio y router de actualizaciones (semver, estado persistente y validación sin Git)."""
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.modules.system import updater
client = TestClient(app, base_url="http://127.0.0.1:8000")


def test_semver_comparison():
    assert updater.is_newer("0.2.1", "0.2.0") is True
    assert updater.is_newer("v1.0.0", "0.9.9") is True
    assert updater.is_newer("0.2.0", "0.2.0") is False
    assert updater.is_newer("0.1.9", "0.2.0") is False


def test_default_repo_url_is_returned_as_github_slug(monkeypatch):
    monkeypatch.setattr(updater, "is_git_repo", lambda: False)
    monkeypatch.setattr(updater, "DEFAULT_REPO_URL", "https://github.com/example/project")

    assert updater._repo_slug() == "example/project"


def test_health_includes_version_and_pid():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["version"]
    assert isinstance(body["pid"], int)


def test_non_git_installation_blocks_download_and_apply(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(updater, "STATE_FILE", tmp_path / "update_state.json")
    monkeypatch.setattr(updater, "is_git_repo", lambda: False)
    updater._write_state({
        "status": "available",
        "latest_version": "9.9.9",
        "tag": "v9.9.9",
        "release_notes": "Cambios de prueba",
    })

    st = updater.get_status()
    assert st["is_git_repo"] is False
    assert st["can_auto_update"] is False
    assert st["status"] == "available"

    try:
        updater.start_download()
        assert False, "Debió fallar sin Git"
    except ValueError as e:
        assert "Git" in str(e)

    try:
        updater.start_apply()
        assert False, "Debió fallar sin Git"
    except ValueError as e:
        assert "Git" in str(e)


def test_ready_to_apply_persists_across_auto_check(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(updater, "STATE_FILE", tmp_path / "update_state.json")
    updater._write_state({
        "status": "ready_to_apply",
        "latest_version": "9.9.9",
        "tag": "v9.9.9",
        "progress": 100,
    })
    st = updater.check_updates(auto=True)
    assert st["status"] == "ready_to_apply"
    assert st["latest_version"] == "9.9.9"
