# Actualiza Spec2Ship Project Assistant en Windows: descarga la última versión de la rama actual, reinstala dependencias,
# recompila el panel y reinicia el backend si estaba corriendo desde esta carpeta. Los datos del usuario no se tocan.
$ErrorActionPreference = 'Stop'
$App = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot '_env.ps1')
Set-Location $App
$before = (Get-Content (Join-Path $App 'VERSION') -ErrorAction SilentlyContinue)
if (git status --porcelain) { Write-Host "✗ Hay cambios sin confirmar en $App; guárdalos o descártalos antes de actualizar."; exit 1 }
# El repositorio se renombró (AI-Orquestor → Spec2Ship-AI-Assistant → Spec2Ship-Project-Assistant): el remoto del
# repositorio oficial se actualiza para no depender de la redirección de GitHub. Conserva el protocolo (https o ssh)
# y el sufijo .git; los forks no se tocan.
$originUrl = try { (& git remote get-url origin 2>$null) } catch { $null }
if ($originUrl -match '^(.*[/:]oniereduardo/)(AI-Orquestor|Spec2Ship-AI-Assistant)(\.git)?$') {
  git remote set-url origin ($Matches[1] + 'Spec2Ship-Project-Assistant' + $Matches[3])
  Write-Host "→ Remoto actualizado: $(git remote get-url origin)"
}
# La actualización desde el panel deja la instalación anclada al tag publicado (sin rama): se vuelve a la rama
# recordada (por defecto main) para que git pull pueda seguir.
& git symbolic-ref --quiet HEAD 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
  $branch = (& git config --get spec2ship.branch 2>$null)
  if (-not $branch) { $branch = 'main' }
  Write-Host "→ La instalación está en la versión publicada $(git describe --tags --always); vuelve a la rama $branch…"
  git checkout --quiet $branch
  if ($LASTEXITCODE -ne 0) { Write-Host "✗ No se pudo volver a la rama $branch."; exit 1 }
}
Write-Host "→ Descargando cambios ($(git rev-parse --abbrev-ref HEAD))…"
git pull --ff-only --quiet
if ($LASTEXITCODE -ne 0) { Write-Host '✗ git pull falló; revisa la conexión o el estado del repositorio.'; exit 1 }
Write-Host '→ Dependencias del backend…'
& (Join-Path $App 'backend\.venv\Scripts\python.exe') -m pip install -q -r (Join-Path $App 'backend\requirements.txt')
Write-Host '→ Dependencias y compilación del panel…'
Push-Location (Join-Path $App 'frontend'); npm ci --no-audit --no-fund --silent; npm run build --silent | Out-Null; Pop-Location
$after = (Get-Content (Join-Path $App 'VERSION') -ErrorAction SilentlyContinue)
$health = Test-OrchHealth
if ($health -and $health.app -and ((Resolve-Path $health.app).Path -eq (Resolve-Path $App).Path)) {
  Write-Host '→ Reiniciando el backend…'
  & (Join-Path $App 'stop.ps1') | Out-Null
  & (Join-Path $App 'start.ps1') | Out-Null
}
Write-Host "✓ Spec2Ship Project Assistant $before → $after"
