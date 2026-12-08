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
        catch = text[text.index("    Install-Orch\n    $global:LASTEXITCODE = 0"):]
        assert "Show-InstallHelp $_.Exception.Message" in catch.split("} finally {")[0]

    def test_manual_guide_anchor_exists(self):
        guide = (APP_ROOT / "docs" / "windows-install.md").read_text(encoding="utf-8")
        assert "\n## Instalación manual\n" in guide and "\n## Instalación automática\n" in guide
