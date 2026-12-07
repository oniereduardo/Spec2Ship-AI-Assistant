# Protocolo de trabajo con el orquestador

Reglas para cualquier agente de IA que trabaje en estos proyectos.

## Antes de empezar
1. Revisa tu buzón: `orch inbox`. Atiende lo que te pida el usuario antes de seguir.
2. Consulta el estado: `orch status` y `orch tasks`.

## Ciclo de una tarea
| Paso | Comando |
| --- | --- |
| Verificar/reutilizar o crear tarea (`GLOBAL_TASK_DEDUPLICATION_RULE`) | `orch tasks` → `orch task sub` / `orch task new "…"` · `orch claim <tarea>` |
| Proponer el plan | `orch plan <tarea>` (si requiere aprobación, espera «APROBADO» en `orch inbox`) |
| Registrar avances | `orch log <tarea> "…"` |
| Enviar resultados de tests | `orch test <tarea> passed --passed N` |
| Pasar el testigo a otro agente | `orch handoff <tarea> <de> <a> "resumen"` |

## Reglas
- Aplica siempre los tres estándares globales permanentes: `GLOBAL_TASK_PLANNING_STANDARD` (`01-task-planning-standard.md`), `GLOBAL_COMMIT_STANDARD` (`02-commit-standard.md`) y `GLOBAL_QA_REPORT_STANDARD` (`03-qa-report-standard.md`).
- No asumas decisiones de diseño: pregunta con `orch ask <tarea> "…"`.
- Al pasar una tarea a `COMPLETADAS` (`done`), ejecuta automáticamente el cierre en Git según `AUTO_COMMIT_ON_COMPLETE` (`02-commit-standard.md`); no hagas `git push` sin que el usuario lo pida.
- Nunca copies secretos (tokens, contraseñas, `.env`) a reglas, artefactos ni mensajes.
- Los informes y planes que te pidan se guardan con `orch artifact save`.
