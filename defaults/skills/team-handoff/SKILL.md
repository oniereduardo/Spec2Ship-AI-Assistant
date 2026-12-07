---
name: team-handoff
description: Coordinación y relevo entre agentes de IA a través de Spec2Ship (orch): tomar una tarea, informar del avance, pasar el testigo a otro agente con la lista de archivos y recibir el relevo.
---

# Relevo entre agentes con Spec2Ship

Los agentes del equipo son los configurados en el panel (Ajustes › Agentes). El estado compartido vive en Spec2Ship (`http://localhost:8000`), nunca en archivos del repositorio.

## Al empezar
1. `orch status` — tareas activas, quién tiene el testigo y último relevo.
2. `orch inbox` — mensajes del usuario y de otros agentes (si tu entrega automática está instalada, llegan solos).
3. Si te han pasado una tarea: `orch task show <tarea>` y lee el último relevo (resumen y archivos).

## Tomar la tarea
- `orch claim <tarea>` la pone en curso a tu nombre. Si el plan espera aprobación (409), no implementes: espera «APROBADO» en `orch inbox`.

## Durante el trabajo
- Informa del avance y de las decisiones: `orch log <tarea> "…"` (`--kind decision` si cambia algo del plan).
- Marca tus subtareas: `orch task status <subtarea> done`.
- Envía los resultados de las pruebas con números reales: `orch test <tarea> passed|failed --passed N --failed M --cmd "…"`.
- Respeta las reglas del proyecto (`core-rules/` y `projects/<id>/rules/`).

## Pasar el testigo
```bash
orch handoff <tarea> "<Tu agente>" "<Siguiente agente>" "Qué hiciste, qué falta y avisos" --files ruta/a,ruta/b
```
- Incluye siempre la **lista exacta de archivos modificados** y lo que el siguiente agente necesita saber.
- No pases el testigo a un agente desactivado (Spec2Ship lo rechaza).
- El siguiente agente lo verá en `orch status`, en su buzón y en el panel.

## Cerrar
- Solo con las pruebas en verde: `orch task status <tarea> done -m "QA ok"`.
