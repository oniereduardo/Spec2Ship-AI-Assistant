"""S2S-116: actualizar desde el panel sin dejar la instalación atascada.

- El estado nombra los archivos con cambios locales que bloquean «Aplicar».
- apply_update recuerda la rama antes de anclarse al tag; orch-update vuelve a ella y sigue con git pull.
- apply_update.ps1 no da por buena una actualización cuyo git, pip o npm falló.
Todo corre en repositorios temporales: nunca toca la instalación real.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from app.modules.system import updater

APP = Path(__file__).resolve().parents[3]
UNIX_FAKES = pytest.mark.skipif(os.name == "nt", reason="Herramientas falsas en bash (git, npm, pip): en Windows no se ejecutan")


def _run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=env, timeout=120)


def _git(cwd: Path, *args: str) -> str:
    r = _run(["git", *args], cwd)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _exe(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.email", "test@example.com")
    _git(path, "config", "user.name", "Test")
    _git(path, "config", "commit.gpgsign", "false")
    _git(path, "config", "tag.gpgsign", "false")


# ── CA-02: el panel nombra los archivos con cambios ──────────────────────────────────────────────────────────────

def test_dirty_files_lists_changed_and_untracked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "app"
    _init_repo(repo)
    (repo / "VERSION").write_text("0.2.0\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "init")
    monkeypatch.setattr(updater, "APP_ROOT", repo)

    assert updater._dirty_files() == []
    assert updater._is_dirty() is False

    (repo / "VERSION").write_text("0.2.1\n", encoding="utf-8")
    (repo / "nuevo.txt").write_text("x", encoding="utf-8")
    assert sorted(updater._dirty_files()) == ["VERSION", "nuevo.txt"]
    assert updater._is_dirty() is True


def test_dirty_files_is_capped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "app"
    _init_repo(repo)
    (repo / "a").write_text("a", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "init")
    for i in range(updater.DIRTY_FILES_LIMIT + 5):
        (repo / f"f{i:02d}.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(updater, "APP_ROOT", repo)
    assert len(updater._dirty_files()) == updater.DIRTY_FILES_LIMIT


def test_status_and_apply_error_name_the_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "app"
    _init_repo(repo)
    (repo / "VERSION").write_text("0.2.0\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "init")
    (repo / "VERSION").write_text("cambiado\n", encoding="utf-8")
    monkeypatch.setattr(updater, "APP_ROOT", repo)
    monkeypatch.setattr(updater, "STATE_FILE", tmp_path / "update_state.json")
    (tmp_path / "update_state.json").write_text(
        json.dumps({"status": "ready_to_apply", "tag": "v9.9.9", "latest_version": "9.9.9"}), encoding="utf-8"
    )

    st = updater.get_status()
    assert st["dirty"] is True
    assert st["dirty_files"] == ["VERSION"]

    with pytest.raises(ValueError, match="VERSION"):
        updater.start_apply()


def test_dirty_files_message_is_translated() -> None:
    from app.shared import errors_i18n

    msg = "Hay cambios locales sin guardar en el repositorio de Spec2Ship: VERSION, frontend/package-lock.json"
    assert errors_i18n.to_en(msg) == (
        "There are unsaved local changes in the Spec2Ship repository: VERSION, frontend/package-lock.json"
    )


# ── CA-01: tras aplicar un tag, orch-update vuelve a la rama y actualiza ─────────────────────────────────────────

@UNIX_FAKES
@pytest.mark.skipif(shutil.which("git") is None, reason="requiere git")
def test_orch_update_returns_to_branch_after_panel_update(tmp_path: Path) -> None:
    origin = tmp_path / "origin"
    _init_repo(origin)
    (origin / "VERSION").write_text("0.2.0\n", encoding="utf-8")
    (origin / "backend").mkdir()
    (origin / "backend" / "requirements.txt").write_text("", encoding="utf-8")
    (origin / "frontend").mkdir()
    (origin / "frontend" / "package.json").write_text("{}\n", encoding="utf-8")
    shutil.copy(APP / "scripts" / "apply_update.sh", origin / "apply_update.sh")
    _exe(origin / "start.sh", "#!/usr/bin/env bash\nexit 0\n")
    (origin / ".gitignore").write_text("backend/.venv/\n", encoding="utf-8")
    _git(origin, "add", ".")
    _git(origin, "commit", "-q", "-m", "0.2.0")
    (origin / "VERSION").write_text("0.3.0\n", encoding="utf-8")
    _git(origin, "commit", "-q", "-am", "0.3.0")
    _git(origin, "tag", "v0.3.0")

    app = tmp_path / "app"
    _git(tmp_path, "clone", "-q", "--branch", "main", str(origin), str(app))
    _git(app, "reset", "-q", "--hard", "HEAD~1")  # instalación en 0.2.0, con la rama main
    _git(app, "config", "user.email", "test@example.com")
    _git(app, "config", "user.name", "Test")
    _git(app, "fetch", "-q", "--tags", "origin")

    # Herramientas falsas: pip y npm no instalan nada; el repositorio ignora lo que crean.
    fakebin = tmp_path / "fakebin"
    _exe(fakebin / "npm", "#!/usr/bin/env bash\nexit 0\n")
    _exe(app / "backend" / ".venv" / "bin" / "pip", "#!/usr/bin/env bash\nexit 0\n")
    env = {**os.environ, "PATH": f"{fakebin}{os.pathsep}{os.environ['PATH']}"}

    # 1) El panel aplica v0.3.0: deja HEAD desanclado y recuerda la rama.
    orch_root = tmp_path / "orch"
    orch_root.mkdir()
    r = _run(["bash", str(app / "apply_update.sh"), str(app), str(orch_root), "v0.3.0", ""], app, env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _run(["git", "symbolic-ref", "-q", "HEAD"], app).returncode != 0
    assert _git(app, "config", "--get", "spec2ship.branch") == "main"
    assert (app / "VERSION").read_text(encoding="utf-8").strip() == "0.3.0"
    state = json.loads((orch_root / "update_state.json").read_text(encoding="utf-8"))
    assert state["status"] == "up_to_date"

    # 2) Sale 0.3.1 en main: orch-update vuelve a main y hace git pull.
    (origin / "VERSION").write_text("0.3.1\n", encoding="utf-8")
    _git(origin, "commit", "-q", "-am", "0.3.1")

    (app / "bin").mkdir(exist_ok=True)
    shutil.copy(APP / "bin" / "orch-update", app / "bin" / "orch-update")
    (app / "bin" / "_env.sh").write_text(
        'export ORCH_ROOT="${ORCH_ROOT}"\nORCH_API="http://127.0.0.1:9"\n', encoding="utf-8"
    )
    # Los lanzadores copiados no forman parte del repositorio de prueba.
    with (app / ".git" / "info" / "exclude").open("a", encoding="utf-8") as fh:
        fh.write("bin/\n")
    r = _run(["bash", str(app / "bin" / "orch-update")], app, {**env, "ORCH_ROOT": str(orch_root)})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "vuelve a la rama main" in r.stdout
    assert _git(app, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert (app / "VERSION").read_text(encoding="utf-8").strip() == "0.3.1"


# ── CA-03: apply_update.ps1 no oculta un fallo de git, pip o npm ─────────────────────────────────────────────────

_FAKE_GIT = """#!/usr/bin/env bash
echo "$*" >> "$FAKE_LOG"
case "$1" in
  symbolic-ref) echo main; exit 0 ;;
  config) exit 0 ;;
  checkout) exit "${FAKE_CHECKOUT_RC:-0}" ;;
