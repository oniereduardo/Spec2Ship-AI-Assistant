"""S2S-114: desinstalación de Spec2Ship en Windows, macOS y Linux.

Todo en carpetas temporales: nunca se tocan la instalación real, los perfiles de shell reales ni /usr/local/bin.
`uninstall.sh` solo se prueba con --dry-run: sin él llama a stop.sh, que detiene lo que escuche en el puerto de
Spec2Ship y el Vite de la carpeta real de la app.
"""
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from app.modules.system import uninstall

APP = Path(__file__).resolve().parents[3]
ORCH = APP / "bin" / "orch"


def _isolated_env(tmp_path: Path) -> dict[str, str]:
    root, home = tmp_path / "root", tmp_path / "home"
    root.mkdir()
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("ORCH_DATABASE_URL", "DATABASE_URL", "ORCH_UNINSTALL_REEXEC")}
    env.update({"ORCH_ROOT": str(root), "ORCH_DB": str(root / "projects" / "orchestrator.db"), "ORCH_SECRETS": "file",
                "HOME": str(home), "USERPROFILE": str(home), "ORCH_USE_SQLITE": "1", "ORCH_STATE_DIR": str(tmp_path / "state")})
    return env


def test_ca01_cli_dry_run_works_and_touches_nothing(tmp_path):
    env = _isolated_env(tmp_path)
    (tmp_path / "root" / "config.json").write_text("{}")
    r = subprocess.run([sys.executable, str(ORCH), "uninstall", "--dry-run"], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "ModuleNotFoundError" not in r.stderr
    assert "Simulación de desinstalación (--dry-run)" in r.stdout and "se borraría" in r.stdout
    assert (tmp_path / "root" / "config.json").is_file()


@pytest.mark.skipif(os.name == "nt", reason="Script Unix: en Windows se prueba uninstall.ps1 en ci.yml")
def test_ca01_uninstall_sh_dry_run(tmp_path):
    env = _isolated_env(tmp_path)
    env["ORCH_PORT"] = "1"  # nunca el puerto del backend real
    r = subprocess.run(["bash", str(APP / "uninstall.sh"), "--dry-run", "--keep-data"], env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "Simulación de desinstalación" in r.stdout and "se conserva" in r.stdout
    bad = subprocess.run(["bash", str(APP / "uninstall.sh"), "--borra-todo"], env=env, capture_output=True, text=True)
    assert bad.returncode == 2 and "Opción desconocida" in bad.stderr


def test_ca05_git_hooks_removed_only_if_ours(client, root):
    prev = client.get("/api/git-guard").json()["enabled"]
    client.put("/api/git-guard", json={"enabled": True})
    try:
        alpha_hooks = root / "repos" / "alpha" / ".git" / "hooks"
        foreign = "#!/bin/sh\n# hook del equipo\nexit 0\n"
        (alpha_hooks / "commit-msg").write_text(foreign)  # ajeno: no lleva la marca de Spec2Ship
        plan = uninstall.plan_uninstall(keep_data=True)
        files = {h["file"] for h in plan["git_hooks"]}
        assert str(alpha_hooks / "pre-commit") in files and str(alpha_hooks / "commit-msg") not in files
        res = uninstall.run_uninstall(keep_data=True)
        assert str(alpha_hooks / "pre-commit") in res["removed_git_hooks"]
        assert not (alpha_hooks / "pre-commit").exists()
        assert (alpha_hooks / "commit-msg").read_text() == foreign
        assert client.get("/api/git-guard").json()["enabled"] is False  # al arrancar no se vuelven a instalar
    finally:
        client.put("/api/git-guard", json={"enabled": prev})
        (root / "repos" / "alpha" / ".git" / "hooks" / "commit-msg").unlink(missing_ok=True)


def test_mcp_removed_from_the_agents_where_it_was_installed(monkeypatch):
    from app.modules.integrations import mcps_service
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(mcps_service, "_find", lambda mcp_id: ({}, {"id": mcp_id, "clients": ["Claude Code", "OpenCode"]}))
    monkeypatch.setattr(mcps_service, "uninstall_mcp_from_agent",
                        lambda mcp_id, agent: calls.append((mcp_id, agent)) or {"removed": True})
    res = uninstall.run_uninstall(keep_data=True)
    assert calls == [("spec2ship-memory-graph", "Claude Code"), ("spec2ship-memory-graph", "OpenCode")]
    assert res["removed_mcp"] == ["Claude Code", "OpenCode"]


@pytest.mark.parametrize("system", ["Darwin", "Linux"])
def test_ca03_unix_launchers_rc_lines_and_state_are_removed(tmp_path, monkeypatch, system):
    home = tmp_path / "home"
    (home / "Applications" / "Spec2Ship Project Assistant.app").mkdir(parents=True)
    (home / ".local" / "share" / "applications").mkdir(parents=True)
    (home / ".local" / "share" / "applications" / "spec2ship.desktop").write_text("[Desktop Entry]\n")
    state = home / ".local" / "state" / "orquestador"
    state.mkdir(parents=True)
    zshrc = home / ".zshrc"
    zshrc.write_text('export EDITOR=vim\n\nexport PATH="/x/.ai-orchestrator/bin:$PATH"  # Spec2Ship Project Assistant\n'
                     'alias ll="ls -l"\n')
    (home / ".bashrc").write_text('export PATH="/x/bin:$PATH"  # AI Orchestrator\n')
    monkeypatch.delenv("ORCH_STATE_DIR", raising=False)
    items = uninstall.os_items(system=system, home=home, root=tmp_path / "root")
    targets = {i["target"] for i in items}
    assert str(state) in targets and str(zshrc) in targets and str(home / ".bashrc") in targets
    if system == "Darwin":
        assert str(home / "Applications" / "Spec2Ship Project Assistant.app") in targets
    else:
        assert str(home / ".local" / "share" / "applications" / "spec2ship.desktop") in targets
    for item in items:
        assert uninstall._remove_os_item(item)
    assert zshrc.read_text() == 'export EDITOR=vim\nalias ll="ls -l"\n'
    assert (home / ".bashrc").read_text() == ""
    assert not state.exists()


def test_ca02_windows_items_are_listed_and_root_is_removed_after_exit(tmp_path, monkeypatch):
    home = tmp_path / "home"
    desktop, programs = home / "Desktop", home / "Programs"
    (programs / "Spec2Ship Project Assistant").mkdir(parents=True)
    desktop.mkdir()
    (desktop / "Spec2Ship Project Assistant.lnk").write_bytes(b"lnk")
    (home / "AppData" / "Local" / "orquestador").mkdir(parents=True)
    monkeypatch.delenv("ORCH_STATE_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setattr(uninstall, "_windows_folder", lambda name, fb: {"Desktop": desktop, "Programs": programs}[name])
    monkeypatch.setattr(uninstall, "_windows_path_entries",
                        lambda b: [{"kind": "path_entry", "target": str(b), "scope": "User"}])
    monkeypatch.setattr(uninstall, "_windows_task_exists", lambda name: name == "OrchestratorInstallResume")
    items = uninstall.os_items(system="Windows", home=home, root=tmp_path / "root")
    kinds = sorted((i["kind"], Path(i["target"]).name) for i in items)
    assert kinds == [("dir", "Spec2Ship Project Assistant"), ("dir", "orquestador"), ("file", "Spec2Ship Project Assistant.lnk"),
                     ("path_entry", "bin"), ("task", "OrchestratorInstallResume")]

    # Windows bloquea el Python del venv: la carpeta se programa para borrarse al terminar, no se borra aquí
    scheduled: list[bool] = []
    monkeypatch.setattr(uninstall, "os_items", lambda **kw: [])
    monkeypatch.setattr(uninstall, "_root_in_use", lambda: True)
    monkeypatch.setattr(uninstall, "_schedule_root_removal", lambda: scheduled.append(True))
    res = uninstall.run_uninstall(keep_data=False)
    assert res["root_pending"] is True and res["root_removed"] is False and scheduled == [True]
    assert uninstall.ORCH_ROOT.exists()


def test_ca04_keep_data_keeps_projects_and_tasks(client):
    before = client.get("/api/projects").json()
    res = uninstall.run_uninstall(keep_data=True)
    assert res["root_removed"] is False and res["root_pending"] is False
    assert uninstall.ORCH_ROOT.exists() and client.get("/api/projects").json() == before


def _pg_admin() -> tuple[str, str] | None:
    createdb, psql = shutil.which("createdb"), shutil.which("psql")
    if not createdb or not psql:
        return None
    ok = subprocess.run([psql, "-w", "-d", "postgres", "-tAc", "SELECT 1"], capture_output=True, text=True, timeout=10)
    return (createdb, psql) if ok.returncode == 0 else None


@pytest.mark.skipif(_pg_admin() is None, reason="sin PostgreSQL local accesible")
def test_ca06_database_kept_without_flag_and_dropped_with_it(monkeypatch):
    createdb, psql = _pg_admin()  # type: ignore[misc]
    name = f"s2s114_{uuid.uuid4().hex[:8]}"
    subprocess.run([createdb, name], check=True, timeout=30)

    def exists() -> bool:
        r = subprocess.run([psql, "-w", "-d", "postgres", "-tAc", f"SELECT 1 FROM pg_database WHERE datname='{name}'"],
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() == "1"

    try:
        monkeypatch.setenv("ORCH_DATABASE_URL", f"postgresql+psycopg://localhost:5432/{name}")
        monkeypatch.setattr(uninstall, "os_items", lambda **kw: [])
        res = uninstall.run_uninstall(keep_data=True)
        assert res["database_dropped"] == "" and exists()
        assert uninstall.plan_uninstall(keep_data=True, drop_database=True)["drop_database"] is True
        res = uninstall.run_uninstall(keep_data=True, drop_database=True)
        assert res["database_dropped"] == name and not exists()
    finally:
        subprocess.run([psql, "-w", "-d", "postgres", "-c", f'DROP DATABASE IF EXISTS "{name}"'], capture_output=True, timeout=30)


def test_drop_database_rejects_odd_names():
    with pytest.raises(ValueError):
        uninstall.drop_postgres_database('postgresql+psycopg://localhost:5432/x";DROP')
