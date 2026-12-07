@echo off
REM Lanzador de Spec2Ship Project Assistant para Windows con pre-flight check (CA-06).
REM   start.bat                    arranca el backend en segundo plano
REM   start.bat --dev              arranca backend + servidor Vite (:5173)
REM   start.bat --open             arranca y abre el panel web en el navegador
REM   start.bat --preflight-only   valida install_state.json y herramientas sin arrancar servicios
setlocal EnableExtensions

set "APP=%~dp0"
if not defined ORCH_ROOT set "ORCH_ROOT=%USERPROFILE%\.ai-orchestrator"
if defined ORCH_STATE_DIR (
  set "STATE_FILE=%ORCH_STATE_DIR%\install_state.json"
) else (
  set "STATE_FILE=%LOCALAPPDATA%\orquestador\install_state.json"
)

REM Delegar en start.ps1 cuando PowerShell esté disponible (fuente única de verdad para
REM pre-flight check contra install_state.json, bloqueo por wsl_pending_reboot, limpieza de
REM tarea temporal OrchestratorAutoStart, autodetección de PostgreSQL 16 y puerto en config.json).
where powershell.exe >nul 2>&1
if %ERRORLEVEL%==0 (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%APP%start.ps1" %*
  exit /b %ERRORLEVEL%
)

where pwsh.exe >nul 2>&1
if %ERRORLEVEL%==0 (
  pwsh.exe -NoProfile -File "%APP%start.ps1" %*
  exit /b %ERRORLEVEL%
)

REM Respaldo en cmd.exe puro si PowerShell no estuviera accesible en el PATH
if exist "%STATE_FILE%" (
  findstr /i /c:"\"wsl_pending_reboot\": true" /c:"\"wsl_pending_reboot\":true" "%STATE_FILE%" >nul 2>&1
  if not errorlevel 1 (
    echo.
    echo [AVISO] ARRANQUE BLOQUEADO: WSL 2 requiere reiniciar Windows ^(wsl_pending_reboot=true^).
    echo Reinicia el equipo antes de iniciar Spec2Ship Project Assistant.
    set "CHOICE="
    set /p "CHOICE=Deseas reiniciar Windows ahora? [S/n]: "
    if "%CHOICE%"=="" set "CHOICE=S"
    if /i "%CHOICE%"=="S" goto :DO_REBOOT
    if /i "%CHOICE%"=="SI" goto :DO_REBOOT
    if /i "%CHOICE%"=="Y" goto :DO_REBOOT
    if /i "%CHOICE%"=="YES" goto :DO_REBOOT
    echo Arranque cancelado hasta que se reinicie el sistema.
    exit /b 1
  )
)

echo [ERROR] No se encontro powershell.exe ni pwsh.exe para ejecutar "%APP%start.ps1".
exit /b 1

:DO_REBOOT
echo Reiniciando Windows en 5 segundos...
shutdown /r /t 5 /c "Reinicio requerido para completar WSL 2 antes de iniciar Spec2Ship Project Assistant"
exit /b 0
