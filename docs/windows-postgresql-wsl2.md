# Guía de Instalación y Operación PostgreSQL 16 en Windows + WSL2 (`S2S-081`)

## 1. Prerrequisitos en Windows 11 / Windows 10 (22H2+)
- **Python 3.11+**, **Node.js 20+** y **Git**.
- **PostgreSQL 16** instalado nativamente en Windows (EDB installer / `winget install PostgreSQL.PostgreSQL.16`) **o** dentro de **WSL2 (Ubuntu 22.04/24.04)** exponiendo el puerto `5432` en `127.0.0.1`.

## 2. Preparación de la base de datos `spec2ship`
```powershell
psql -d postgres -c "CREATE DATABASE spec2ship;"
cd $env:USERPROFILE\.ai-orchestrator\app\backend
$env:ORCH_DATABASE_URL = "postgresql+psycopg://localhost:5432/spec2ship"
.\.venv\Scripts\alembic.exe upgrade head
```

## 3. Arranque y Autodetección (`start.ps1`)
`start.ps1` detecta automáticamente `pg_isready` + la base `spec2ship` y establece `ORCH_DATABASE_URL=postgresql+psycopg://localhost:5432/spec2ship` antes de lanzar `uvicorn`.
- Para forzar arranque en modo rollback SQLite: `$env:ORCH_USE_SQLITE = "1"; .\start.ps1`.
- Verificación de salud: `(Invoke-RestMethod http://127.0.0.1:8000/api/health).db_engine` debe devolver `postgresql`.

## 4. Migración desde SQLite y Respaldo
```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; from app.db.migration import migrate_sqlite_to_postgres; print(migrate_sqlite_to_postgres(Path.home()/'.ai-orchestrator/projects/orchestrator.db', 'postgresql+psycopg://localhost:5432/spec2ship', config_path=Path.home()/'.ai-orchestrator/config.json'))"
```
