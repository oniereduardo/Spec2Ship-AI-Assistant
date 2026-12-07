"""Compatibilidad multiplataforma (Linux y Windows): hooks, instrucciones, PDF y degradación de macOS."""
import json
import subprocess

from app.modules.integrations import router as integrations
from app.modules.artifacts import export
from app.modules.agents import hooks
from app.modules.agents import instructions
def test_hooks_on_windows_use_orch_cmd_and_no_posix_shell(tmp_path, monkeypatch):
    monkeypatch.setattr(hooks.platform, "system", lambda: "Windows")
    monkeypatch.setattr(hooks, "ORCH_ROOT", tmp_path / "orch")
    monkeypatch.setattr(hooks, "_home", lambda rel: tmp_path / rel.lstrip("~/"))

    claude = hooks.plan("claude-hook", "Claude Code", install=True)
    assert "orch.cmd" in claude["content"]
    assert "2>/dev/null" not in claude["content"]
    assert "ORCH_AGENT=" not in claude["content"]

    agy = hooks.plan("antigravity-hook", "Antigravity", install=True)
    cfg = json.loads(agy["content"])
    cmd = cfg["ai-orchestrator-inbox"]["SessionStart"][0]["command"]
    assert "orch.cmd" in cmd and "--hook=antigravity" in cmd and '--agent "Antigravity"' in cmd
    assert "2>/dev/null" not in cmd

    oc = hooks.plan("opencode-plugin", "OpenCode", install=True)
    assert 'shell: process.platform === "win32"' in oc["content"]


def test_instructions_on_windows_reference_start_ps1(tmp_path, monkeypatch):
    monkeypatch.setattr(instructions.platform, "system", lambda: "Windows")
    monkeypatch.setattr(instructions, "ORCH_ROOT", tmp_path / ".ai-orchestrator")
    es = instructions.block("Claude Code", lang="es")
    en = instructions.block("Claude Code", lang="en")
    assert "start.ps1" in es and "start.sh" not in es
    assert "start.ps1" in en and "start.sh" not in en


def test_find_chrome_on_windows_and_linux(tmp_path, monkeypatch):
    # Windows: detecta Chrome en %PROGRAMFILES% sin depender del PATH
    pf = tmp_path / "Program Files"
    chrome = pf / "Google" / "Chrome" / "Application" / "chrome.exe"
    chrome.parent.mkdir(parents=True)
    chrome.write_text("exe")
    monkeypatch.setattr(export.platform, "system", lambda: "Windows")
    monkeypatch.setenv("PROGRAMFILES", str(pf))
    monkeypatch.delenv("PROGRAMFILES(X86)", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(export.shutil, "which", lambda _: None)
    assert export.find_chrome() == str(chrome)

    # Linux: detecta chromium-browser en PATH
    monkeypatch.setattr(export.platform, "system", lambda: "Linux")
    monkeypatch.setattr(export, "CHROME_CANDIDATES", [])
    monkeypatch.setattr(export.shutil, "which", lambda n: "/usr/bin/chromium-browser" if n == "chromium-browser" else None)
    assert export.find_chrome() == "/usr/bin/chromium-browser"
