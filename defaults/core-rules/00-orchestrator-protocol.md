# 🛰️ Protocolo del Orquestador Global (API local)

> La fuente de verdad es el backend `http://localhost:8000` y la carpeta `~/.ai-orchestrator/`.

Agentes: los que el usuario configuró en el panel (Ajustes › Agentes o `GET /api/agents/config`).
Usa siempre tu nombre tal cual aparece allí, en `ORCH_AGENT`.

---

## 1. Al empezar cualquier tarea

1. **Backend arriba.** `curl -fsS localhost:8000/api/health`. Si falla, ejecuta `~/.ai-orchestrator/start.sh --api`.
   Si sigue sin responder, avisa al usuario y no inventes el estado.
2. **Estado del equipo y buzón.** `orch status` y **`orch inbox`**: lee
   las instrucciones, respuestas, aprobaciones o cambios pedidos por el usuario **antes de seguir trabajando**.
   Si te pregunta algo, contesta con `orch reply <id> "…"`; si necesitas una decisión suya, `orch ask <tarea> "…"`.
   Si tu herramienta tiene la entrega automática instalada (Ajustes › Agentes), los mensajes aparecen solos en tu
   contexto como «📬 Mensajes del usuario…» y ya quedan marcados como leídos.
   Si el usuario te pide «revisa tu buzón del orquestador», ejecuta `orch inbox`.
3. **Proyecto.** `orch` lo detecta por el directorio actual. Si el repo no está registrado, regístralo desde
   el panel (Ajustes → Añadir proyecto) o con:
   `curl -X POST localhost:8000/api/projects -H 'content-type: application/json' -H 'X-Orchestrator-Client: curl' -H "Authorization: Bearer $(python3 -c "import json,os;print(json.load(open(os.path.expanduser('~/.ai-orchestrator/config.json')))['token'])")" -d '{"name":"<Nombre>","path":"<ruta absoluta>"}'`.
4. **Map-First.** Lee `~/.ai-orchestrator/projects/<id>/context/PROJECT_MAP.md` antes de abrir código.
   Prohibido explorar a ciegas (`glob`, `find`, escaneos recursivos). Si falta o está desactualizado: `orch map`.
5. **Reglas y skills.** Carga, en este orden (lo posterior prevalece):
   - `~/.ai-orchestrator/core-rules/*.md` — incluye obligatoriamente `01-task-planning-standard.md` (`GLOBAL_TASK_PLANNING_STANDARD`), `02-commit-standard.md` (`GLOBAL_COMMIT_STANDARD`), `03-qa-report-standard.md` (`GLOBAL_QA_REPORT_STANDARD`) y la de tu herramienta (`claude-code.md`, `antigravity.md`, `opencode.md`…).
   - `~/.ai-orchestrator/projects/<id>/rules/*.md` (diferencias propias del proyecto).
   - Skills: `~/.ai-orchestrator/skills/` (incluyendo `global-workflow-standards`) y overrides en `~/.ai-orchestrator/projects/<id>/skills/`.
     Inventario con disparadores: `GET /api/skills`.

## 2. Ciclo de vida de una tarea (repórtalo SIEMPRE, en el momento)

Estados: `pending` → `planning` → `in_progress` → `testing` → `done`.

