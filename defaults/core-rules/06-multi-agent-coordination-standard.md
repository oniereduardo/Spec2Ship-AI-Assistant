# 🤝 Estándar Global de Coordinación entre Agentes (`GLOBAL_MULTI_AGENT_COORDINATION_STANDARD`)

> Regla global permanente y obligatoria para **todos los proyectos registrados o futuros**. Define a qué agente llega cada tarea, cómo trabajan varios agentes a la vez sin pisarse y qué pasa con el trabajo de un agente deshabilitado. Complementa `05-task-classification-standard.md` (complejidad, prioridad y rol).

---

## 1. Estados del agente

| Estado | Significa | Recibe tareas |
| :--- | :--- | :--- |
| **Activo** | Habilitado y con actividad en Spec2Ship en los últimos 30 min. | Sí, primero. |
| **Inactivo** | Habilitado, sin actividad reciente. | Solo si no hay ninguno activo; la verá en su siguiente turno. |
| **Deshabilitado** | Desactivado por el usuario en la vista Agentes. | Nunca. Sus tareas sin terminar pasan a otro agente. |

El panel (Agentes) y `GET /api/agents` (`state`) muestran el estado de cada agente.

## 2. Rol requerido y asignación automática

- Cada tarea lleva un **rol requerido** (`required_role`), uno del catálogo de Agentes. Lo eliges al clasificarla (§6 de `05-task-classification-standard.md`): código → `developer`; solo documentación → `docs`; CI, despliegue o instalación → `devops`; solo pruebas o QA → `tester`; diseño de UI → `designer`; investigación o decisión → `researcher` / `architect`.
- **No indiques `--agent` al crear una tarea** salvo que el usuario lo pida: Spec2Ship la asigna sola al crearla o al registrar su plan:
  1. el agente **activo** con ese rol y menos tareas abiertas;
  2. si los que tienen el rol están **inactivos**, el agente **activo disponible** (sin tarea en curso; si no hay, el de menos carga);
  3. si no hay ninguno activo, el **inactivo** con el rol;
  4. si no hay ninguno, queda sin asignar y se avisa.
- La asignación queda en el log de la tarea («Asignada a X: motivo») y el agente recibe un aviso en su buzón (`orch inbox`).
- Una asignación del usuario (panel) o con `--agent` se respeta. El ajuste «Asignar tareas automáticamente» la desactiva.

## 3. Trabajo en paralelo: no modifiques el código de otro agente

- Una tarea en implementación (`in_progress` o `testing`) **reserva sus archivos**: los de su plan (sección 2), los de sus commits, los de sus relevos y los que declares con `orch files claim <TAREA> rutas…`.
- **Antes de modificar un archivo**, compruébalo: `orch files check <rutas…>` (o `orch files locks` para ver todas las reservas de otros agentes). Si está reservado por la tarea de **otro agente**:
  - **no lo modifiques**;
  - coordina con ese agente o con el usuario: `orch ask <TU-TAREA> "Necesito cambiar X, reservado por <TAREA> de <agente>"`, o pide un relevo;
  - o espera a que esa tarea salga de implementación (la reserva se libera sola).
- Si al empezar (`orch claim`) recibes el aviso «Archivo en uso por otro agente», ajusta el orden de tus pasos para no tocar esos archivos hasta resolverlo.
- Si descubres que necesitas un archivo que no estaba en tu plan, resérvalo con `orch files claim` **antes** de editarlo.
- **Hook opcional:** si el usuario activa «Proteger archivos reservados en los commits» (Ajustes, para todos los proyectos), el commit de un archivo reservado por otro agente se bloquea (`orch files check --staged`). Ejecuta tus commits con `ORCH_AGENT="<tu agente>"` para que el hook sepa quién eres. Nunca lo saltes con `--no-verify`.
- Nunca reviertas, reformatees ni «arregles» cambios sin commitear que no sean tuyos: si `git status` muestra archivos modificados que no tocaste, déjalos fuera de tus commits y avisa al usuario.

## 4. Agente deshabilitado: el trabajo no se queda parado

- Al deshabilitar un agente (y al arrancar Spec2Ship), sus tareas sin terminar se reasignan con la regla del §2. Queda un relevo en el log («agente deshabilitado») y el nuevo agente recibe un aviso «Heredas …».
- Si heredas una tarea:
  1. **Verifica su estado** (`orch task show <TAREA>`, su log, sus subtareas, `git status` y los commits de la tarea). Si está incompleta, es tuya: el plan, la aprobación y las reservas de archivos pasan contigo.
  2. **Decide qué hacer primero** entre la heredada y las tuyas con `orch next`, que aplica este orden:
     - mayor **prioridad**;
     - a igual prioridad, mayor **complejidad**;
     - a igual prioridad y complejidad, la tarea **de la que depende la otra** (la que la desbloquea o resuelve lo que la otra necesita);
     - si no hay dependencia entre ellas, la que **ya estaba en curso**;
     - por último, la más antigua.
  3. Registra la decisión: `orch log <TAREA> "Sigo con X antes que Y: …" --kind decision`.
- Si detectas una dependencia que no está registrada («Y necesita lo que hace X»), regístrala en el panel o pídesela al usuario antes de decidir el orden.

## 5. Resumen de comandos

| Para | Comando | Endpoint |
| :--- | :--- | :--- |
| Ver la siguiente tarea y por qué | `orch next [--mine]` | `GET /api/tasks/next` |
| Comprobar archivos antes de editarlos | `orch files check <rutas…>` | `POST /api/tasks/file-locks/check` |
| Reservar archivos para tu tarea | `orch files claim <TAREA> <rutas…>` | `POST /api/tasks/{id}/files` |
| Ver las reservas de otros agentes | `orch files locks [--all]` | `GET /api/tasks/file-locks` |
| Cambiar rol o agente de una tarea | `orch task set <TAREA> --role docs` / `--agent OpenCode` | `PATCH /api/tasks/{id}` |
