# Spec2Ship con PostgreSQL 16 en Windows (nativo y WSL2) · `S2S-081`

Spec2Ship guarda sus datos en PostgreSQL 16 si lo encuentra al arrancar y, si no, sigue con SQLite. Esta guía explica cómo preparar PostgreSQL en Windows, cómo comprobar qué base usa, cómo hacer copias y restaurarlas, y qué validar en una máquina limpia.

## 1. Requisitos

- Windows 10 22H2 o Windows 11, con **Python 3.11+**, **Node.js 20+** y **Git** (los instala `install.ps1`; para hacerlo a mano, consulta [windows-install.md](windows-install.md)).
- **PostgreSQL 16** con una de estas dos opciones:
  - **Nativo:** instalador de EDB o `winget install PostgreSQL.PostgreSQL.16`. No hace falta añadirlo al PATH: `start.ps1` lo busca en `C:\Program Files\PostgreSQL\<versión>\bin`.
  - **WSL2 (Ubuntu 22.04/24.04):** `sudo apt install postgresql-16` y el puerto `5432` accesible desde Windows en `127.0.0.1`. Con WSL2 en modo NAT, `localhost` se reenvía solo. Necesitarás también las herramientas cliente en Windows (`psql`, `pg_isready`, `pg_dump`): instálalas con el instalador de EDB marcando solo «Command Line Tools».

## 2. Credenciales

**Si instalas PostgreSQL con el instalador de Spec2Ship, no tienes que hacer nada de esta sección ni de la siguiente:** el instalador guarda la contraseña y crea la base. Si PostgreSQL ya estaba instalado, ejecuta `install-windows.ps1 -ConfigurePostgres` ([cómo](windows-install.md#pasar-a-postgresql-más-tarde-o-reparar-una-instalación-a-medias)). Lo que sigue es para hacerlo a mano.

Spec2Ship se conecta a `postgresql://localhost:5432/spec2ship` sin escribir usuario ni contraseña en ningún archivo. Las toma de lo que use PostgreSQL por defecto (`libpq`). Elige una de estas opciones:

- **Variables de usuario de Windows** (recomendado): `PGUSER=postgres` y `PGPASSWORD=<tu contraseña>`.
  ```powershell
  [Environment]::SetEnvironmentVariable('PGUSER', 'postgres', 'User')
  [Environment]::SetEnvironmentVariable('PGPASSWORD', '<contraseña>', 'User')
  ```
- **Archivo `pgpass.conf`** en `%APPDATA%\postgresql\pgpass.conf`, con una línea `localhost:5432:*:postgres:<contraseña>`.

Sin credenciales válidas, `start.ps1` **no se bloquea**: arranca con SQLite y avisa en amarillo del motivo concreto (servicio parado, contraseña rechazada o sin guardar, usuario inexistente o falta la base `spec2ship`) y del comando que lo arregla.

## 3. Crear la base `spec2ship`

```powershell
$pg = 'C:\Program Files\PostgreSQL\16\bin'
& "$pg\psql.exe" -w -d postgres -c "CREATE DATABASE spec2ship;"
```

El backend crea las tablas la primera vez que arranca.

## 4. Arranque y diagnóstico

```powershell
cd $env:USERPROFILE\.ai-orchestrator\app
.\start.ps1 -DetectDatabaseOnly     # «postgresql postgresql+psycopg://localhost:5432/spec2ship» o «sqlite»
.\start.ps1
(Invoke-RestMethod http://127.0.0.1:8000/api/health).db_engine   # debe ser «postgresql»
```

- Para forzar SQLite (rollback): `$env:ORCH_USE_SQLITE = '1'; .\start.ps1`.
- Para usar otra base u otro host, define `ORCH_DATABASE_URL` antes de arrancar.

## 5. Migrar datos desde SQLite

El instalador (y `install-windows.ps1 -ConfigurePostgres`) te lo ofrece solo cuando tus datos están en SQLite y la base `spec2ship` de PostgreSQL está vacía. Para hacerlo a mano:

```powershell
cd $env:USERPROFILE\.ai-orchestrator\app\backend
.\.venv\Scripts\python.exe -m app.db.migration migrate --sqlite "$env:USERPROFILE\.ai-orchestrator\projects\orchestrator.db" --pg postgresql+psycopg://localhost:5432/spec2ship --config "$env:USERPROFILE\.ai-orchestrator\config.json"
```

## 6. Copias de seguridad y restauración

- Spec2Ship hace una copia diaria al arrancar y otra cuando la pides desde Ajustes. Con PostgreSQL usa `pg_dump` y deja `orchestrator.pg.sql` en `~\.ai-orchestrator\backups\<fecha>\`.
- Si falta `pg_dump` o falla, **no se guarda la copia** (para no desplazar a las buenas). La copia manual muestra el motivo y la diaria lo deja en el log.
- **Restaurar** en una base vacía:
  ```powershell
  $pg = 'C:\Program Files\PostgreSQL\16\bin'
  .\stop.ps1
  & "$pg\psql.exe" -w -d postgres -c "DROP DATABASE IF EXISTS spec2ship WITH (FORCE);" -c "CREATE DATABASE spec2ship;"
  & "$pg\psql.exe" -w -v ON_ERROR_STOP=1 -d spec2ship -f "$env:USERPROFILE\.ai-orchestrator\backups\<fecha>\orchestrator.pg.sql"
  .\start.ps1
  ```

## 7. Validación automática (CI)

El workflow `.github/workflows/windows-postgres.yml` repite estos pasos en `windows-latest` con PostgreSQL 16 nativo, sin PostgreSQL en el PATH: instalación, autodetección, arranque con `db_engine=postgresql`, copia con `pg_dump`, restauración en una base nueva y suite `pytest` sobre PostgreSQL. **No cubre WSL2**, porque los runners de GitHub no permiten virtualización anidada.

## 8. Checklist manual en una máquina limpia (WSL2)

Adjunta una captura o la salida de consola de cada paso a la tarea `S2S-081`.

| # | Paso | Resultado esperado |
| :-- | :--- | :--- |
| 1 | `irm …/install.ps1 \| iex` en Windows sin Python, Node ni Git | El instalador los propone, los instala y termina sin errores |
| 2 | PostgreSQL 16 en WSL2 + herramientas cliente en Windows + `PGUSER`/`PGPASSWORD` | `pg_isready` desde PowerShell responde «accepting connections» |
| 3 | `CREATE DATABASE spec2ship` (§3) | Base creada |
| 4 | `.\start.ps1 -DetectDatabaseOnly` | `postgresql postgresql+psycopg://localhost:5432/spec2ship` |
| 5 | `.\start.ps1` y `/api/health` | `db_engine: postgresql` |
| 6 | Migración desde SQLite (§5) si había datos | Proyectos y tareas visibles en el panel |
| 7 | Ajustes › Copias › Crear copia | Carpeta nueva con `orchestrator.pg.sql` |
| 8 | Restaurar (§6) en una base vacía | El panel muestra los mismos proyectos |
| 9 | `PGPASSWORD` incorrecta y `.\start.ps1` | Aviso amarillo, arranca con SQLite y no se cuelga |
| 10 | Windows PowerShell 5.1 (`powershell.exe .\start.ps1`) | Mensajes con tildes correctas y sin errores |
