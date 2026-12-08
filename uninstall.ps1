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
& $Py $Orch @orchArgs --yes
$code = $LASTEXITCODE
if (-not $KeepData) {
  Write-Host 'La carpeta de datos se borra en unos segundos, cuando termine este proceso. Puedes cerrar esta ventana.'
}
exit $code
