# Spec2Ship Project Assistant - Windows installer bootstrap (PowerShell 5.1+ / 7+).
#
# Usage:
#   irm https://raw.githubusercontent.com/oniereduardo/Spec2Ship-Project-Assistant/main/install.ps1 | iex
#   .\install.ps1 [-Resume | --resume] [-WhatIf | --what-if] [-NoStart | --no-start] [-NoPause | --no-pause] [-NoPath | --no-path] [-Branch main]
#
# This file must stay ASCII-only and without a UTF-8 BOM: "irm | iex" receives the BOM as a visible character
# and breaks the first line and the param() block. The real installer, scripts/install-windows.ps1, needs the
# BOM so Windows PowerShell 5.1 reads its accented text correctly, so it always runs as a file:
#   - from a clone: the local scripts/install-windows.ps1;
#   - from "irm | iex": it is downloaded byte-for-byte to %LOCALAPPDATA%\orquestador\installer\ and run from there
#     (the same path is reused by the UAC relaunch and by the resume task after a WSL reboot).
#
# Optional environment variables (besides the installer's own, see scripts/install-windows.ps1):
#   ORCH_BRANCH          branch to download the installer from (default main)
#   ORCH_INSTALLER_URL   URL or local path of install-windows.ps1 (tests and CI)

& {
  $ErrorActionPreference = 'Stop'
  $fromFile = -not [string]::IsNullOrEmpty($PSCommandPath)
  $local = if ($fromFile) { Join-Path (Split-Path -Parent $PSCommandPath) 'scripts\install-windows.ps1' } else { '' }

  if ($local -and (Test-Path -LiteralPath $local)) {
    & $local @args
    return
  }

  $branch = if ($env:ORCH_BRANCH) { $env:ORCH_BRANCH } else { 'main' }
  $source = if ($env:ORCH_INSTALLER_URL) { $env:ORCH_INSTALLER_URL } else {
    "https://raw.githubusercontent.com/oniereduardo/Spec2Ship-Project-Assistant/$branch/scripts/install-windows.ps1"
  }
  $stateDir = if ($env:ORCH_STATE_DIR) { $env:ORCH_STATE_DIR }
              elseif ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'orquestador' }
              else { Join-Path $HOME '.local/state/orquestador' }
  $dir = Join-Path $stateDir 'installer'
  $target = Join-Path $dir 'install-windows.ps1'
  $partial = "$target.download"
  New-Item -ItemType Directory -Force -Path $dir | Out-Null

  Write-Host "Spec2Ship: descargando el instalador desde $source"
  try {
    if (Test-Path -LiteralPath $source) {
      Copy-Item -LiteralPath $source -Destination $partial -Force
    } else {
      try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }
      Invoke-WebRequest -Uri $source -OutFile $partial -UseBasicParsing
    }
    # Basic integrity check before replacing the previous copy
    $text = [IO.File]::ReadAllText($partial)
    if ($text.Length -lt 2000 -or $text -notmatch 'Spec2Ship') { throw "el archivo descargado de $source no es el instalador de Spec2Ship" }
    Move-Item -LiteralPath $partial -Destination $target -Force
  } catch {
    Remove-Item -LiteralPath $partial -Force -ErrorAction SilentlyContinue
    # Solo ASCII en este archivo: sin tildes y con la URL de la guia ya codificada
    Write-Host "x No se pudo descargar el instalador: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host '  Comprueba la conexion a internet (o la VPN/proxy) y vuelve a ejecutar el comando.' -ForegroundColor Yellow
    Write-Host '  Informar del error: https://github.com/oniereduardo/Spec2Ship-Project-Assistant/issues/new?template=error-instalacion.yml'
    Write-Host '  Instalacion manual: https://github.com/oniereduardo/Spec2Ship-Project-Assistant/blob/main/docs/windows-install.md#instalaci%C3%B3n-manual'
    $global:LASTEXITCODE = 1
    return
  }

  # Run from "irm | iex": the installer must not close this window when it finishes or fails
  $env:ORCH_BOOTSTRAP_PIPED = if ($fromFile) { '0' } else { '1' }
  try {
    & $target @args
  } finally {
    Remove-Item Env:\ORCH_BOOTSTRAP_PIPED -ErrorAction SilentlyContinue
  }
} @args

# From a file (.\install.ps1, CI) propagate the exit code; from "irm | iex" never call exit (it would close the window)
if ($PSCommandPath -and $LASTEXITCODE) { exit $LASTEXITCODE }
