---
name: global-workflow-standards
description: Estándares globales obligatorios e independientes del stack para planificar tareas (GLOBAL_TASK_PLANNING_STANDARD), redactar commits atómicos (GLOBAL_COMMIT_STANDARD) y emitir reportes QA estructurados (GLOBAL_QA_REPORT_STANDARD).
triggers:
  - crear, planificar o refactorizar una tarea o subtarea en el tablero
  - crear un commit en cualquier proyecto del orquestador
  - generar, actualizar o exportar un reporte QA en Markdown, PDF o DOCX
---

# Estándares Globales de Flujo de Trabajo (`global-workflow-standards`)

Aplica automáticamente a **todos los proyectos registrados o futuros** del orquestador, sin depender del stack tecnológico.

## 1. Planificación de Tareas (`GLOBAL_TASK_PLANNING_STANDARD`)

Referencia completa: `~/.ai-orchestrator/core-rules/01-task-planning-standard.md`.

Toda tarea nueva o refactorizada debe incluir las 5 secciones sin repetir el nombre del proyecto en título ni ficha:
1. **Ficha de la Tarea:** Código + título orientado a acción, Tipo (`Nueva Funcionalidad` | `Modificación` | `Bugfix` | `Refactor`), Estimación y Prioridad, Objetivo / Valor (máx. 2 líneas), Dependencias / Prerrequisitos.
2. **Alcance Técnico e Impacto:** Archivos a crear/modificar (ruta relativa + responsabilidad) y Fuera de alcance (Out of Scope).
3. **Criterios de Aceptación Verificables:** Condiciones binarias `CA-01 [Flujo Principal]: Dado ..., cuando ..., entonces ....` y `CA-02 [Caso Borde / Error]: Dado ..., cuando ..., entonces ....`.
4. **Plan de Ejecución Atómico (Subtareas):** `[ ] Paso N: <descripción técnica> -> Validación rápida: <verificación inmediata>` sincronizado con el contador `completadas/total`.
5. **Estrategia de Validación:** Pruebas automatizadas a añadir/actualizar y suites que deben pasar antes de `PRUEBAS / QA`.

Comandos `orch`:
```bash
orch task new "Título orientado a acción" -c PRJ-020 --type feature --priority high --hours 4 -d "Objetivo en máx. 2 líneas"
orch task sub PRJ-020 "Paso 1: <descripción técnica>" --validation "<verificación inmediata>"
orch plan PRJ-020 -f plan.md
```

## 2. Estructura de Commits (`GLOBAL_COMMIT_STANDARD`)

Referencia completa: `~/.ai-orchestrator/core-rules/02-commit-standard.md`.

Solo para commits nuevos (prohibido reescribir historial pasado):
```text
<tipo>(<alcance>): [<TASK-CODE>] <resumen imperativo en minúsculas, máx. 72 caracteres>

- <Detalle técnico concreto del cambio realizado: qué se hizo y por qué, no solo qué archivos>
- <Criterio de aceptación cubierto o hallazgo QA resuelto, ej: Cierra CA-01 / Fix QA>
```
Tipos: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `ci`. Un propósito lógico por commit. Todo defecto hallado en QA se corrige con `fix(<alcance>): [<TASK-CODE>] ...` + prueba de regresión. Al pasar a `COMPLETADAS` (`done`), se dispara automáticamente `AUTO_COMMIT_ON_COMPLETE` (`02-commit-standard.md` §4).

## 3. Reportes QA (`GLOBAL_QA_REPORT_STANDARD`)

Referencia completa: `~/.ai-orchestrator/core-rules/03-qa-report-standard.md`.

Todo reporte QA (Markdown, PDF y DOCX) debe contener las 5 secciones:
1. **Encabezado y Resumen Ejecutivo:** Código de Tarea, Fecha, Tipo de Intervención, Entorno de Ejecución, Veredicto (`APROBADO` | `APROBADO CON OBSERVACIONES` | `BLOQUEADO`) y resumen (máx. 3 líneas).
2. **Trazabilidad de Cambios (Código vs. Plan):** Tabla `| Commit | Archivo | Tipo (Nuevo/Modificado/Fix) | Descripción del cambio |`.
3. **Matriz de Pruebas Ejecutadas:** Tabla `| ID / CA | Escenario / Flujo | Precondición / Datos | Resultado Esperado | Estado (PASS/FAIL/SKIP) | Evidencia (Captura / Log) |`.
4. **Hallazgos y Correcciones Aplicadas Durante QA:** Resueltos en el ciclo (obligatorio incluir archivo/líneas, prueba de regresión, commit, **fragmento de código donde se detectó el error** `error_snippet` y **fragmento de la solución aplicada** `fix_snippet`) y Pendientes / Riesgos / Limitaciones de entorno (con `error_snippet` si hay fallo bloqueante en código).
5. **Validación Técnica y Evidencias:** Bloque de código con comandos exactos + salida resumida, listado de evidencias vinculadas a `ID / CA` y **capturas QA incrustadas visualmente** (`![<ID / CA — descripción>](media/<TASK-CODE>/<archivo>.png)`) guardadas en `projects/<id>/artifacts/media/<TASK-CODE>/` o pasadas con `--screenshots`. Deben incluirse en orden secuencial **todas las pantallas, pasos, modales, overlays y estados que intervienen en el flujo implementado o modificado** (nunca solo 1 o 2 capturas parciales); cada captura debe corresponder a la funcionalidad exacta de la tarea, tomarse tras esperar la carga completa (sin esqueletos `.skel`, `cargando…` ni `Conectando…`) y verificarse visualmente antes de adjuntarla.

Comandos `orch`:
```bash
orch test PRJ-020 passed --suite unit --passed 42 --cmd "<comando>" --screenshots ./shot1.png,./shot2.png
orch qa PRJ-020 -f qa-report.json --screenshots ./shot1.png
```

## 4. Artefactos, Nomenclatura y Documentación Viva (`GLOBAL_DOCS_AND_ARTIFACTS_STANDARD`)

Referencia completa: `~/.ai-orchestrator/core-rules/04-docs-and-artifacts-standard.md`.

- **Nomenclatura (`ARTIFACT_NAMING_STANDARD`):** `<task-code>_<tipo>_<nombre-descriptivo>.<ext>` (o `<proj-code>_<tipo>_<nombre-descriptivo>.<ext>` para documentos de proyecto), siempre en minúsculas kebab-case sin espacios ni caracteres especiales.
- **Tipos permitidos:** `cun`, `cus`, `diag-cu`, `diag-seq`, `diag-act`, `diag-er`, `diag-arq`, `qa`, `spec`, `doc`.
- **Nuevas funcionalidades:** antes de pasar a `PRUEBAS / QA` o `COMPLETADAS`, generar `cun`, `cus` y diagramas `diag-*` (`.mmd` + `.png`/`.svg`) y actualizar incrementalmente `<proj-code>_doc_documentacion-general.md` con tabla de historial (`Fecha | Código Tarea | Resumen del Cambio en Lógica de Negocio`).