| Momento | Comando `orch` | Endpoint |
| :--- | :--- | :--- |
| Verificar/reutilizar o crear tarea (`GLOBAL_TASK_DEDUPLICATION_RULE`: `skills/task-deduplication-and-bugfix-reopen/SKILL.md`) | `orch tasks` → reabrir/añadir subtarea o `orch task new "Título" -c WEB-050 --priority high` | `GET/POST /api/tasks` |
| Plan de implementación (pasa a `planning`) | `orch plan WEB-050 -f plan.md` | `POST /api/tasks/{id}/plan` |
| **Esperar aprobación** (si el plan la requiere) | `orch inbox` hasta ver «APROBADO» o «CAMBIOS PEDIDOS» | `GET /api/inbox?agent=…` |
| Subtareas por agente | `orch task sub WEB-050 "Capa de datos" --agent "<Agente>"` | `POST /api/tasks/{id}/subtasks` |
| Tomar la tarea (pasa a `in_progress`) | `orch claim WEB-050` | `POST /api/actions/claim` |
| Avance, decisión o bloqueo | `orch log WEB-050 "…" --kind decision` | `POST /api/tasks/{id}/logs` |
| Subtarea terminada | `orch task status <id-subtarea> done` | `PATCH /api/tasks/{id}` |
| Resultado de las pruebas | `orch test WEB-050 passed --suite unit --passed 42 --cmd "npm test"` | `POST /api/tasks/{id}/tests` |
| Relevo a otro agente | `orch handoff WEB-050 "<Tu agente>" "<Siguiente agente>" "Resumen" --files a.ts,b.ts` | `POST /api/actions/handoff` |
| Cierre → `COMPLETADAS` (`done`, tras QA verde · dispara `AUTO_COMMIT_ON_COMPLETE`) | `git status` → `git add` + `git commit` (`02-commit-standard.md` §4) → `orch task status WEB-050 done -m "QA ok" --files a.ts,b.ts --commits <hash>` | `PATCH /api/tasks/{id}` |

Reglas:
- **Estándares globales obligatorios (en todos los proyectos):**
  - **Planificación (`GLOBAL_TASK_PLANNING_STANDARD`):** Toda tarea nueva o refactorizada debe seguir las 5 secciones de `core-rules/01-task-planning-standard.md` (Ficha sin repetir nombre de proyecto, Alcance Técnico e Impacto, Criterios de Aceptación `CA-XX`, Plan de Ejecución Atómico con `Validación rápida` y Estrategia de Validación).
  - **Commits (`GLOBAL_COMMIT_STANDARD` + `AUTO_COMMIT_ON_COMPLETE`):** Todo commit nuevo debe ser atómico y seguir `<tipo>(<alcance>): [<TASK-CODE>] <resumen imperativo en minúsculas, máx. 72 caracteres>`, disparando el cierre automático en Git al pasar una tarea a `COMPLETADAS` (`done`) (`core-rules/02-commit-standard.md` §4). Prohibido reescribir historial Git previo.
  - **Reportes QA (`GLOBAL_QA_REPORT_STANDARD`):** Todo cierre de funcionalidad, modificación o ciclo QA debe generar su reporte en las 5 secciones y tablas obligatorias de `core-rules/03-qa-report-standard.md`, incluyendo fragmentos de código de donde se detectó cada error y de la solución aplicada (`orch qa <tarea>` / `PUT /api/tasks/{id}/qa-report` / `orch test`).
- **Aprobación del plan.** Según Ajustes (por defecto: prioridad alta y crítica), tras `orch plan` el plan queda
  «pendiente de revisión» y `orch claim` devuelve 409 hasta que el usuario lo apruebe en el panel. Si pide cambios,
  léelos con `orch inbox`, envía un plan nuevo con `orch plan` y vuelve a esperar. No implementes antes.
- **Agentes deshabilitados** (vista Agentes del panel) no pueden recibir relevos: el handoff devuelve 409.
- **Cada cambio de estado se reporta al instante**; la web (`http://localhost:5173`) lo muestra en vivo por SSE.
- Los resultados de tests se envían **con los números reales** (pasados/fallidos/omitidos) y, si fallan, con la salida (`--output-file`).
- Un relevo lleva siempre la **lista exacta de archivos modificados** y notas técnicas para el siguiente agente.
- Las dudas de diseño **no se asumen**: pregunta al usuario y registra la pregunta con `orch log <tarea> "…" --kind decision --level warn`.
- Nunca envíes secretos (tokens, claves, `.env`) en logs, planes ni salidas de tests.

## 3. Grafo de conocimiento (casos de uso y conexiones entre proyectos)

