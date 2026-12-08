# Protocolo de trabajo con Spec2Ship

Reglas para cualquier agente de IA que trabaje en estos proyectos.

## Antes de empezar
1. Revisa tu buzón: `orch inbox`. Atiende lo que te pida el usuario antes de seguir.
2. Consulta el estado: `orch status` y `orch tasks`.

## Ciclo de una tarea
| Paso | Comando |
| --- | --- |
| Crear o tomar la tarea | `orch task new "…"` · `orch claim <tarea>` |
| Proponer el plan | `orch plan <tarea>` (si requiere aprobación, espera «APROBADO» en `orch inbox`) |
| Registrar avances | `orch log <tarea> "…"` |
| Enviar resultados de tests | `orch test <tarea> passed --passed N` |
| Pasar el testigo a otro agente | `orch handoff <tarea> <de> <a> "resumen"` |

## Reglas
- No asumas decisiones de diseño: pregunta con `orch ask <tarea> "…"`.
- No hagas commits ni push sin que el usuario lo pida.
- Nunca copies secretos (tokens, contraseñas, `.env`) a reglas, artefactos ni mensajes.
- Los informes y planes que te pidan se guardan con `orch artifact save`.
