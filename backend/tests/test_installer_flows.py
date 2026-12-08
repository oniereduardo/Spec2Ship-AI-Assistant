"""Tests reales de regresión para instaladores y scripts de arranque multiplataforma (S2S-020).

Valida ejecutando los scripts reales (bash y pwsh cuando está disponible):
- CA-01: Escáner previo de versiones (Python, Node.js, Git, PostgreSQL, WSL).
- CA-02: Mensajes educativos con impacto en rendimiento y URLs antes de instalar.
- CA-03: Creación y registro global del comando 'org' (org / org.cmd) en PATH.
- CA-04: Persistencia de install_state.json, flujo --resume y tarea temporal de reinicio WSL.
- CA-05: Assets oficiales de iconos (.ico, .icns, .png) y lanzadores visuales.
- CA-06: Pre-flight check de start.sh, start.ps1 y start.bat (bloqueo WSL, limpieza one-shot, herramientas faltantes).
"""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import APP_ROOT

INSTALL_SH = APP_ROOT / "install.sh"
INSTALL_BOOTSTRAP_PS1 = APP_ROOT / "install.ps1"
INSTALL_PS1 = APP_ROOT / "scripts" / "install-windows.ps1"
START_SH = APP_ROOT / "start.sh"
START_PS1 = APP_ROOT / "start.ps1"
START_BAT = APP_ROOT / "start.bat"
BRAND_DIR = APP_ROOT / "docs" / "brand"

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _find_pwsh() -> str | None:
    return shutil.which("pwsh") or (
        "/opt/homebrew/bin/pwsh" if Path("/opt/homebrew/bin/pwsh").is_file() else None
    )


def _pwsh_env(tmp_path: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    pwsh_home = tmp_path / "pwsh-home"
    pwsh_home.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "HOME": str(pwsh_home),
        "XDG_CONFIG_HOME": str(pwsh_home / ".config"),
        "XDG_DATA_HOME": str(pwsh_home / ".local" / "share"),
        "XDG_CACHE_HOME": str(pwsh_home / ".cache"),
        "CI": "1",
    }
    if extra:
        env.update(extra)
    return env


def _make_controlled_path(
    tmp_path: Path,
    *,
    include: list[str],
    overrides: dict[str, str] | None = None,
) -> Path:
    """Construye un directorio bin aislado enlazando comandos reales y stubs opcionales."""
    bin_dir = tmp_path / "controlled-bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    for cmd in include:
        if overrides and cmd in overrides:
            continue
        src = shutil.which(cmd)
        if src:
            target = bin_dir / cmd
            if not target.exists():
                os.symlink(src, target)
    if overrides:
        for cmd, script_body in overrides.items():
            stub = bin_dir / cmd
            stub.write_text(script_body, encoding="utf-8")
            stub.chmod(0o755)
    return bin_dir


def _write_state(state_dir: Path, payload: dict) -> Path:
    state_dir.mkdir(parents=True, exist_ok=True)
    path = state_dir / "install_state.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


# ============================================================================
# CA-05: Integridad binaria de los iconos oficiales (.ico, .icns, .png)
# ============================================================================

class TestBrandIconAssets:
    def test_ico_contains_valid_multiresolution_png_entries(self):
        ico_path = BRAND_DIR / "spec2ship.ico"
        assert ico_path.is_file(), "Falta docs/brand/spec2ship.ico para Windows"
        data = ico_path.read_bytes()
        reserved, icon_type, count = struct.unpack_from("<HHH", data, 0)
        assert reserved == 0
        assert icon_type == 1
        assert count >= 6
        widths = []
        for idx in range(count):
            w, h, _cc, _res, _planes, bpp, size, offset = struct.unpack_from("<BBBBHHII", data, 6 + idx * 16)
            actual_w = 256 if w == 0 else w
            actual_h = 256 if h == 0 else h
            assert actual_w == actual_h
            assert bpp == 32
            assert data[offset : offset + 8] == PNG_MAGIC
            assert size > 0
            widths.append(actual_w)
        assert {16, 32, 48, 64, 128, 256}.issubset(set(widths))

    def test_icns_has_valid_apple_header_and_retina_chunks(self):
        icns_path = BRAND_DIR / "spec2ship.icns"
        assert icns_path.is_file(), "Falta docs/brand/spec2ship.icns para macOS"
        data = icns_path.read_bytes()
        assert data[:4] == b"icns"
        declared_len = struct.unpack_from(">I", data, 4)[0]
        assert declared_len == len(data)
        pos = 8
        tags = set()
        while pos < len(data):
            tag = data[pos : pos + 4]
            chunk_len = struct.unpack_from(">I", data, pos + 4)[0]
            assert chunk_len > 8
            assert data[pos + 8 : pos + 16] == PNG_MAGIC
            tags.add(tag)
            pos += chunk_len
        assert {b"icp4", b"ic09", b"ic10"}.issubset(tags)

    def test_linux_png_isotipo_exists_and_is_valid_png(self):
        png_path = BRAND_DIR / "spec2ship-isotipo-512.png"
        assert png_path.is_file()
        assert png_path.read_bytes()[:8] == PNG_MAGIC


# ============================================================================
# CA-01 / CA-02 / CA-03 / CA-04 / CA-05: Scripts Unix reales (install.sh)
# ============================================================================

