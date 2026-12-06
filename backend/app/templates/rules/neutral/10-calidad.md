# Calidad mínima

- Cada cambio de comportamiento va acompañado de pruebas que lo cubran.
- Toda tarea nueva o refactorizada sigue `GLOBAL_TASK_PLANNING_STANDARD` (`core-rules/01-task-planning-standard.md`).
- Antes de pasar a «Testing / QA» ejecuta las pruebas, envía el resultado con `orch test` y emite el reporte bajo `GLOBAL_QA_REPORT_STANDARD` (`core-rules/03-qa-report-standard.md`).
- Textos para el usuario: cortos, claros y sin jerga técnica.
- Todo commit nuevo es atómico y sigue `GLOBAL_COMMIT_STANDARD` (`core-rules/02-commit-standard.md`): `<tipo>(<alcance>): [<TASK-CODE>] <resumen imperativo en minúsculas, máx. 72 caracteres>`. Prohibido reescribir historial previo.
