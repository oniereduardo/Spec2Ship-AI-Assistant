"""Tests para `orch uninstall` (S2S-025.11) ejecutados estrictamente en directorios temporales."""
from app.core import secrets
from app.modules.agents import hooks
from app.modules.agents import instructions
from app.modules.system import uninstall
def test_uninstall_dry_run_and_execute_in_temp_home(monkeypatch, tmp_path):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))

    # Install hook & instructions for Codex CLI in fake HOME
    hooks.apply("codex-hook", "Codex CLI", install=True)
    instructions.apply("codex-hook", "Codex CLI", install=True)
    secrets.put("jira_token", "tmp-secret-token")

    # Dry-run should detect them without removing anything
    dry = uninstall.run_uninstall(dry_run=True, keep_data=True)
    assert dry["dry_run"] is True
    assert dry["applied"] is False
    assert any(h["delivery"] == "codex-hook" for h in dry["hooks"])
    assert any(i["delivery"] == "codex-hook" for i in dry["instructions"])
    assert "jira_token" in dry["secrets"]
    assert dry["remove_root"] is False

    # Execute with keep_data=True so test fixture ORCH_ROOT remains intact
    res = uninstall.run_uninstall(dry_run=False, keep_data=True)
    assert res["applied"] is True
    assert len(res["removed_hooks"]) >= 1
    assert len(res["removed_instructions"]) >= 1
    assert "jira_token" in res["cleared_secrets"]
    assert secrets.get("jira_token") == ""
    assert instructions.status("codex-hook", "Codex CLI") == "missing"