Cada vez que **planifiques, crees o modifiques un caso de uso o módulo**:

1. Si creaste, moviste o borraste módulos: `orch graph sync` (regenera nodos y dependencias según el analizador del proyecto) y `orch map`.
2. Caso de uso planificado que aún no existe en código: `orch graph node "Exportar factura" --status planned -d "…"`.
   Al implementarlo: `PATCH /api/graph/nodes/{id}` con `status: implemented`; con tests en verde: `tested`.
3. Relaciones:
   - Internas: `orch graph edge <origen> <destino> depends_on` (o `triggers`).
   - **Entre proyectos** (un caso de uso consume, emite o depende de otro proyecto):
     `orch graph edge <nodo-A> <nodo-B> cross_project_link --label "API REST|Webhook|Evento|Base de datos compartida" -d "…"`.
   IDs de nodo: `project:<id>`, `<id>:feature:<carpeta>` (generados) o `<id>:uc:<slug>` (manuales).

## 4. Otras acciones

| Acción | Cómo |
| :--- | :--- |
| Mapa del proyecto | `orch map` · `POST /api/actions/project-map` |
| Reporte mensual | `POST /api/actions/monthly-report {"month":"YYYY-MM"}` (materia prima; la redacción sigue la plantilla de Ajustes) |
| Publicar en Basecamp | Desde el artefacto del reporte mensual en el panel; publicar exige el visto bueno del usuario |
| Acciones propias del usuario | `GET /api/custom-actions` · `POST /api/custom-actions/{id}/run` |

## 5. Artefactos (informes, planes, specs, reportes…)

Todo artefacto que el usuario pida generar se guarda como **Markdown** en el orquestador, **por proyecto**:

- Proyecto registrado → `~/.ai-orchestrator/projects/<id>/artifacts/<slug>.md`
- Sin proyecto concreto → `~/.ai-orchestrator/artifacts/<slug>.md` (`--general`)

Guárdalo con `orch` (añade el frontmatter con título, proyecto, tipo, etiquetas, autor y fechas):

```bash
orch artifact save -t "Informe técnico de sincronización" -f informe.md --type informe --tags sync
orch artifact list            # artefactos del proyecto actual (--all: todos)
orch artifact export informe-tecnico-de-sincronizacion.md --format pdf   # copia a ~/Downloads (pdf | docx | md)
```

**Se generan solos (no los guardes a mano):**
- `orch plan <tarea>` → «Plan técnico · <tarea>» (`plan-<código>.md`, tipo `plan`).
- `orch test <tarea> …` → «Reporte QA · <tarea>» con todas las ejecuciones y la salida de la última (`qa-<código>.md`, tipo `qa`).
- Acción `project-map` → «PROJECT_MAP · <proyecto>» (tipo `map`); acción `monthly-report` → «Reporte mensual · <mes>» (general, tipo `monthly`).

Tipos reconocidos por el panel: `plan`, `qa`, `release`, `monthly`, `map`, `contract`, `adr` (cualquier otro se muestra como genérico).
El panel (`Artefactos`) los lista con vista previa A4 y los descarga en PDF o Word a `~/Downloads`.
API: `GET/POST /api/artifacts` · `GET/PUT/DELETE /api/artifacts/{proyecto}/{nombre}` · `POST /api/artifacts/{proyecto}/{nombre}/export`.

## 6. Seguridad de la API local

- Solo escucha en `127.0.0.1`; rechaza `Host`/`Origin` que no sean locales.
- Las escrituras (POST/PUT/PATCH/DELETE) exigen `X-Orchestrator-Client` y `Authorization: Bearer <token>`.
  El token vive en `~/.ai-orchestrator/config.json` (permisos 600); `orch` lo lee solo (o `ORCH_TOKEN`).
- Envía siempre `ORCH_AGENT` con tu nombre: el panel detecta así qué agente está conectado.

Documentación interactiva de la API: `http://localhost:8000/docs`.
