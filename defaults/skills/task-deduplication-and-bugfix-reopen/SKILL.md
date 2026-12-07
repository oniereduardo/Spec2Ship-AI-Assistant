---
name: task-deduplication-and-bugfix-reopen
description: Regla global permanente (GLOBAL_TASK_DEDUPLICATION_RULE) de deduplicación, consolidación y reapertura inteligente de tareas en todos los proyectos del orquestador.
triggers:
  - recibir una nueva orientación, solicitud de cambio, ajuste o reporte de fallo del usuario
  - crear, planificar, modificar o reabrir una tarea o subtarea en el tablero
---

# Regla Global: Deduplicación, Consolidación y Reapertura Inteligente de Tareas (`GLOBAL_TASK_DEDUPLICATION_RULE`)

Siempre que el usuario dé una nueva orientación, solicitud de cambio, ajuste o reporte de fallo a un agente en cualquier proyecto, **está estrictamente prohibido crear una tarea nueva de inmediato** (`orch task new` / `POST /api/tasks`). El agente debe ejecutar obligatoriamente este flujo de verificación previa:

---

## 1. Búsqueda Semántica y por Contexto en el Tablero del Proyecto

Consultar todas las tareas del proyecto activo en **todos los estados** (`PLANIFICACIÓN` [`pending`, `planning`], `IMPLEMENTACIÓN` [`in_progress`], `PRUEBAS / QA` [`testing`] y `COMPLETADAS` [`done`]) con `orch tasks` / `GET /api/tasks?project_id=<id>`, evaluando coincidencias por:

- Módulo, componente, vista o archivos afectados.
- Palabras clave del título, objetivo, criterios de aceptación (`CA-XX`) o conversaciones vinculadas.

---

## 2. Evaluación de Coincidencia y Decisión de Acción

### Caso A — Existe una tarea relacionada (abierta, en QA o incluso `COMPLETADA`)

- **NO crear una tarea nueva.** Reutilizar el código de tarea existente (ej. `S2S-024`) para preservar la trazabilidad de commits y reportes QA.
- **Actualizar el estado de la tarea** en el Kanban según el trabajo requerido (`orch task status <TASK-CODE> <estado>`):
  - Si requiere diseño/definición técnica previa → mover a `PLANIFICACIÓN` (`planning`).
  - Si requiere escribir o modificar código → mover a `IMPLEMENTACIÓN` (`in_progress`), reabriéndola si estaba en `COMPLETADAS` (`done`) o `PRUEBAS / QA` (`testing`).
  - Si solo requiere re-ejecutar validaciones → mover a `PRUEBAS / QA` (`testing`).
- **Agregar el cambio como nueva subtarea** dentro del *Plan de Ejecución Atómico* de esa tarea (incrementando el contador total de subtareas, ej. pasando de `10/10` a `10/11`):
  - `[ ] Paso N (Ajuste/Iteración): <descripción técnica de la modificación> -> Validación rápida: <verificación inmediata>`
- Si el cambio introduce un nuevo requisito o corrige un caso borde, añadir también el criterio de aceptación correspondiente (`CA-XX`) en la ficha de la tarea.
- Registrar una nota breve en la conversación/actividad de la tarea (`orch log <TASK-CODE> "…" --kind decision`) indicando el motivo de la reapertura o actualización.

### Caso B — NO existe ninguna tarea relacionada (funcionalidad o épica completamente independiente)

- Crear una tarea nueva con el siguiente código correlativo del proyecto (`orch task new …`), aplicándole desde su creación la estructura completa de `GLOBAL_TASK_PLANNING_STANDARD` (`core-rules/01-task-planning-standard.md`).

---

## 3. Integración con Commits y QA

- Todos los commits derivados de esta actualización deben referenciar el `[<TASK-CODE>]` de la tarea reutilizada (`GLOBAL_COMMIT_STANDARD`, `core-rules/02-commit-standard.md`).
- Al volver a pasar a `PRUEBAS / QA`, se actualizará o generará una nueva revisión del reporte QA (`GLOBAL_QA_REPORT_STANDARD`, `core-rules/03-qa-report-standard.md`) vinculada al mismo código de tarea, reflejando las nuevas subtareas y criterios `CA-XX` verificados.