@pytest.mark.skipif(os.name == "nt", reason="Scripts Unix: en Windows se validan install.ps1/start.ps1 (Git Bash no es un entorno soportado)")
class TestUnixInstallerRealFlows:
    def test_shell_scripts_pass_bash_syntax_check(self):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash no disponible")
        for script in (INSTALL_SH, START_SH):
            res = subprocess.run([bash, "-n", str(script)], capture_output=True, text=True, timeout=10)
            assert res.returncode == 0, f"Error de sintaxis en {script.name}: {res.stderr}"

    def test_install_sh_what_if_scans_without_disk_mutations(self, tmp_path):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash no disponible")
        orch_root = tmp_path / "orch-root"
        state_dir = tmp_path / "state-dir"
        env = {
            **os.environ,
            "ORCH_ROOT": str(orch_root),
            "ORCH_STATE_DIR": str(state_dir),
            "CI": "1",
        }
        res = subprocess.run(
            [bash, str(INSTALL_SH), "--what-if", "--no-start", "--no-pause", "--no-path"],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert res.returncode == 0, res.stderr
        assert "Diagnóstico de requisitos del sistema" in res.stdout
        for tool_label in ("Python", "Node.js", "Git", "PostgreSQL"):
            assert tool_label in res.stdout
        assert "org, orch" in res.stdout
        assert not orch_root.exists(), "--what-if no debe crear ORCH_ROOT"
        assert not state_dir.exists(), "--what-if no debe crear ORCH_STATE_DIR"

    def test_install_sh_detects_outdated_node_and_prints_education(self, tmp_path):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash no disponible")
        fake_bin = _make_controlled_path(
            tmp_path,
            include=["git", "python3", "python3.14", "python3.13", "python3.12", "python3.11", "uname", "mkdir"],
            overrides={
                "node": "#!/bin/sh\necho v14.21.0\n",
                "npm": "#!/bin/sh\necho 6.14.18\n",
            },
        )
        orch_root = tmp_path / "orch-outdated-node"
        state_dir = tmp_path / "state-outdated-node"
        env = {
            **os.environ,
            "PATH": str(fake_bin),
            "ORCH_ROOT": str(orch_root),
            "ORCH_STATE_DIR": str(state_dir),
            "CI": "1",
        }
        res = subprocess.run(
            [bash, str(INSTALL_SH), "--no-start", "--no-pause", "--no-path"],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        combined = res.stdout + res.stderr
        assert res.returncode == 1
        assert "DESACTUALIZADO" in combined
        assert "¿Para qué sirve?:" in combined
        assert "Rendimiento:" in combined
        assert "https://nodejs.org" in combined
        assert not orch_root.exists()

    def test_install_sh_detects_missing_git_with_controlled_path(self, tmp_path):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash no disponible")
        fake_bin = _make_controlled_path(
            tmp_path,
            include=["node", "npm", "python3", "python3.14", "python3.13", "python3.12", "python3.11", "uname"],
        )
        orch_root = tmp_path / "orch-no-git"
        env = {
            **os.environ,
            "PATH": str(fake_bin),
            "ORCH_ROOT": str(orch_root),
            "ORCH_STATE_DIR": str(tmp_path / "state-no-git"),
            "CI": "1",
        }
        res = subprocess.run(
            [bash, str(INSTALL_SH), "--no-start", "--no-pause", "--no-path"],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert res.returncode == 1
        assert "Falta git." in res.stderr
        assert "https://git-scm.com" in res.stderr
        assert "¿Para qué sirve?:" in res.stdout
        assert not orch_root.exists()

    def test_install_sh_resume_flag_recognized_in_what_if(self, tmp_path):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash no disponible")
        state_dir = tmp_path / "resume-state"
        _write_state(
            state_dir,
            {
                "schema_version": 1,
                "selected_tools": {"python": True, "node": True, "git": True, "postgresql": False, "wsl": True},
                "installed_tools": {"python": True, "node": True, "git": True, "postgresql": False, "wsl": True},
                "wsl_pending_reboot": True,
                "resume_after_reboot": True,
                "auto_start_pending_cleanup": False,
                "org_in_path": False,
                "launcher_created": False,
            },
        )
        env = {
            **os.environ,
            "ORCH_ROOT": str(tmp_path / "orch-resume"),
            "ORCH_STATE_DIR": str(state_dir),
            "CI": "1",
        }
        res = subprocess.run(
            [bash, str(INSTALL_SH), "--resume", "--what-if", "--no-start", "--no-pause", "--no-path"],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert res.returncode == 0, res.stderr
        assert "Reanudando instalación (--resume)" in res.stdout
        assert "Estado de reanudación limpiado" in res.stdout

    def test_install_sh_has_org_launcher_and_no_external_packaging_dependency(self):
        content = INSTALL_SH.read_text(encoding="utf-8")
        assert "import packaging" not in content, "install.sh no debe depender de packaging"
        assert 'cat > "$ORCH_ROOT/bin/org"' in content
        assert "/usr/local/bin/org" in content
        assert "Spec2Ship Project Assistant.app" in content
        assert "Spec2Ship.command" in content
        assert "spec2ship.desktop" in content


# ============================================================================
# CA-06: Pre-flight check real en start.sh
# ============================================================================

@pytest.mark.skipif(os.name == "nt", reason="Scripts Unix: en Windows se validan install.ps1/start.ps1 (Git Bash no es un entorno soportado)")
class TestStartShPreflightReal:
    def test_blocks_when_wsl_pending_reboot_is_true(self, tmp_path):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash no disponible")
        state_dir = tmp_path / "state-wsl-block"
        _write_state(
            state_dir,
            {
                "schema_version": 1,
                "selected_tools": {"python": True, "node": True, "git": True, "postgresql": False, "wsl": True},
                "wsl_pending_reboot": True,
                "resume_after_reboot": False,
                "auto_start_pending_cleanup": False,
            },
        )
        res = subprocess.run(
            [bash, str(START_SH), "--preflight-only"],
            env={**os.environ, "ORCH_STATE_DIR": str(state_dir), "CI": "1"},
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert res.returncode == 1
        assert "ARRANQUE BLOQUEADO" in (res.stdout + res.stderr)
        assert "wsl_pending_reboot" in (res.stdout + res.stderr)

    def test_blocks_when_selected_tool_missing_or_outdated(self, tmp_path):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash no disponible")
        state_dir = tmp_path / "state-missing-git"
        _write_state(
            state_dir,
            {
                "schema_version": 1,
                "selected_tools": {"python": True, "node": True, "git": True, "postgresql": False},
                "wsl_pending_reboot": False,
                "auto_start_pending_cleanup": False,
            },
        )
        # PATH sin git y con node desactualizado
        fake_bin = _make_controlled_path(
            tmp_path,
            include=["python3", "python3.14", "python3.13", "python3.12", "python3.11", "dirname", "pwd"],
            overrides={
                "node": "#!/bin/sh\necho v16.20.0\n",
                "npm": "#!/bin/sh\necho 8.19.4\n",
            },
        )
        res = subprocess.run(
            [bash, str(START_SH), "--preflight-only"],
            env={**os.environ, "PATH": str(fake_bin), "ORCH_STATE_DIR": str(state_dir), "CI": "1"},
            capture_output=True,
            text=True,
            timeout=15,
        )
        combined = res.stdout + res.stderr
        assert res.returncode == 1
        assert "Node.js >= 18" in combined
        assert "Git" in combined

    def test_passes_and_cleans_oneshot_autostart_flag_after_reboot(self, tmp_path):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash no disponible")
        state_dir = tmp_path / "state-cleanup"
        state_file = _write_state(
            state_dir,
            {
                "schema_version": 1,
                "selected_tools": {"python": True, "node": True, "git": True, "postgresql": False},
                "wsl_pending_reboot": False,
                "auto_start_pending_cleanup": True,
            },
        )
        fake_home = tmp_path / "fake-home"
        fake_home.mkdir()
        res = subprocess.run(
            [bash, str(START_SH), "--preflight-only"],
            env={**os.environ, "HOME": str(fake_home), "ORCH_STATE_DIR": str(state_dir), "CI": "1"},
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert res.returncode == 0, res.stderr
        assert "Pre-flight check completado sin bloqueos" in res.stdout
        updated = json.loads(state_file.read_text(encoding="utf-8"))
        assert updated["auto_start_pending_cleanup"] is False

    def test_legacy_mode_passes_without_install_state_file(self, tmp_path):
        bash = shutil.which("bash")
        if not bash:
            pytest.skip("bash no disponible")
        empty_state_dir = tmp_path / "no-state-yet"
        res = subprocess.run(
            [bash, str(START_SH), "--preflight-only"],
            env={**os.environ, "ORCH_STATE_DIR": str(empty_state_dir), "CI": "1"},
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert res.returncode == 0, res.stderr
        assert "Pre-flight check completado sin bloqueos" in res.stdout


# ============================================================================
# CA-01..CA-06: Scripts Windows reales (install.ps1, start.ps1, start.bat)
# ============================================================================

class TestWindowsScriptsRealAndAst:
    def test_powershell_scripts_parse_without_ast_errors(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        cmd = (
            "foreach ($p in @('"
            + str(INSTALL_PS1)
            + "', '"
            + str(START_PS1)
            + "')) { "
            "$t=$null; $e=$null; "
            "[System.Management.Automation.Language.Parser]::ParseFile($p, [ref]$t, [ref]$e) | Out-Null; "
            "if ($e.Count -gt 0) { $e | ForEach-Object { Write-Error ($p + ': ' + $_.Message) }; exit 1 } "
            "}; Write-Host 'AST_OK'"
        )
        res = subprocess.run(
            [pwsh, "-NoProfile", "-Command", cmd],
            env=_pwsh_env(tmp_path),
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert res.returncode == 0, res.stderr
        assert "AST_OK" in res.stdout

    def test_install_ps1_what_if_scans_without_disk_mutations(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        orch_root = tmp_path / "ps-root"
        state_dir = tmp_path / "ps-state"
        res = subprocess.run(
            [pwsh, "-NoProfile", "-File", str(INSTALL_PS1), "--what-if", "--no-start", "--no-pause", "--no-path"],
            env=_pwsh_env(tmp_path, {"ORCH_ROOT": str(orch_root), "ORCH_STATE_DIR": str(state_dir)}),
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert res.returncode == 0, res.stderr
        assert "Diagnóstico de requisitos del sistema" in res.stdout
        for label in ("Python", "Node.js", "Git", "PostgreSQL", "WSL 2"):
            assert label in res.stdout
        assert "org.cmd" in res.stdout
        assert not orch_root.exists()
        assert not state_dir.exists()

    def test_install_ps1_functions_state_semver_prompts_and_org_cmd(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        orch_root = tmp_path / "ps-unit-root"
        state_dir = tmp_path / "ps-unit-state"
        ps_code = f"""
        . '{INSTALL_PS1}'
        if ((Compare-SemVer '3.14.8' '3.11.0') -lt 0) {{ throw '3.14.8 debe ser >= 3.11.0' }}
        if ((Compare-SemVer '3.10.9' '3.11.0') -ge 0) {{ throw '3.10.9 debe ser < 3.11.0' }}
        if ((Compare-SemVer '16.15' '16.0.0') -lt 0)  {{ throw '16.15 debe ser >= 16.0.0' }}
        if ((Compare-SemVer '15.9' '16.0.0') -ge 0)   {{ throw '15.9 debe ser < 16.0.0' }}
        if (-not (Test-YesResponse '' $true))         {{ throw 'Enter vacío con DefaultYes debe ser true' }}
        if (Test-YesResponse '' $false)               {{ throw 'Enter vacío con DefaultNo debe ser false' }}
        if (-not (Test-YesResponse 'sí' $false))      {{ throw 'sí debe ser true' }}
        if (Test-YesResponse 'n' $true)               {{ throw 'n debe ser false' }}

        # Round-trip de estado compatible con PowerShell 5.1 (hashtable real, sin BOM)
        $st = Get-DefaultInstallState
        $st.selected_tools.wsl = $true
        $st.wsl_pending_reboot = $true
        $st.resume_after_reboot = $true
        Save-InstallState -State $st -ForceWrite | Out-Null
        $loaded = Load-InstallState
        if (-not ($loaded -is [hashtable])) {{ throw 'Load-InstallState debe devolver hashtable' }}
        if (-not $loaded.wsl_pending_reboot) {{ throw 'wsl_pending_reboot perdido' }}
        if (-not $loaded.resume_after_reboot) {{ throw 'resume_after_reboot perdido' }}
        $loaded.wsl_pending_reboot = $false
        $loaded.resume_after_reboot = $false
        Save-InstallState -State $loaded -ForceWrite | Out-Null

        # Creación real de lanzadores CLI incluyendo org.cmd (CA-03)
        Create-CliLaunchers
        Write-Host 'UNIT_PS1_OK'
        """
        res = subprocess.run(
            [pwsh, "-NoProfile", "-Command", ps_code],
            env=_pwsh_env(tmp_path, {"ORCH_ROOT": str(orch_root), "ORCH_STATE_DIR": str(state_dir)}),
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert res.returncode == 0, res.stderr + res.stdout
        assert "UNIT_PS1_OK" in res.stdout

        # Verificar UTF-8 sin BOM y flags limpiados en install_state.json
        raw_bytes = (state_dir / "install_state.json").read_bytes()
        assert not raw_bytes.startswith(b"\xef\xbb\xbf"), "install_state.json no debe incluir BOM UTF-8"
        saved = json.loads(raw_bytes.decode("utf-8"))
        assert saved["schema_version"] == 1
        assert saved["wsl_pending_reboot"] is False
        assert saved["resume_after_reboot"] is False

        # Verificar existencia de org.cmd y alias compatibles
        for cmd_name in ("org.cmd", "orch.cmd", "orch-open.cmd", "orch-test.cmd", "orch-update.cmd"):
            assert (orch_root / "bin" / cmd_name).is_file(), f"Falta {cmd_name}"
        assert (orch_root / "start.bat").is_file()
        assert (orch_root / "start.ps1").is_file()

    def test_start_ps1_preflight_blocks_wsl_reboot_pending(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        state_dir = tmp_path / "ps-start-wsl"
        _write_state(
            state_dir,
            {
                "schema_version": 1,
                "selected_tools": {"python": True, "node": True, "git": True, "postgresql": False, "wsl": True},
                "wsl_pending_reboot": True,
                "auto_start_pending_cleanup": False,
            },
        )
        res = subprocess.run(
            [pwsh, "-NoProfile", "-File", str(START_PS1), "--preflight-only"],
            env=_pwsh_env(tmp_path, {"ORCH_STATE_DIR": str(state_dir)}),
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert res.returncode == 1
        assert "ARRANQUE BLOQUEADO" in (res.stdout + res.stderr)

    def test_start_ps1_preflight_passes_and_cleans_autostart_flag(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        state_dir = tmp_path / "ps-start-ok"
        state_file = _write_state(
            state_dir,
            {
                "schema_version": 1,
                "selected_tools": {"python": True, "node": True, "git": True, "postgresql": False},
                "wsl_pending_reboot": False,
                "auto_start_pending_cleanup": True,
            },
        )
        res = subprocess.run(
            [pwsh, "-NoProfile", "-File", str(START_PS1), "-PreflightOnly"],
            env=_pwsh_env(tmp_path, {"ORCH_STATE_DIR": str(state_dir)}),
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert res.returncode == 0, res.stderr + res.stdout
        assert "Pre-flight check completado sin bloqueos" in res.stdout
        updated = json.loads(state_file.read_text(encoding="utf-8"))
        assert updated["auto_start_pending_cleanup"] is False

    def test_start_ps1_preflight_blocks_missing_selected_git(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        state_dir = tmp_path / "ps-start-no-git"
        _write_state(
            state_dir,
            {
                "schema_version": 1,
                "selected_tools": {"python": True, "node": True, "git": True, "postgresql": False},
                "wsl_pending_reboot": False,
                "auto_start_pending_cleanup": False,
            },
        )
        fake_bin = _make_controlled_path(
            tmp_path,
            include=["python3", "node", "npm"],
        )
        res = subprocess.run(
            [pwsh, "-NoProfile", "-File", str(START_PS1), "-PreflightOnly"],
            env=_pwsh_env(tmp_path, {"PATH": str(fake_bin), "ORCH_STATE_DIR": str(state_dir)}),
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert res.returncode == 1
        assert "Git" in (res.stdout + res.stderr)

    def test_windows_compatibility_guards_and_start_bat_structure(self):
        install_ps1 = INSTALL_PS1.read_text(encoding="utf-8")
        start_ps1 = START_PS1.read_text(encoding="utf-8")
        start_bat = START_BAT.read_text(encoding="utf-8")

        # Compatibilidad estricta con Windows PowerShell 5.1 (sin ConvertFrom-Json -Depth)
        assert not re.search(r"ConvertFrom-Json\s+-Depth", install_ps1)
        assert not re.search(r"ConvertFrom-Json\s+-Depth", start_ps1)
        # Sin overflow de [byte]256 en generador ICO
        assert "[byte]256" not in install_ps1
        # Registro y auto-eliminación de tareas temporales de Windows
        assert "OrchestratorInstallResume" in install_ps1
        assert "Unregister-ScheduledTask" in install_ps1
        assert "OrchestratorAutoStart" in start_ps1
        assert "Unregister-ScheduledTask" in start_ps1
        # start.bat delega a start.ps1 y no tiene condiciones batch imposibles encadenadas
        assert 'start.ps1" %*' in start_bat
        assert "wsl_pending_reboot" in start_bat
        assert not re.search(r'if /i "%CHOICE%"=="S"\s+if /i "%CHOICE%"=="SI"', start_bat)

    def test_install_ps1_writes_one_log_per_run_including_uac_relaunch(self, tmp_path):
        # S2S-020: la ventana elevada (UAC) y los reintentos no deben chocar ni pisar el registro anterior
        install_ps1 = INSTALL_PS1.read_text(encoding="utf-8")
        assert "'install.log'" not in install_ps1
        assert "-replace '\\.log$', '-admin.log'" in install_ps1
        assert "try { Start-Transcript -Path $script:LogFile -Force | Out-Null } catch { }" not in install_ps1
        assert "No se pudo crear el registro" in install_ps1
        assert "ultimo-paso-fallido.log" in install_ps1
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        orch_root = tmp_path / "ps-log-root"
        res = subprocess.run(
            [pwsh, "-NoProfile", "-Command", f". '{INSTALL_PS1}'; Write-Host \"LOG=$script:LogFile\""],
            env=_pwsh_env(tmp_path, {"ORCH_ROOT": str(orch_root), "ORCH_STATE_DIR": str(tmp_path / "st")}),
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert res.returncode == 0, res.stderr
        log = res.stdout.split("LOG=", 1)[1].strip()
        assert re.search(r"[\\/]logs[\\/]install-\d{8}-\d{6}\.log$", log), log
        assert log.startswith(str(orch_root))


@pytest.mark.skipif(os.name == "nt", reason="Usa psql/pg_isready simulados con scripts sh; en Windows real lo cubre windows-postgres.yml")
class TestStartPs1PostgresDetection:
    """S2S-081 (reapertura auditoría QA): autodetección de PostgreSQL en start.ps1 sin colgarse ni abortar."""

    @staticmethod
    def _fake_bin(tmp_path: Path, psql_body: str, ready_code: int = 0) -> Path:
        fake = tmp_path / "pgbin"
        fake.mkdir()
        (fake / "pg_isready").write_text(f"#!/bin/sh\nexit {ready_code}\n", encoding="utf-8")
        (fake / "psql").write_text("#!/bin/sh\n" + psql_body, encoding="utf-8")
        for f in fake.iterdir():
            f.chmod(0o755)
        return fake

    def _detect(self, tmp_path: Path, fake: Path, extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        env = _pwsh_env(tmp_path, {"PATH": f"{fake}:/usr/bin:/bin", **(extra or {})})
        for k in ("ORCH_DATABASE_URL", "ORCH_USE_SQLITE"):
            if not extra or k not in extra:
                env.pop(k, None)
        return subprocess.run(
            [pwsh, "-NoProfile", "-File", str(START_PS1), "-DetectDatabaseOnly"],
            env=env, capture_output=True, text=True, timeout=20,
        )

    def test_detects_postgres_without_password_prompt(self, tmp_path):
        # Un psql sin -w se quedaría esperando la contraseña (simulado con sleep): debe usarse -w
        fake = self._fake_bin(
            tmp_path,
            'case " $* " in *" -w "*) echo 1; exit 0;; esac\nsleep 60\n',
        )
        res = self._detect(tmp_path, fake)
        assert res.returncode == 0, res.stderr
        assert res.stdout.strip() == "postgresql postgresql+psycopg://localhost:5432/spec2ship"

    def test_psql_auth_error_falls_back_to_sqlite_without_aborting(self, tmp_path):
        fake = self._fake_bin(tmp_path, 'echo "psql: error: password authentication failed" >&2\nexit 2\n')
        res = self._detect(tmp_path, fake)
        assert res.returncode == 0, res.stderr
        assert res.stdout.strip() == "sqlite"

    def test_server_down_or_sqlite_forced_uses_sqlite(self, tmp_path):
        fake = self._fake_bin(tmp_path, "echo 1\n", ready_code=2)
        assert self._detect(tmp_path, fake).stdout.strip() == "sqlite"
        (tmp_path / "forced").mkdir()
        healthy = self._fake_bin(tmp_path / "forced", "echo 1\n")
        res = self._detect(tmp_path, healthy, {"ORCH_USE_SQLITE": "1"})
        assert res.stdout.strip() == "sqlite"

    def test_powershell_scripts_with_non_ascii_text_keep_utf8_bom(self):
        # Sin BOM, Windows PowerShell 5.1 lee el script como ANSI: corrompe los acentos y, con caracteres
        # como «•», rompe el análisis del archivo entero (stop.ps1 falló así en CI). install.ps1 se salva
        # porque es ASCII puro (irm | iex no admite BOM).
        scripts = sorted(p for p in APP_ROOT.rglob("*.ps1") if "node_modules" not in p.parts and ".venv" not in p.parts)
        assert START_PS1 in scripts and (APP_ROOT / "stop.ps1") in scripts
        missing = [str(p.relative_to(APP_ROOT)) for p in scripts
                   if not p.read_bytes().isascii() and not p.read_bytes().startswith(b"\xef\xbb\xbf")]
        assert not missing, f"scripts .ps1 con texto no ASCII y sin BOM UTF-8: {missing}"
        # Los lanzadores start.ps1/stop.ps1 que el instalador genera en la carpeta de datos, también con BOM
        launchers = re.search(r"foreach \(\$f in 'start\.ps1', 'stop\.ps1'\) \{(.*?)\n  \}",
                              INSTALL_PS1.read_text(encoding="utf-8-sig"), re.S)
        assert launchers and "UTF8Encoding $true" in launchers.group(1) and "Write-Utf8NoBom" not in launchers.group(1)


@pytest.mark.skipif(os.name == "nt", reason="Script Unix")
def test_start_sh_exits_zero_when_api_is_healthy(tmp_path):
    """Regresión S2S-020 (CI 624ca35): start.sh terminaba con código 1 sin --open aunque la API estuviera sana."""
    import http.server
    import socket
    import threading

    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash no disponible")

    class Health(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')

        def log_message(self, format, *args):
            pass

    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
    srv = http.server.HTTPServer(("127.0.0.1", port), Health)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        orch_root = tmp_path / "orch"
        orch_root.mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ("ORCH_DATABASE_URL", "ORCH_API")}
        env.update({"ORCH_ROOT": str(orch_root), "ORCH_PORT": str(port), "ORCH_USE_SQLITE": "1", "CI": "1",
                    "ORCH_STATE_DIR": str(tmp_path / "state")})
        res = subprocess.run([bash, str(START_SH), "--api"], env=env, capture_output=True, text=True, timeout=60)
        assert "Backend ya escuchando" in res.stdout, res.stdout + res.stderr
        assert "API saludable" in res.stdout
        assert res.returncode == 0, res.stdout + res.stderr
    finally:
        srv.shutdown()


# ============================================================================
# S2S-020: arranque install.ps1 (irm | iex en Windows PowerShell 5.1)
# ============================================================================

def _fake_installer(path: Path, out: Path, exit_code: int = 0) -> None:
    # Instalador simulado con BOM y tildes, como el real: registra cómo se ejecutó
    body = (
        "# Spec2Ship instalador simulado " + "-" * 2100 + "\n"
        f"$out = '{out}'\n"
        "$o = @{ path = $PSCommandPath; piped = $env:ORCH_BOOTSTRAP_PIPED; args = @($args) }\n"
        "[IO.File]::WriteAllText($out, ($o | ConvertTo-Json -Compress))\n"
        "Write-Host 'Diagnóstico ✓'\n"
        f"$global:LASTEXITCODE = {exit_code}\n"
        f"exit {exit_code}\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))


class TestWindowsInstallBootstrap:
    def test_bootstrap_is_ascii_without_bom_and_installer_keeps_bom(self):
        raw = INSTALL_BOOTSTRAP_PS1.read_bytes()
        # irm | iex recibe el BOM como carácter visible: rompe la primera línea y el bloque param()
        assert not raw.startswith(b"\xef\xbb\xbf")
        assert all(b < 0x80 for b in raw), "install.ps1 debe ser ASCII puro"
        assert not re.search(r"^\s*param\(", raw.decode("ascii"), re.M | re.I)
        assert INSTALL_PS1.read_bytes().startswith(b"\xef\xbb\xbf")

    def test_native_python_probes_have_no_double_quotes(self):
        # Windows PowerShell 5.1 elimina las comillas dobles de los argumentos nativos: print(f"...") llega roto
        for script in (INSTALL_PS1, START_PS1):
            for code in re.findall(r"'-c',\s*'([^']*)'", script.read_text(encoding="utf-8-sig")):
                assert '"' not in code, f"{script.name}: {code}"

    def test_iex_downloads_installer_and_runs_it_as_a_file(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        source = tmp_path / "src" / "install-windows.ps1"
        out = tmp_path / "run.json"
        _fake_installer(source, out)
        state = tmp_path / "state"
        cmd = (
            f"iex ([IO.File]::ReadAllText('{INSTALL_BOOTSTRAP_PS1}')); "
            "Write-Host ('ENV_LEFT=' + [string]$env:ORCH_BOOTSTRAP_PIPED)"
        )
        res = subprocess.run(
            [pwsh, "-NoProfile", "-Command", cmd],
            env=_pwsh_env(tmp_path, {"ORCH_INSTALLER_URL": str(source), "ORCH_STATE_DIR": str(state)}),
            capture_output=True, text=True, timeout=30,
        )
        assert res.returncode == 0, res.stdout + res.stderr
        copied = state / "installer" / "install-windows.ps1"
        assert copied.read_bytes() == source.read_bytes()  # copia byte a byte, con BOM
        run = json.loads(out.read_text(encoding="utf-8"))
        assert Path(run["path"]).resolve() == copied.resolve()  # se ejecuta como archivo
        assert run["piped"] == "1"
        assert "Diagnóstico ✓" in res.stdout
        assert "ENV_LEFT=" in res.stdout and "ENV_LEFT=1" not in res.stdout
        assert not (state / "installer" / "install-windows.ps1.download").exists()

    def test_iex_reports_download_failure_without_closing_the_window(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        bad = tmp_path / "no-es-el-instalador.ps1"
        bad.write_text("Write-Host hola\n", encoding="utf-8")
        cmd = f"iex ([IO.File]::ReadAllText('{INSTALL_BOOTSTRAP_PS1}')); Write-Host ('SIGUE_ABIERTA ' + $LASTEXITCODE)"
        res = subprocess.run(
            [pwsh, "-NoProfile", "-Command", cmd],
            env=_pwsh_env(tmp_path, {"ORCH_INSTALLER_URL": str(bad), "ORCH_STATE_DIR": str(tmp_path / "st")}),
            capture_output=True, text=True, timeout=30,
        )
        assert "No se pudo descargar el instalador" in res.stdout
        assert "issues/new?template=error-instalacion.yml" in res.stdout
        assert "docs/windows-install.md#instalaci%C3%B3n-manual" in res.stdout
        assert "SIGUE_ABIERTA 1" in res.stdout
        assert not (tmp_path / "st" / "installer" / "install-windows.ps1").exists()

    def test_bootstrap_from_clone_forwards_arguments_and_exit_code(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        clone = tmp_path / "clone"
        clone.mkdir()
        (clone / "install.ps1").write_bytes(INSTALL_BOOTSTRAP_PS1.read_bytes())
        out = tmp_path / "run.json"
        _fake_installer(clone / "scripts" / "install-windows.ps1", out, exit_code=3)
        res = subprocess.run(
            [pwsh, "-NoProfile", "-File", str(clone / "install.ps1"), "--what-if", "-Branch", "dev"],
            env=_pwsh_env(tmp_path), capture_output=True, text=True, timeout=30,
        )
        assert res.returncode == 3, res.stdout + res.stderr
        run = json.loads(out.read_text(encoding="utf-8"))
        assert Path(run["path"]).resolve() == (clone / "scripts" / "install-windows.ps1").resolve()
        assert run["args"] == ["--what-if", "-Branch", "dev"]
        assert run["piped"] in (None, "")

    def test_real_installer_what_if_through_bootstrap(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        orch_root = tmp_path / "ps-root"
        res = subprocess.run(
            [pwsh, "-NoProfile", "-File", str(INSTALL_BOOTSTRAP_PS1), "--what-if", "--no-start", "--no-pause", "--no-path"],
            env=_pwsh_env(tmp_path, {"ORCH_ROOT": str(orch_root), "ORCH_STATE_DIR": str(tmp_path / "st")}),
            capture_output=True, text=True, timeout=30,
        )
        assert res.returncode == 0, res.stderr
        assert "Diagnóstico de requisitos del sistema" in res.stdout
        assert not orch_root.exists()


# ============================================================================
# Cabecera ANSI de marca (isotipo + «S2S Project Assistant») en instaladores y arranque
# ============================================================================

BANNER_TOOL = APP_ROOT / "scripts" / "brand" / "terminal_banner.py"


def _banner_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("terminal_banner", BANNER_TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _banner_block(path: Path, tmp_path: Path, suffix: str) -> Path:
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    block = re.search(r"# >>> s2s-banner.*?# <<< s2s-banner", text, re.S).group(0)
    out = tmp_path / f"banner{suffix}"
    out.write_text(block, encoding="utf-8-sig" if suffix == ".ps1" else "utf-8")
    return out


class TestTerminalBanner:
    def test_scripts_carry_the_generated_banner(self):
        res = subprocess.run([sys.executable, str(BANNER_TOOL), "--check"], capture_output=True, text=True, timeout=30)
        assert res.returncode == 0, res.stderr

    def test_banner_uses_brand_colors_and_fits_80_columns(self):
        tb = _banner_module()
        pal = tb.palette()
        assert pal["a"][0] == (0x93, 0x93, 0xF8) and pal["h"][0] == (0x56, 0x56, 0xD3)
        assert tb.width() <= 80 and len(tb.cells()) == len(tb.ICON) // 2
        assert all(len(r) == len(tb.ICON) for r in tb.ICON)
        assert "P R O J E C T   A S S I S T A N T" in "".join(
            "".join(r[i] for i in range(0, len(r), 3)) for r in tb.cells()).replace("0", " ")

    @pytest.mark.skipif(os.name == "nt", reason="bash de Unix")
    @pytest.mark.parametrize("mode", ["truecolor", "256"])
    @pytest.mark.parametrize("script", ["install.sh", "start.sh"])
    def test_bash_renders_like_reference_and_centers(self, tmp_path, mode, script):
        tb = _banner_module()
        block = _banner_block(APP_ROOT / script, tmp_path, ".sh")
        bash = "/bin/bash" if Path("/bin/bash").exists() else "bash"  # en macOS, bash 3.2
        res = subprocess.run([bash, "-c", f"source '{block}'; s2s_banner"], capture_output=True, text=True, timeout=30,
                             env={**os.environ, "ORCH_BANNER": mode, "COLUMNS": str(tb.width() + 20), "LC_ALL": "C"})
        assert res.returncode == 0, res.stderr
        lines = res.stdout.split("\n")[1:-2]
        assert lines == [" " * 10 + line for line in tb.render(mode)]

    @pytest.mark.skipif(os.name == "nt", reason="bash de Unix")
    def test_bash_banner_is_silent_without_terminal(self, tmp_path):
        block = _banner_block(START_SH, tmp_path, ".sh")
        env = {k: v for k, v in os.environ.items() if k != "ORCH_BANNER"}
        res = subprocess.run(["bash", "-c", f"source '{block}'; s2s_banner; echo FIN"], capture_output=True, text=True,
                             timeout=30, env=env)
        assert res.stdout == "FIN\n"

    @pytest.mark.parametrize("mode", ["truecolor", "256"])
    @pytest.mark.parametrize("script", ["scripts/install-windows.ps1", "start.ps1"])
    def test_powershell_renders_like_reference(self, tmp_path, mode, script):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        tb = _banner_module()
        block = _banner_block(APP_ROOT / script, tmp_path, ".ps1")
        res = subprocess.run([pwsh, "-NoProfile", "-Command",
                              f"[Console]::OutputEncoding = [Text.Encoding]::UTF8; . '{block}'; Show-S2SBanner"],
                             capture_output=True, text=True, timeout=30, encoding="utf-8",
                             env=_pwsh_env(tmp_path, {"ORCH_BANNER": mode, "COLUMNS": str(tb.width())}))
        assert res.returncode == 0, res.stderr
        assert res.stdout.replace("\r\n", "\n").split("\n")[1:-2] == tb.render(mode)

    def test_powershell_banner_is_silent_when_redirected(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        block = _banner_block(START_PS1, tmp_path, ".ps1")
        env = {k: v for k, v in _pwsh_env(tmp_path).items() if k != "ORCH_BANNER"}
        res = subprocess.run([pwsh, "-NoProfile", "-Command", f". '{block}'; Show-S2SBanner; 'FIN'"],
                             capture_output=True, text=True, timeout=30, env=env)
        assert res.stdout.strip() == "FIN"

    def test_banner_is_called_once_per_flow(self):
        install_sh = INSTALL_SH.read_text(encoding="utf-8")
        start_sh = START_SH.read_text(encoding="utf-8")
        install_ps1 = INSTALL_PS1.read_text(encoding="utf-8-sig")
        start_ps1 = START_PS1.read_text(encoding="utf-8-sig")
        assert "\ns2s_banner\nexport ORCH_BANNER_SHOWN=1" in install_sh
        assert 'if [[ -z "${ORCH_BANNER_SHOWN:-}" ]]; then\n  s2s_banner' in start_sh
        assert "Show-S2SBanner\n" in install_ps1 and "$env:ORCH_BANNER_SHOWN = '1'" in install_ps1
        assert "if (-not $env:ORCH_BANNER_SHOWN) { Show-S2SBanner }" in start_ps1
        # Nunca antes del preflight ni en -DetectDatabaseOnly (su salida la leen scripts y el CI)
        assert start_ps1.index("Show-S2SBanner }") > start_ps1.index("if ($DetectDatabaseOnly)")
        assert start_sh.index("then\n  s2s_banner") > start_sh.index('if [[ "$PREFLIGHT_ONLY" == "1" ]]')


class TestWindowsInstallHelp:
    def test_failure_help_links_prefilled_issue_without_user_path_and_manual_guide(self, tmp_path):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        from urllib.parse import parse_qs, urlsplit
        profile = tmp_path / "Users" / "maría"
        cmd = (
            f". '{INSTALL_PS1}'; "
            f"Show-InstallHelp 'Falló: npm ci. Salida completa en {profile}\\.ai-orchestrator\\logs\\ultimo-paso-fallido.log'"
        )
        res = subprocess.run([pwsh, "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=30,
                             encoding="utf-8", env=_pwsh_env(tmp_path, {"USERPROFILE": str(profile)}))
        assert res.returncode == 0, res.stderr
        lines = [line.strip() for line in res.stdout.splitlines()]
        issue = next(line for line in lines if line.startswith("https://github.com/oniereduardo/Spec2Ship-Project-Assistant/issues/new?"))
        q = {k: v[0] for k, v in parse_qs(urlsplit(issue).query).items()}
        assert q["template"] == "error-instalacion.yml"
        assert q["title"].startswith("[Instalación Windows] Falló: npm ci.")
        assert "%USERPROFILE%\\.ai-orchestrator\\logs" in q["error"] and "maría" not in issue
        assert q["powershell"] and q["so"].startswith("Windows ")
        assert "https://github.com/oniereduardo/Spec2Ship-Project-Assistant/blob/main/docs/windows-install.md#instalaci%C3%B3n-manual" in lines
        # Los campos que rellena la URL existen en el formulario de incidencias
        form = (APP_ROOT / ".github" / "ISSUE_TEMPLATE" / "error-instalacion.yml").read_text(encoding="utf-8")
        for field in ("so", "powershell", "error"):
            assert f"id: {field}" in form

    def test_failure_path_calls_the_help(self):
        text = INSTALL_PS1.read_text(encoding="utf-8-sig")
        catch = text[text.index("{ Install-Orch }\n    $global:LASTEXITCODE = 0"):]
        assert "Show-InstallHelp $_.Exception.Message" in catch.split("} finally {")[0]

    def test_manual_guide_anchor_exists(self):
        guide = (APP_ROOT / "docs" / "windows-install.md").read_text(encoding="utf-8")
        assert "\n## Instalación manual\n" in guide and "\n## Instalación automática\n" in guide


# ============================================================================
# S2S-113: progreso visible con winget y PostgreSQL configurado de verdad
# ============================================================================

_FAKE_PSQL = r"""#!/bin/sh
# psql simulado: un servidor con el usuario postgres, la contraseña de $FAKE_PG_STATE/password y la base
# spec2ship si existe $FAKE_PG_STATE/db. Lee la contraseña como libpq: PGPASSWORD o pgpass.conf.
S="$FAKE_PG_STATE"
echo "$*" >> "$S/psql-args.log"
pass="$PGPASSWORD"
if [ -z "$pass" ] && [ -f "$APPDATA/postgresql/pgpass.conf" ]; then
  pass=$(grep '^localhost:5432:\*:postgres:' "$APPDATA/postgresql/pgpass.conf" | head -1 | cut -d: -f5)
fi
if [ -n "$FAKE_HBA" ] && grep -q '^host all postgres 127.0.0.1/32 trust' "$FAKE_HBA"; then pass=$(cat "$S/password"); fi
user="${PGUSER:-postgres}"; db=postgres; prev=""
for a in "$@"; do [ "$prev" = "-U" ] && user="$a"; [ "$prev" = "-d" ] && db="$a"; prev="$a"; done
if [ "$user" != "postgres" ]; then echo "psql: error: FATAL:  role \"$user\" does not exist" >&2; exit 2; fi
if [ "$pass" != "$(cat "$S/password")" ]; then
  echo "psql: error: FATAL:  ${FAKE_PG_AUTH_MSG:-password authentication failed for user \"postgres\"}" >&2; exit 2
fi
if [ "$db" = "spec2ship" ] && [ ! -f "$S/db" ]; then echo 'psql: error: FATAL:  database "spec2ship" does not exist' >&2; exit 2; fi
case "$*" in
  *"CREATE DATABASE spec2ship"*) touch "$S/db"; exit 0;;
  *"pg_database"*) [ -f "$S/db" ] && echo 1; exit 0;;
  *"-f -"*) cat > "$S/stdin.sql"; exit 0;;
  *) echo 1; exit 0;;
esac
"""


@pytest.mark.skipif(os.name == "nt", reason="Usa winget/psql simulados con scripts sh; en Windows real lo cubre windows-postgres.yml")
class TestWindowsInstallerS2S113:
    """S2S-113: barra de progreso al instalar con winget y PostgreSQL listo para Spec2Ship (o el motivo de SQLite)."""

    @staticmethod
    def _bin(tmp_path: Path, *, ready_code: int = 0, winget: str | None = None) -> Path:
        b = tmp_path / "fakebin"
        b.mkdir(exist_ok=True)
        (b / "pg_isready").write_text(f"#!/bin/sh\nexit {ready_code}\n", encoding="utf-8")
        (b / "psql").write_text(_FAKE_PSQL, encoding="utf-8")
        if winget is not None:
            (b / "winget").write_text("#!/bin/sh\n" + winget, encoding="utf-8")
        for f in b.iterdir():
            f.chmod(0o755)
        return b

    @staticmethod
    def _state(tmp_path: Path, password: str = "clave-buena", db: bool = False) -> Path:
        s = tmp_path / "pgstate"
        s.mkdir(exist_ok=True)
        (s / "password").write_text(password, encoding="utf-8")
        if db:
            (s / "db").touch()
        return s

    def _run(self, tmp_path: Path, body: str, fake: Path, extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        root = tmp_path / "orch-root"
        (root / "logs").mkdir(parents=True, exist_ok=True)
        env = _pwsh_env(tmp_path, {
            "PATH": f"{fake}:/usr/bin:/bin", "ORCH_ROOT": str(root), "ORCH_STATE_DIR": str(tmp_path / "state"),
            "APPDATA": str(tmp_path / "appdata"), "FAKE_PG_STATE": str(tmp_path / "pgstate"), **(extra or {})})
        for k in ("PGUSER", "PGPASSWORD", "ORCH_DATABASE_URL", "ORCH_USE_SQLITE"):
            if not extra or k not in extra:
                env.pop(k, None)
        code = f"""
        $ErrorActionPreference = 'Stop'
        . '{INSTALL_PS1}'
        $script:PgReadyWaitSeconds = 1
        $global:progress = New-Object System.Collections.ArrayList
        function Write-Progress {{ param($Activity, $Status, [int]$Id, [int]$ParentId, [int]$PercentComplete = -1, [switch]$Completed)
          [void]$global:progress.Add([pscustomobject]@{{ id = $Id; status = $Status; pct = $PercentComplete; done = [bool]$Completed }}) }}
        {body}
        """
        return subprocess.run([pwsh, "-NoProfile", "-Command", code], env=env, capture_output=True, text=True, timeout=90)

    @staticmethod
    def _json(res: subprocess.CompletedProcess) -> dict:
        assert res.returncode == 0, res.stderr + res.stdout
        line = [ln for ln in res.stdout.splitlines() if ln.startswith("JSON:")][-1]
        return json.loads(line[5:])

    # --- CA-01, CA-02: progreso visible ------------------------------------------------------------------
    def test_ca01_ca02_winget_install_shows_progress_heartbeat_and_reaches_100(self, tmp_path):
        fake = self._bin(tmp_path, winget='echo "winget $*"\nsleep 3\nexit 0\n')
        res = self._run(tmp_path, """
          $script:ToolSeconds.git = 4; $script:ToolSeconds.node = 4
          $a = Install-ToolWithWinget -Tool 'git' -Index 1 -Total 2 -HeartbeatSeconds 1 -PollMilliseconds 200
          $b = Install-ToolWithWinget -Tool 'node' -Index 2 -Total 2 -HeartbeatSeconds 1 -PollMilliseconds 200
          Write-Output ('JSON:' + (@{ a = $a; b = $b; p = @($global:progress) } | ConvertTo-Json -Depth 4 -Compress))
        """, fake)
        r = self._json(res)
        assert r["a"] is True and r["b"] is True
        child = [p for p in r["p"] if p["id"] == 2 and not p["done"]]
        overall = [p["pct"] for p in r["p"] if p["id"] == 1 and not p["done"]]
        assert child and all("No cierres esta ventana" in p["status"] for p in child)
        assert any("suele tardar 1-2 min" in p["status"] for p in child)
        assert max(p["pct"] for p in child) < 100  # el 100 % solo al terminar winget
        assert overall == sorted(overall) and overall[-1] == 100 and any(0 < x < 100 for x in overall)
        assert any(p["id"] == 1 and p["done"] for p in r["p"])
        out = res.stdout
        assert "Instalando Git 2.x (1 de 2) con winget" in out and "No cierres esta ventana" in out
        assert "… Git 2.x ·" in out  # latido en texto, visible aunque la consola no pinte la barra
        assert "Git 2.x instalado · 100 %" in out and "Node.js 18+ LTS y npm instalado · 100 %" in out
        assert "winget install --id Git.Git" in (tmp_path / "orch-root" / "logs" / "install-git.log").read_text()

    def test_winget_failure_reports_code_and_log_tail(self, tmp_path):
        fake = self._bin(tmp_path, winget='echo "Installer failed: 0x80070005"\nexit 5\n')
        res = self._run(tmp_path, """
          $ok = Install-ToolWithWinget -Tool 'python' -HeartbeatSeconds 1 -PollMilliseconds 100
          Write-Output ('JSON:' + (@{ ok = $ok } | ConvertTo-Json -Compress))
        """, fake)
        assert self._json(res)["ok"] is False
        assert "winget devolvió el código 5" in res.stdout and "0x80070005" in res.stdout
        assert "install-python.log" in res.stdout

    def test_ca09_postgres_password_goes_in_a_temporary_option_file_not_in_argv(self, tmp_path):
        args_file = tmp_path / "winget-args.txt"
        winget = (f'echo "$@" > "{args_file}"\n'
                  'prev=""; for a in "$@"; do case "$prev" in --override) of=$(echo "$a" | sed \'s/.*--optionfile "\\{0,1\\}\\([^"]*\\)"\\{0,1\\}.*/\\1/\'); cp "$of" "' + str(tmp_path / "copia.ini") + '";; esac; prev="$a"; done\n'
                  'exit 0\n')
        fake = self._bin(tmp_path, winget=winget)
        res = self._run(tmp_path, """
          $script:PgNewPassword = 'S3creta-no-visible'
          $ok = Install-ToolWithWinget -Tool 'postgresql' -HeartbeatSeconds 1 -PollMilliseconds 100
          Write-Output ('JSON:' + (@{ ok = $ok } | ConvertTo-Json -Compress))
        """, fake)
        assert self._json(res)["ok"] is True
        argv = args_file.read_text()
        assert "--mode unattended" in argv and "--optionfile" in argv and "S3creta-no-visible" not in argv
        assert (tmp_path / "copia.ini").read_text() == "superpassword=S3creta-no-visible\nserverport=5432\n"
        optfile = re.search(r"--optionfile (\S+\.ini)", argv).group(1)
        assert not Path(optfile).exists(), "el archivo de opciones con la contraseña debe borrarse"
        assert "S3creta-no-visible" not in res.stdout + res.stderr

    # --- CA-03: PostgreSQL recién instalado ----------------------------------------------------------------
    def test_ca03_fresh_install_saves_credentials_creates_database_and_never_prints_password(self, tmp_path):
        self._state(tmp_path, password="Nueva-123")
        fake = self._bin(tmp_path)
        res = self._run(tmp_path, """
          $r = Initialize-OrchPostgres -NewPassword 'Nueva-123'
          Write-Output ('JSON:' + (@{ r = $r; pguser = $env:PGUSER } | ConvertTo-Json -Compress))
        """, fake)
        r = self._json(res)
        assert r["r"]["engine"] == "postgresql" and r["pguser"] == "postgres"
        assert (tmp_path / "pgstate" / "db").exists()
        pgpass = (tmp_path / "appdata" / "postgresql" / "pgpass.conf").read_text()
        assert pgpass == "localhost:5432:*:postgres:Nueva-123\n127.0.0.1:5432:*:postgres:Nueva-123\n"
        assert "Nueva-123" not in res.stdout + res.stderr
        assert "Nueva-123" not in (tmp_path / "pgstate" / "psql-args.log").read_text()
        assert "Spec2Ship usará PostgreSQL" in res.stdout

    # --- CA-04: ya instalado, sin credenciales, el usuario escribe la contraseña ------------------------------
    def test_ca04_existing_postgres_asks_password_saves_it_and_keeps_other_pgpass_lines(self, tmp_path):
        self._state(tmp_path, password="la-de-siempre")
        (tmp_path / "appdata" / "postgresql").mkdir(parents=True)
        (tmp_path / "appdata" / "postgresql" / "pgpass.conf").write_text("db.example.com:5432:*:otro:xyz\n")
        fake = self._bin(tmp_path)
        res = self._run(tmp_path, """
          function Test-InteractiveConsole { $true }
          $global:answers = New-Object System.Collections.Queue
          '1', 'mala', '1', 'la-de-siempre' | ForEach-Object { $global:answers.Enqueue($_) }
          function Read-Host { param([string]$Prompt, [switch]$AsSecureString)
            $v = $global:answers.Dequeue(); Write-Host "[pregunta] $Prompt"
            if ($AsSecureString) { return (ConvertTo-SecureString $v -AsPlainText -Force) } else { return $v } }
          $r = Initialize-OrchPostgres
          Write-Output ('JSON:' + (@{ r = $r } | ConvertTo-Json -Compress))
        """, fake)
        r = self._json(res)
        assert r["r"]["engine"] == "postgresql"
        assert res.stdout.count("¿Qué quieres hacer?") == 2  # la contraseña mala vuelve al menú
        assert "Restablecerla" in res.stdout and "Seguir con SQLite" in res.stdout
        pgpass = (tmp_path / "appdata" / "postgresql" / "pgpass.conf").read_text().splitlines()
        assert pgpass == ["db.example.com:5432:*:otro:xyz", "localhost:5432:*:postgres:la-de-siempre",
                          "127.0.0.1:5432:*:postgres:la-de-siempre"]
        assert (tmp_path / "pgstate" / "db").exists()
        assert "la-de-siempre" not in res.stdout

    # --- CA-06: no sabe la contraseña: SQLite con motivo y cómo cambiarlo ---------------------------------------
    def test_ca06_user_chooses_sqlite_or_no_console_and_summary_explains_how_to_switch(self, tmp_path):
        self._state(tmp_path, password="desconocida")
        fake = self._bin(tmp_path)
        res = self._run(tmp_path, """
          function Test-InteractiveConsole { $true }
          function Read-Host { param([string]$Prompt, [switch]$AsSecureString) return '3' }
          $a = Initialize-OrchPostgres
          function Test-InteractiveConsole { $false }
          $b = Initialize-OrchPostgres
          Show-DatabaseSummary $b
          Write-Output ('JSON:' + (@{ a = $a; b = $b } | ConvertTo-Json -Compress))
        """, fake)
        r = self._json(res)
        assert r["a"]["engine"] == "sqlite" and r["a"]["reason"] == "skipped"
        assert r["b"]["engine"] == "sqlite" and r["b"]["reason"] == "auth"
        assert "Base de datos: SQLite, porque PostgreSQL rechazó la contraseña" in res.stdout
        assert "install-windows.ps1" in res.stdout and "-ConfigurePostgres" in res.stdout
        assert not (tmp_path / "appdata" / "postgresql" / "pgpass.conf").exists()

    # --- CA-05: instalación a medias o servidor parado ----------------------------------------------------------
    def test_ca05_server_down_and_missing_database_are_explained_or_completed(self, tmp_path):
        self._state(tmp_path, password="ci-pass")
        fake = self._bin(tmp_path, ready_code=2)
        res = self._run(tmp_path, """
          $r = Initialize-OrchPostgres
          Write-Output ('JSON:' + (@{ r = $r } | ConvertTo-Json -Compress))
        """, fake)
        assert self._json(res)["r"]["reason"] == "no-server"
        # Con credenciales ya configuradas (PGUSER/PGPASSWORD, como en CI) y sin la base: la crea, sin tocar pgpass
        (tmp_path / "fakebin" / "pg_isready").write_text("#!/bin/sh\nexit 0\n")
        res = self._run(tmp_path, """
          $r = Initialize-OrchPostgres
          Write-Output ('JSON:' + (@{ r = $r } | ConvertTo-Json -Compress))
        """, fake, {"PGUSER": "postgres", "PGPASSWORD": "ci-pass"})
        assert self._json(res)["r"]["engine"] == "postgresql"
        assert (tmp_path / "pgstate" / "db").exists() and "Base spec2ship creada" in res.stdout
        assert not (tmp_path / "appdata" / "postgresql" / "pgpass.conf").exists()

    def test_failure_reasons_in_english_and_spanish_and_pgpass_escaping(self, tmp_path):
        fake = self._bin(tmp_path)
        res = self._run(tmp_path, """
          $r = @{
            en_auth = Get-PostgresFailReason 'FATAL:  password authentication failed for user "postgres"'
            es_auth = Get-PostgresFailReason 'FATAL:  la autentificación password falló para el usuario «postgres»'
            nopass  = Get-PostgresFailReason 'fe_sendauth: no password supplied'
            es_role = Get-PostgresFailReason 'FATAL:  el rol «maria» no existe'
            en_role = Get-PostgresFailReason 'FATAL:  role "maria" does not exist'
            down    = Get-PostgresFailReason 'could not connect to server: Connection refused'
            esc     = ConvertTo-PgPassField 'a:b\\c'
          }
          Write-Output ('JSON:' + ($r | ConvertTo-Json -Compress))
        """, fake)
        r = self._json(res)
        assert r == {"en_auth": "auth", "es_auth": "auth", "nopass": "auth", "es_role": "role", "en_role": "role",
                     "down": "no-server", "esc": "a\\:b\\\\c"}

    def test_reset_password_uses_temporary_local_trust_and_restores_pg_hba(self, tmp_path):
        self._state(tmp_path, password="olvidada")
        fake = self._bin(tmp_path)
        data = tmp_path / "PostgreSQL 16" / "data"
        data.mkdir(parents=True)
        hba = data / "pg_hba.conf"
        original = "# TYPE DATABASE USER ADDRESS METHOD\r\nhost all all 127.0.0.1/32 scram-sha-256\r\n"
        hba.write_bytes(original.encode())
        res = self._run(tmp_path, f"""
          function Test-IsAdmin {{ $true }}
          function Get-PostgresService {{ [pscustomobject]@{{ Name = 'postgresql-x64-16'; Status = 'Running' }} }}
          function Get-ItemProperty {{ [pscustomobject]@{{ ImagePath = '"C:\\pg\\pg_ctl.exe" runservice -N "postgresql-x64-16" -D "{data}" -w' }} }}
          $global:restarts = 0
          function Restart-Service {{ $global:restarts++ }}
          $ok = Reset-PostgresPassword '{fake}' "N'ueva"
          Write-Output ('JSON:' + (@{{ ok = $ok; restarts = $global:restarts }} | ConvertTo-Json -Compress))
        """, fake, {"FAKE_HBA": str(hba)})
        r = self._json(res)
        assert r == {"ok": True, "restarts": 2}
        assert hba.read_bytes() == original.encode(), "pg_hba.conf debe quedar exactamente como estaba"
        assert not (data / "pg_hba.conf.s2s-bak").exists()
        assert (tmp_path / "pgstate" / "stdin.sql").read_text().strip() == "ALTER USER postgres WITH PASSWORD 'N''ueva';"
        assert "N'ueva" not in (tmp_path / "pgstate" / "psql-args.log").read_text() + res.stdout

    # --- CA-07: la ventana original tras la elevación UAC --------------------------------------------------------
    def test_ca07_original_window_says_install_continues_in_admin_window(self):
        src = INSTALL_PS1.read_text(encoding="utf-8-sig")
        uac = src[src.index("function Request-UacElevation"):src.index("function Refresh-SessionPath")]
        assert "La instalación continúa en la ventana de Administrador" in uac and "puedes cerrarla" in uac
        assert "-ConfigurePostgres" in uac  # el modo solo-PostgreSQL sobrevive a la elevación

    # --- CA-08: start.ps1 dice por qué usa SQLite y cómo arreglarlo ----------------------------------------------
    @pytest.mark.parametrize("password,db,extra,expected", [
        ("otra", True, {}, "rechazó la contraseña"),
        ("clave", False, {"PGPASSWORD": "clave"}, "falta la base spec2ship"),
        ("clave", True, {"PGUSER": "maria", "PGPASSWORD": "clave"}, "no tiene el usuario «maria»"),
    ])
    def test_ca08_start_ps1_explains_why_sqlite(self, tmp_path, password, db, extra, expected):
        pwsh = _find_pwsh()
        if not pwsh:
            pytest.skip("pwsh no disponible")
        self._state(tmp_path, password=password, db=db)
        fake = self._bin(tmp_path)
        env = _pwsh_env(tmp_path, {"PATH": f"{fake}:/usr/bin:/bin", "APPDATA": str(tmp_path / "appdata"),
                                   "FAKE_PG_STATE": str(tmp_path / "pgstate"), **extra})
        for k in ("PGUSER", "PGPASSWORD", "ORCH_DATABASE_URL", "ORCH_USE_SQLITE"):
            if k not in extra:
                env.pop(k, None)
        res = subprocess.run([pwsh, "-NoProfile", "-File", str(START_PS1), "-DetectDatabaseOnly"],
                             env=env, capture_output=True, text=True, timeout=30)
        assert res.returncode == 0 and res.stdout.strip() == "sqlite"
        assert expected in res.stderr and "-ConfigurePostgres" in res.stderr

    def test_installer_and_start_ps1_still_parse_and_keep_bom(self):
        for p in (INSTALL_PS1, START_PS1):
            assert p.read_bytes().startswith(b"\xef\xbb\xbf")
