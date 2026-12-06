# Arranca el backend de Spec2Ship AI Assistant en segundo plano (Windows). Sirve también el panel compilado.
#   .\start.ps1          solo backend → http://127.0.0.1:$env:ORCH_PORT (por defecto 8000)
#   .\start.ps1 -Dev     además el servidor de desarrollo del panel (Vite, :5173)
param([switch]$Dev, [switch]$Api)
$ErrorActionPreference = 'Stop'
$App = $PSScriptRoot
. (Join-Path $App 'bin\_env.ps1')
$Logs = Join-Path $env:ORCH_ROOT 'logs'; New-Item -ItemType Directory -Force -Path $Logs | Out-Null

$Backend = Join-Path $App 'backend'
$Uvicorn = Join-Path $Backend '.venv\Scripts\uvicorn.exe'
if (-not (Test-Path $Uvicorn)) {
  Write-Host '→ Creando entorno Python…'
  $py = if (Get-Command py -ErrorAction SilentlyContinue) { 'py' } else { 'python' }
  & $py -m venv (Join-Path $Backend '.venv')
  & (Join-Path $Backend '.venv\Scripts\python.exe') -m pip install -q -r (Join-Path $Backend 'requirements.txt')
}
if (-not (Test-Path $Uvicorn)) { throw "No se encontró $Uvicorn. Vuelve a ejecutar el instalador." }

if (-not $env:ORCH_USE_SQLITE -and -not $env:ORCH_DATABASE_URL) {
  $pgReady = Get-Command pg_isready -ErrorAction SilentlyContinue
  $psqlBin = Get-Command psql -ErrorAction SilentlyContinue
  if ($pgReady -and $psqlBin) {
    & pg_isready -q 2>$null
    if ($LASTEXITCODE -eq 0) {
      $hasDb = (& psql -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='spec2ship'" 2>$null)
      if ($hasDb -match '1') {
        $env:ORCH_DATABASE_URL = 'postgresql+psycopg://localhost:5432/spec2ship'
      }
    }
  }
}

if (Test-OrchHealth) {
  Write-Host "• Backend ya escuchando en :$($env:ORCH_PORT)"
} else {
  $proc = Start-Process -WindowStyle Hidden -PassThru -FilePath $Uvicorn `
    -ArgumentList 'app.main:app', '--host', '127.0.0.1', '--port', $env:ORCH_PORT, '--timeout-graceful-shutdown', '3' `
    -WorkingDirectory $Backend -RedirectStandardOutput (Join-Path $Logs 'backend.log') -RedirectStandardError (Join-Path $Logs 'backend.err.log')
  Set-Content -Path (Join-Path $Logs 'backend.pid') -Value $proc.Id
  Write-Host "✓ Backend  → http://127.0.0.1:$($env:ORCH_PORT)  (docs: /docs)"
}

if ($Dev) {
  Push-Location (Join-Path $App 'frontend')
  if (-not (Test-Path 'node_modules')) { npm install --no-audit --no-fund | Out-Null }
  $fe = Start-Process -WindowStyle Hidden -PassThru -FilePath 'cmd.exe' -ArgumentList '/c', 'npm run dev' `
    -RedirectStandardOutput (Join-Path $Logs 'frontend.log') -RedirectStandardError (Join-Path $Logs 'frontend.err.log')
  Set-Content -Path (Join-Path $Logs 'frontend.pid') -Value $fe.Id
  Pop-Location
  Write-Host '✓ Frontend → http://localhost:5173'
}

# En un Windows lento (antivirus, primera importación de FastAPI) 10 s no bastan: se espera hasta 60 s.
$sw = [System.Diagnostics.Stopwatch]::StartNew()
while ($sw.Elapsed.TotalSeconds -lt 60) {
  if (Test-OrchHealth 1) { break }
  Start-Sleep -Milliseconds 1000
}
if (Test-OrchHealth) {
  Write-Host '✓ API saludable'
} else {
  $ErrLog = Join-Path $Logs 'backend.err.log'
  if (Test-Path $ErrLog) {
    Write-Host '--- últimas líneas de backend.err.log ---'
    Get-Content $ErrLog -Tail 25 | ForEach-Object { Write-Host $_ }
  }
  # «throw» en vez de «exit»: si el instalador invoca este script, no cierra la consola del usuario.
  throw "La API no respondió en 60 s; revisa $ErrLog"
}
