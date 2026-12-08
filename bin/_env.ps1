# Variables comunes de los scripts de Spec2Ship Project Assistant en Windows (se carga con «. _env.ps1»).
#   ORCH_ROOT  carpeta de datos (por defecto %USERPROFILE%\.ai-orchestrator)
#   ORCH_PORT  puerto del backend: variable de entorno, «port» en config.json o 8000
if (-not $env:ORCH_ROOT) { $env:ORCH_ROOT = Join-Path $env:USERPROFILE '.ai-orchestrator' }
if (-not $env:ORCH_PORT) {
  $env:ORCH_PORT = '8000'
  $cfg = Join-Path $env:ORCH_ROOT 'config.json'
  if (Test-Path $cfg) {
    try { $p = (Get-Content -Raw -Encoding UTF8 $cfg | ConvertFrom-Json).port; if ($p) { $env:ORCH_PORT = [string]$p } } catch { }
  }
}
$OrchApi = if ($env:ORCH_API) { $env:ORCH_API } else { "http://127.0.0.1:$($env:ORCH_PORT)" }

function Test-OrchHealth([int]$TimeoutSec = 2) {
  try { Invoke-RestMethod -Uri "$OrchApi/api/health" -TimeoutSec $TimeoutSec -ErrorAction Stop } catch { $null }
}
