"""S2S-010: el repositorio se llama Spec2Ship-Project-Assistant y las instalaciones con un nombre anterior se migran."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app.modules.system import updater

APP_ROOT = Path(__file__).resolve().parents[3]
NEW = "Spec2Ship-Project-Assistant"

CASES = [
    # (origin actual, origin esperado tras la migración; None = no se toca)
    ("https://github.com/oniereduardo/AI-Orquestor", f"https://github.com/oniereduardo/{NEW}"),
    ("https://github.com/oniereduardo/AI-Orquestor.git", f"https://github.com/oniereduardo/{NEW}.git"),
    ("https://github.com/oniereduardo/Spec2Ship-AI-Assistant", f"https://github.com/oniereduardo/{NEW}"),
    ("https://github.com/oniereduardo/Spec2Ship-AI-Assistant.git", f"https://github.com/oniereduardo/{NEW}.git"),
    ("git@github.com:oniereduardo/Spec2Ship-AI-Assistant.git", f"git@github.com:oniereduardo/{NEW}.git"),
    ("ssh://git@github.com/oniereduardo/AI-Orquestor.git", f"ssh://git@github.com/oniereduardo/{NEW}.git"),
    # Forks y remotos ya migrados: sin cambios
    ("https://github.com/otra-persona/Spec2Ship-AI-Assistant.git", None),
    ("git@github.com:otra-persona/AI-Orquestor.git", None),
    (f"https://github.com/oniereduardo/{NEW}.git", None),
    ("https://gitlab.example.com/equipo/spec2ship.git", None),
]


@pytest.mark.parametrize("url,expected", CASES)
def test_migrate_origin_url(url, expected):
    assert updater.migrate_origin_url(url) == expected


def test_default_repo_and_user_agent_use_new_name():
    assert updater.DEFAULT_REPO_URL == f"https://github.com/oniereduardo/{NEW}"
    assert f'"User-Agent": f"{NEW}/' in (APP_ROOT / "backend/app/modules/system/updater.py").read_text(encoding="utf-8")


def test_old_repository_name_only_in_history_and_migrations():
    # El nombre anterior solo puede quedar en el histórico del CHANGELOG y en el código que migra los remotos
    allowed = {"CHANGELOG.md", "bin/orch-update", "bin/orch-update.ps1", "backend/app/modules/system/updater.py",
               "backend/tests/unit/test_repo_rename.py", "backend/tests/unit/test_defaults.py"}
    out = subprocess.run(["git", "grep", "-l", "Spec2Ship-AI-Assistant"], cwd=APP_ROOT, capture_output=True, text=True).stdout
    assert set(out.split()) <= allowed, set(out.split()) - allowed


def test_install_commands_point_to_new_repository():
    for readme in ("README.md", "README.en.md", "docs/windows-install.md"):
        text = (APP_ROOT / readme).read_text(encoding="utf-8")
        assert f"raw.githubusercontent.com/oniereduardo/{NEW}/main/install.ps1" in text, readme
    for doc in ("README.md", "README.en.md"):
        assert f"raw.githubusercontent.com/oniereduardo/{NEW}/main/install.sh" in (APP_ROOT / doc).read_text(encoding="utf-8")


def _git_repo(tmp_path: Path, origin: str) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", origin], check=True)
    return repo


def _origin(repo: Path) -> str:
    return subprocess.run(["git", "-C", str(repo), "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()


@pytest.mark.skipif(not Path("/bin/bash").exists(), reason="sin bash")
@pytest.mark.parametrize("url,expected", CASES)
def test_orch_update_sh_migrates_origin(tmp_path, url, expected):
    text = (APP_ROOT / "bin/orch-update").read_text(encoding="utf-8")
    snippet = re.search(r'^origin_url=.*?^fi$', text, re.S | re.M).group(0)
    repo = _git_repo(tmp_path, url)
    subprocess.run(["/bin/bash", "-c", snippet], cwd=repo, check=True, capture_output=True)  # bash 3.2 en macOS
    assert _origin(repo) == (expected or url)


@pytest.mark.skipif(not shutil.which("pwsh"), reason="sin PowerShell 7")
@pytest.mark.parametrize("url,expected", CASES)
def test_orch_update_ps1_migrates_origin(tmp_path, url, expected):
    text = (APP_ROOT / "bin/orch-update.ps1").read_text(encoding="utf-8-sig")
    snippet = re.search(r'^\$originUrl = .*?^\}$', text, re.S | re.M).group(0)
    repo = _git_repo(tmp_path, url)
    subprocess.run(["pwsh", "-NoProfile", "-Command", snippet], cwd=repo, check=True, capture_output=True)
    assert _origin(repo) == (expected or url)


def test_panel_update_migrates_origin_before_fetch(tmp_path, monkeypatch):
    repo = _git_repo(tmp_path, "https://github.com/oniereduardo/Spec2Ship-AI-Assistant.git")
    monkeypatch.setattr(updater, "APP_ROOT", repo)
    updater._migrate_origin()
    assert _origin(repo) == f"https://github.com/oniereduardo/{NEW}.git"
    assert updater._repo_slug() == f"oniereduardo/{NEW}"
    worker = Path(updater.__file__).read_text(encoding="utf-8")
    body = worker[worker.index("def _download_worker"):]
    assert body.index("_migrate_origin()") < body.index('"git", "fetch"')
