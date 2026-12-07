# Instalar Spec2Ship en Windows

Hay dos formas de instalarlo. Elige la que prefieras:

- **[Instalación automática](#instalación-automática):** un solo comando que comprueba los requisitos, te ofrece instalar los que falten y deja todo listo.
- **[Instalación manual](#instalación-manual):** los mismos pasos, uno a uno, para quien quiera controlar cada uno o si el instalador automático falla.

Requisitos: Windows 10 22H2 u 11 y PowerShell 5.1 o superior (viene con Windows). PostgreSQL 16 es opcional: sin él, Spec2Ship usa SQLite (consulta [windows-postgresql-wsl2.md](windows-postgresql-wsl2.md)).

## Instalación automática

Abre **PowerShell** (no hace falta que sea como administrador: si lo necesita, el instalador lo pide) y ejecuta:

```powershell
irm https://raw.githubusercontent.com/oniereduardo/Spec2Ship-Project-Assistant/main/install.ps1 | iex
```

El instalador:

1. Comprueba Python 3.11+, Node.js 18+, Git, PostgreSQL 16 y WSL 2, y te ofrece instalar con `winget` lo que falte, explicando para qué sirve cada cosa.
2. Descarga el código en `%USERPROFILE%\.ai-orchestrator\app` y separa tus datos (configuración, reglas, artefactos y copias) en `%USERPROFILE%\.ai-orchestrator`.
3. Prepara el backend (Python) y compila el panel web.
4. Crea el comando `org` (y `orch`), un acceso directo en el Escritorio y arranca el panel en `http://127.0.0.1:8000`.

Si instalas WSL 2, Windows pide reiniciar: el instalador continúa solo al volver a iniciar sesión.

### Si algo falla

El instalador muestra el error en rojo, dónde está el registro y dos enlaces: uno para [informar del error](https://github.com/oniereduardo/Spec2Ship-Project-Assistant/issues/new?template=error-instalacion.yml) (con el error ya rellenado) y otro a la [instalación manual](#instalación-manual).

Al informar del error, adjunta los registros. Este comando los comprime en el Escritorio:

```powershell
Compress-Archive "$env:USERPROFILE\.ai-orchestrator\logs","$env:LOCALAPPDATA\orquestador\install_state.json" "$env:USERPROFILE\Desktop\spec2ship-logs.zip" -Force
```

| Archivo | Contenido |
| :--- | :--- |
| `logs\install-<fecha>.log` | Todo lo que mostró el instalador (`-admin.log` si se ejecutó como administrador) |
| `logs\ultimo-paso-fallido.log` | Salida completa del paso que falló (`git`, `pip`, `npm`…) |
| `logs\backend.log`, `logs\backend.err.log` | Arranque del backend, si llegó a arrancar |
| `%LOCALAPPDATA%\orquestador\install_state.json` | Qué herramientas eligió instalar y en qué paso se quedó |

Puedes volver a ejecutar el comando cuando quieras: retoma lo que falte y no borra tus datos.

## Instalación manual

Usa **PowerShell** en todos los pasos. Los comandos asumen la carpeta por defecto, `%USERPROFILE%\.ai-orchestrator`.

### 1. Requisitos

Instala lo que no tengas (o descárgalo de [python.org](https://www.python.org/downloads/), [nodejs.org](https://nodejs.org/) y [git-scm.com](https://git-scm.com/download/win)):

```powershell
winget install --id Python.Python.3.12 --exact
winget install --id OpenJS.NodeJS.LTS --exact
winget install --id Git.Git --exact
```

**Cierra y vuelve a abrir PowerShell** para que reconozca los programas nuevos, y comprueba las versiones:

```powershell
py -3 --version     # 3.11 o superior
node --version      # 18 o superior
git --version
```

> Si `py` no existe, usa `python`. Si `python` abre la Microsoft Store, desactiva su alias en *Configuración › Aplicaciones › Configuración avanzada de aplicaciones › Alias de ejecución de aplicaciones*.

### 2. Descargar el código

```powershell
$root = "$env:USERPROFILE\.ai-orchestrator"
git clone https://github.com/oniereduardo/Spec2Ship-Project-Assistant.git "$root\app"
cd "$root\app"
```

### 3. Backend (Python)

```powershell
py -3 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

### 4. Panel web

```powershell
npm --prefix frontend ci --no-audit --no-fund
npm --prefix frontend run build
```

### 5. Arrancar

```powershell
$env:ORCH_ROOT = "$env:USERPROFILE\.ai-orchestrator"
.\start.ps1
```

Abre `http://127.0.0.1:8000`: el asistente de primer uso te guía. Para detenerlo, `.\stop.ps1`.

> Si PowerShell no deja ejecutar scripts, permítelo solo para tu usuario: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 6. Opcional

- **PostgreSQL 16:** créalo y conéctalo siguiendo [windows-postgresql-wsl2.md](windows-postgresql-wsl2.md). `start.ps1` lo detecta solo.
- **Comando `orch` para los agentes:** `backend\.venv\Scripts\python.exe bin\orch <comando>` desde la carpeta `app`. El instalador automático crea además `org.cmd` y `orch.cmd` en `%USERPROFILE%\.ai-orchestrator\bin` y los añade al `PATH`.
- **Actualizar:** `git pull` en la carpeta `app` y repite los pasos 3 y 4.
