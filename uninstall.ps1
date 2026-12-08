# Desinstala Spec2Ship Project Assistant de este equipo (Windows). S2S-114
#   .\uninstall.ps1                  pide confirmación y lo quita todo, también tus datos (%USERPROFILE%\.ai-orchestrator)
#   .\uninstall.ps1 -KeepData        conserva la carpeta de datos (proyectos, tareas, artefactos y copias)
#   .\uninstall.ps1 -DropDatabase    borra también la base spec2ship de PostgreSQL (pide confirmación aparte)
#   .\uninstall.ps1 -DryRun          muestra qué se quitaría sin tocar nada
#   .\uninstall.ps1 -Yes             no pregunta
# Quita también la entrada del PATH, los accesos directos, la tarea programada del instalador, el arranque automático,
# los hooks e instrucciones de los agentes, el MCP de Spec2Ship y los hooks de git de la protección de commits.
# Nunca desinstala Python, Node.js, Git ni PostgreSQL.
param(
  [Alias('keep-data')][switch]$KeepData,
  [Alias('drop-database')][switch]$DropDatabase,
  [Alias('dry-run')][switch]$DryRun,
  [Alias('y')][switch]$Yes,
  [Parameter(ValueFromRemainingArguments = $true)][string[]]$ExtraArgs
)
foreach ($a in @($ExtraArgs)) {
  switch -Regex ($a) {
    '^--?keep-?data$'     { $KeepData = $true }
    '^--?drop-?database$' { $DropDatabase = $true }
    '^--?dry-?run$'       { $DryRun = $true }
    '^--?(yes|y)$'        { $Yes = $true }
    default               { if ($a) { Write-Host "Opción desconocida: $a" -ForegroundColor Yellow; exit 2 } }
  }
}

$App = $PSScriptRoot
. (Join-Path $App 'bin\_env.ps1')
$Py = Join-Path $App 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $Py)) { $Py = 'python' }
$Orch = Join-Path $App 'bin\orch'
$orchArgs = @('uninstall')
if ($KeepData) { $orchArgs += '--keep-data' }

function Test-Yes([string]$Answer) { return ("$Answer".Trim() -match '^(?i)(s|si|sí|y|yes)$') }

if ($DryRun) {
  if ($DropDatabase) { $orchArgs += '--drop-database' }
  & $Py $Orch @orchArgs --dry-run
  exit $LASTEXITCODE
}

if (-not $Yes) {
  $what = if ($KeepData) { "conservando tus datos en $env:ORCH_ROOT" } else { "y BORRAR $env:ORCH_ROOT (proyectos, tareas, artefactos y copias)" }
  if (-not (Test-Yes (Read-Host "¿Desinstalar Spec2Ship de este equipo $what? [s/N]"))) { Write-Host 'Cancelado.'; exit 0 }
  if ($DropDatabase -and -not (Test-Yes (Read-Host '¿Borrar también la base spec2ship de PostgreSQL? No se puede deshacer. [s/N]'))) {
    $DropDatabase = $false
  }
}
if ($DropDatabase) { $orchArgs += '--drop-database' }

Write-Host '→ Deteniendo Spec2Ship…'
& (Join-Path $App 'stop.ps1') *> $null
# Fuera de la carpeta de datos: Windows no deja borrar una carpeta que es el directorio actual de un proceso
Set-Location $env:USERPROFILE
# S2S-121: la carpeta la borra este script (no un proceso aparte) para poder comprobar que no queda nada
$env:ORCH_UNINSTALL_ROOT_BY_CALLER = '1'
& $Py $Orch @orchArgs --yes
$code = $LASTEXITCODE
if ($KeepData -or -not (Test-Path $env:ORCH_ROOT)) { exit $code }

$root = (Resolve-Path $env:ORCH_ROOT).Path.TrimEnd('\')
Write-Host "→ Borrando $root…"
for ($i = 0; $i -lt 30 -and (Test-Path $root); $i++) {
  # Lo que aún se ejecute desde la carpeta (el backend, su Python) bloquea sus archivos
  Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.ProcessId -ne $PID -and (("$($_.ExecutablePath)" -like "$root\*") -or ("$($_.CommandLine)" -like "*$root\*")) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
  if (Test-Path $root) { Start-Sleep -Seconds 1 }
}
if (Test-Path $root) {
  $left = Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue | Select-Object -First 10 -ExpandProperty FullName
  Write-Host "⚠ No se pudo borrar $root. Siguen ahí, seguramente abiertos por otro programa:" -ForegroundColor Yellow
  $left | ForEach-Object { Write-Host "    $_" }
  Write-Host '  Cierra lo que los use (o reinicia) y borra la carpeta a mano.' -ForegroundColor Yellow
  exit 1
}
Write-Host "✓ Carpeta $root borrada"
exit $code
