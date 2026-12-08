# Contribuir a Spec2Ship Project Assistant / Contributing to Spec2Ship Project Assistant

¡Gracias por tu interés en contribuir! Este proyecto opera bajo **Licenciamiento Dual**: **PolyForm Noncommercial 1.0.0** para la Community Edition ([LICENSE](LICENSE)) y **Licencia Comercial** para uso corporativo y paquetes Enterprise ([LICENSE-COMMERCIAL.md](LICENSE-COMMERCIAL.md)). / Thanks for your interest in contributing! This project uses **Dual Licensing**: **PolyForm Noncommercial 1.0.0** for Community Edition ([LICENSE](LICENSE)) and a **Commercial License** for corporate use and Enterprise packages ([LICENSE-COMMERCIAL.md](LICENSE-COMMERCIAL.md)).

---

## Arquitectura / Architecture

El repositorio separa estrictamente el **código del producto** (`APP_ROOT`) de los **datos del usuario** (`ORCH_ROOT`, por defecto `~/.ai-orchestrator`):

- `backend/` — API modular en FastAPI + SQLAlchemy 2 / PostgreSQL 16 + Alembic (`backend/app/modules/` núcleo Community, `backend/app/enterprise/` frontera comercial, `backend/app/db/`) y pruebas (`backend/tests/`).
- `frontend/` — Panel web Mission Control en React 18 + Vite 6 (`frontend/src/features/` Community, `frontend/src/enterprise/` frontera comercial) y pruebas (`frontend/tests/`).
- `bin/` — Cliente CLI `orch` (solo librería estándar de Python) y scripts auxiliares (`orch-open`, `orch-test`, `orch-update`).
- `defaults/` — Contenido inicial neutro copiado en instalaciones nuevas (nunca sobrescribe archivos existentes).
- `docs/` — Guías de usuario en español e inglés.

> **Importante:** Nunca subas datos personales, nombres de proyectos privados, tokens ni archivos de `ORCH_ROOT` al repositorio.

---

## Entorno de desarrollo / Development setup

Requisitos: **Git**, **Python 3.11+**, **Node.js 18+**.

```bash
git clone https://github.com/oniereduardo/Spec2Ship-Project-Assistant.git
cd Spec2Ship-Project-Assistant

# Backend
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt -r backend/requirements-dev.txt

# Frontend
cd frontend && npm ci && cd ..
```

### Arrancar en desarrollo / Running locally

```bash
# Backend sobre una carpeta de datos temporal (no toca tus datos reales)
ORCH_ROOT=/tmp/orch-dev ORCH_PORT=8001 backend/.venv/bin/uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8001

# Frontend (Vite con hot reload apuntando al backend)
VITE_API_URL=http://127.0.0.1:8001 npm --prefix frontend run dev
```

---

## Pruebas obligatorias / Running tests

Antes de abrir un Pull Request, ejecuta toda la suite y la compilación de producción:

```bash
./bin/orch-test
npm --prefix frontend run build
```

La suite valida automáticamente:
1. **Backend (`pytest`):** API, seguridad loopback/Bearer, analizadores, hooks, instrucciones, arranque automático, papelera, copias de seguridad, compatibilidad multiplataforma y recorrido completo de usuario nuevo.
2. **Errores en inglés (`test_errors_i18n.py`):** todo `HTTPException` / `ValueError` nuevo en español debe tener su traducción en `backend/app/errors_i18n.py`.
3. **Interfaz en inglés (`frontend/tests/i18n-en.test.mjs`):** todo texto nuevo de interfaz debe usar `useT()` (`L(es, en)` o `t(...)`) y pasar el escaneo en `language: 'en'`.
4. **Tamaño del bundle:** el chunk principal compilado (`frontend/dist/assets/index-*.js`) debe mantenerse por debajo de 500 KB (usa carga diferida con `React.lazy` para vistas nuevas).

---

## Cómo añadir un analizador declarativo / Adding a declarative analyzer

Los analizadores declarativos viven en `backend/app/analyzers/<id>.json` (documentados en `backend/app/services/analyzers.py`). Para añadir soporte para un nuevo lenguaje o framework:

1. Crea `backend/app/analyzers/<id>.json` con `id`, `name`, `priority`, `detect`, `strategy`, `roots`, `extensions`, `imports` y opcionalmente `layers` / `endpoints`.
2. Añade un caso de prueba con un proyecto mínimo en `backend/tests/test_analyzers.py`.
3. Verifica que no desplaza por prioridad a frameworks más específicos (p. ej. `spring-boot` tiene mayor prioridad que `java` genérico).

---

## Flujo de Pull Requests / PR guidelines

1. Crea una rama desde `dev` (`git checkout -b feat/mi-mejora dev`).
2. Mantén los commits pequeños, descriptivos y con prefijo convencional (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `ci:`).
3. Asegúrate de que el CI pase en **Ubuntu, macOS y Windows** y que `README.md` / `README.en.md` reflejen cualquier cambio visible.
