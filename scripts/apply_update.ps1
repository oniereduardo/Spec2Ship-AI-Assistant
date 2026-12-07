param(
  [Parameter(Mandatory=$true)][string]$AppRoot,
  [Parameter(Mandatory=$true)][string]$OrchRoot,
  [Parameter(Mandatory=$true)][string]$Tag,
  [string]$OldPid = ""
)
$ErrorActionPreference = "Stop"
$StateFile = Join-Path $OrchRoot "update_state.json"

function Set-UpdateState([string]$Status, [int]$Progress, [string]$Step, [string]$Err = "") {
  $data = @{}
  if (Test-Path $StateFile) {
    # «ConvertFrom-Json -AsHashtable» solo existe en PowerShell 6+; Windows PowerShell 5.1 usa este equivalente.
    try { $obj = Get-Content $StateFile -Raw | ConvertFrom-Json } catch { $obj = $null }
    if ($obj) { foreach ($p in $obj.PSObject.Properties) { $data[$p.Name] = $p.Value } }
  }
  $data["status"] = $Status
  $data["progress"] = $Progress
  $data["step"] = $Step
  if ($Err) { $data["error"] = $Err }
  $log = @()
  if ($data.ContainsKey("steps_log") -and $data["steps_log"]) { $log = @($data["steps_log"]) }
  if ($Step -and ($log.Count -eq 0 -or $log[-1] -ne $Step)) { $log += $Step }
  $data["steps_log"] = $log
  # Sin BOM: el backend (Python) lee el estado como UTF-8 puro.
  [System.IO.File]::WriteAllText($StateFile, ($data | ConvertTo-Json -Depth 6), (New-Object System.Text.UTF8Encoding($false)))
}

try {
  Set-Location $AppRoot
  Set-UpdateState "applying" 25 "Aplicando archivos de la versión $Tag…"
  git checkout --detach --force "refs/tags/$Tag"

  Set-UpdateState "applying" 50 "Actualizando dependencias del backend…"
  $pip = Join-Path $AppRoot "backend\.venv\Scripts\pip.exe"
  if (Test-Path $pip) {
    & $pip install -q -r (Join-Path $AppRoot "backend\requirements.txt")
  }

  $fe = Join-Path $AppRoot "frontend"
  if ((Test-Path $fe) -and (Get-Command npm -ErrorAction SilentlyContinue)) {
    Set-UpdateState "applying" 75 "Compilando interfaz web…"
    Set-Location $fe
    if (-not (Test-Path "node_modules")) { npm install --no-audit --no-fund | Out-Null }
    npm run build | Out-Null
    Set-Location $AppRoot
  }

  Set-UpdateState "restarting" 92 "Reiniciando servidor del orquestador…"
  Start-Sleep -Milliseconds 600
  if ($OldPid) {
    Stop-Process -Id ([int]$OldPid) -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
  }
  Set-UpdateState "up_to_date" 100 "Actualización completada"
  & (Join-Path $AppRoot "start.ps1")
} catch {
  Set-UpdateState "error" 0 "Error al aplicar la actualización" $_.Exception.Message
  exit 1
}