esac
exit 0
"""


def _ps_env(tmp_path: Path, checkout_rc: int, npm_rc: int = 0) -> tuple[Path, Path, dict[str, str]]:
    app = tmp_path / "app"
    (app / "frontend").mkdir(parents=True)
    (app / "start.ps1").write_text("exit 0\n", encoding="utf-8")
    orch = tmp_path / "orch"
    orch.mkdir()
    fakebin = tmp_path / "fakebin"
    _exe(fakebin / "git", _FAKE_GIT)
    _exe(fakebin / "npm", f"#!/usr/bin/env bash\necho \"$*\" >> \"$FAKE_LOG\"\nexit {npm_rc}\n")
    env = {
        **os.environ,
        "PATH": f"{fakebin}{os.pathsep}{os.environ['PATH']}",
        "FAKE_LOG": str(tmp_path / "calls.log"),
        "FAKE_CHECKOUT_RC": str(checkout_rc),
    }
    return app, orch, env


def _apply_ps(app: Path, orch: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    script = APP / "scripts" / "apply_update.ps1"
    return _run(
        ["pwsh", "-NoProfile", "-File", str(script), "-AppRoot", str(app), "-OrchRoot", str(orch), "-Tag", "v0.3.0"],
        app,
        env,
    )


@UNIX_FAKES
@pytest.mark.skipif(shutil.which("pwsh") is None, reason="requiere pwsh")
def test_apply_ps1_reports_failed_checkout(tmp_path: Path) -> None:
    app, orch, env = _ps_env(tmp_path, checkout_rc=1)
    r = _apply_ps(app, orch, env)
    assert r.returncode == 1, r.stdout + r.stderr
    state = json.loads((orch / "update_state.json").read_text(encoding="utf-8"))
    assert state["status"] == "error"
    assert "git checkout v0.3.0" in state["error"]
    assert "Actualización completada" not in state["steps_log"]


@UNIX_FAKES
@pytest.mark.skipif(shutil.which("pwsh") is None, reason="requiere pwsh")
def test_apply_ps1_reports_failed_npm(tmp_path: Path) -> None:
    app, orch, env = _ps_env(tmp_path, checkout_rc=0, npm_rc=1)
    r = _apply_ps(app, orch, env)
    assert r.returncode == 1, r.stdout + r.stderr
    state = json.loads((orch / "update_state.json").read_text(encoding="utf-8"))
    assert state["status"] == "error"
    assert "npm ci" in state["error"]


@UNIX_FAKES
@pytest.mark.skipif(shutil.which("pwsh") is None, reason="requiere pwsh")
def test_apply_ps1_remembers_branch_and_uses_npm_ci(tmp_path: Path) -> None:
    app, orch, env = _ps_env(tmp_path, checkout_rc=0)
    r = _apply_ps(app, orch, env)
    assert r.returncode == 0, r.stdout + r.stderr
    state = json.loads((orch / "update_state.json").read_text(encoding="utf-8"))
    assert state["status"] == "up_to_date"
    calls = (tmp_path / "calls.log").read_text(encoding="utf-8").splitlines()
    assert "config spec2ship.branch main" in calls
    assert calls.index("config spec2ship.branch main") < calls.index("checkout --detach --force refs/tags/v0.3.0")
    assert any(c.startswith("ci ") for c in calls)
    assert not any(c.startswith("install") for c in calls)


# ── CA-04: arrancar sin node_modules no reescribe package-lock.json ──────────────────────────────────────────────

def test_start_scripts_use_npm_ci() -> None:
    for name in ("start.sh", "start.ps1", "scripts/apply_update.sh", "scripts/apply_update.ps1"):
        text = (APP / name).read_text(encoding="utf-8-sig")
        assert "npm install" not in text, name
        assert "npm ci" in text, name
