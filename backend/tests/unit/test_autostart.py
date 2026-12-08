"""Arranque automático al iniciar sesión (launchd, systemd --user o carpeta Inicio)."""
import plistlib
from pathlib import Path

import pytest

from app.modules.system import autostart
@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData" / "Roaming"))
    calls = []
    monkeypatch.setattr(autostart, "_run", lambda cmd: calls.append(cmd))
    return tmp_path, calls


def _as(monkeypatch, name):
    monkeypatch.setattr(autostart, "system", lambda: name)


def test_macos_plist(env, monkeypatch):
    home, calls = env
    _as(monkeypatch, "Darwin")
    assert autostart.status()["enabled"] is False
    st = autostart.enable()
    f = home / "Library" / "LaunchAgents" / "com.ai-orchestrator.backend.plist"
    assert st["enabled"] and st["file"] == str(f)
    plist = plistlib.loads(f.read_bytes())
    assert plist["RunAtLoad"] is True and "KeepAlive" not in plist
    assert plist["ProgramArguments"][1:3] == ["app.main:app", "--host"] and "8000" in plist["ProgramArguments"]
    assert plist["EnvironmentVariables"]["ORCH_ROOT"]
    assert autostart.disable()["enabled"] is False and not f.exists()
    assert calls == []  # en macOS no se carga ahora: surte efecto al iniciar sesión


def test_linux_systemd(env, monkeypatch):
    home, calls = env
    _as(monkeypatch, "Linux")
    autostart.enable()
    f = home / ".config" / "systemd" / "user" / "ai-orchestrator.service"
    text = f.read_text()
    assert "ExecStart=" in text and "WantedBy=default.target" in text and "ORCH_ROOT=" in text
    assert ["systemctl", "--user", "enable", "ai-orchestrator.service"] in calls
    autostart.disable()
    assert not f.exists() and ["systemctl", "--user", "disable", "ai-orchestrator.service"] in calls


def test_windows_startup(env, monkeypatch):
    home, _ = env
    _as(monkeypatch, "Windows")
    st = autostart.enable()
    assert st["enabled"] and Path(st["file"]).as_posix().endswith("Startup/Spec2Ship Project Assistant.cmd") and "start.ps1" in open(st["file"]).read()
    autostart.disable()
    # Lanzadores con los nombres anteriores: cuentan como activados y se retiran al desactivar y al activar
    for name in ("AI Orchestrator.cmd", "Spec2Ship AI Assistant.cmd"):
        old = Path(st["file"]).with_name(name)
        old.write_text("@echo off")
        assert autostart.status()["enabled"]
        autostart.disable()
        assert not old.exists() and not autostart.status()["enabled"]
        old.write_text("@echo off")
        autostart.enable()
        assert not old.exists() and Path(st["file"]).exists()
        autostart.disable()


def test_unsupported(env, monkeypatch):
    _as(monkeypatch, "Plan9")
    assert autostart.status()["supported"] is False
    with pytest.raises(ValueError):
        autostart.enable()


def test_endpoints(client, env, monkeypatch):
    _as(monkeypatch, "Darwin")
    assert client.get("/api/system/autostart").json()["enabled"] is False
    assert client.post("/api/system/autostart", json={"enabled": True}).status_code == 400  # sin confirmar
    assert client.post("/api/system/autostart", json={"enabled": True, "confirm": True}).json()["enabled"] is True
    assert client.post("/api/system/autostart", json={"enabled": False, "confirm": True}).json()["enabled"] is False
    assert client.get("/api/system").json()["version"]
