# 🛰️ Protocolo global de Spec2Ship (API local)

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
   Si el usuario te pide «revisa tu buzón de Spec2Ship», ejecuta `orch inbox`.
3. **Proyecto.** `orch` lo detecta por el directorio actual. Si el repo no está registrado, regístralo desde
   el panel (Ajustes → Añadir proyecto) o con:
   `curl -X POST localhost:8000/api/projects -H 'content-type: application/json' -H 'X-Orchestrator-Client: curl' -H "Authorization: Bearer $(python3 -c "import json,os;print(json.load(open(os.path.expanduser('~/.ai-orchestrator/config.json')))['token'])")" -d '{"name":"<Nombre>","path":"<ruta absoluta>"}'`.
4. **Map-First y Memory-First (obligatorio).**
   - Lee `~/.ai-orchestrator/projects/<id>/context/PROJECT_MAP.md` antes de abrir código (si falta o está desactualizado: `orch map`). Prohibido explorar a ciegas (`glob`, `find`, escaneos recursivos).
   - **Consulta el Grafo de Memoria antes de planificar o implementar:** para una tarea, `orch context <TAREA> --role <rol>` (MCP `get_task_context`: módulos y contratos que toca, historial de esos módulos y reglas como referencia, en ~1.500 tokens; repite con `--since <versión>` para recibir solo «sin cambios»); sin tarea, `orch -p <id> graph context --query "<tema>"` o `orch -p <id> graph search "<tema>"` (o vía MCP `spec2ship-memory-graph`: `get_project_context`, `get_ecosystem_neighbors`, `inspect_contract`, `check_integration_compatibility`) para obtener reglas de negocio (`business_rule`), habilidades (`capability`), contratos cross-project (`EXPOSES`/`CONSUMES`) y dependencias vivas — además ilumina en tiempo real la Red Neuronal en el panel del usuario.
5. **Reglas y skills.** Carga, en este orden (lo posterior prevalece):
   - `~/.ai-orchestrator/core-rules/*.md` — incluye obligatoriamente `01-task-planning-standard.md` (`GLOBAL_TASK_PLANNING_STANDARD`), `02-commit-standard.md` (`GLOBAL_COMMIT_STANDARD`), `03-qa-report-standard.md` (`GLOBAL_QA_REPORT_STANDARD`), `05-task-classification-standard.md` (`GLOBAL_TASK_CLASSIFICATION_STANDARD`), `06-multi-agent-coordination-standard.md` (`GLOBAL_MULTI_AGENT_COORDINATION_STANDARD`) y la de tu herramienta (`claude-code.md`, `antigravity.md`, `opencode.md`…).
   - `~/.ai-orchestrator/projects/<id>/rules/*.md` (diferencias propias del proyecto).
   - Skills: `~/.ai-orchestrator/skills/` (incluyendo `global-workflow-standards`) y overrides en `~/.ai-orchestrator/projects/<id>/skills/`.
     Inventario con disparadores: `GET /api/skills`.

## 2. Ciclo de vida de una tarea (repórtalo SIEMPRE, en el momento)

Estados: `pending` → `planning` → `in_progress` → `testing` → `done`.

| Momento | Comando `orch` | Endpoint |
| :--- | :--- | :--- |
| Verificar/reutilizar o crear tarea (`GLOBAL_TASK_DEDUPLICATION_RULE`: `skills/task-deduplication-and-bugfix-reopen/SKILL.md`) | `orch tasks` → reabrir/añadir subtarea, o clasificarla (`05-task-classification-standard.md`, skill `task-classification`) y crearla **con su plan** y sin `--agent` (se asigna sola por rol y estado: `06-multi-agent-coordination-standard.md`): `orch task new "Título" -c WEB-050 -f plan.md --complexity high --priority medium --role developer --hours 8` | `GET/POST /api/tasks` |
| Plan de implementación (pasa a `planning`; obligatorio antes de empezar cualquier tarea) | `orch plan WEB-050 -f plan.md [--complexity …] [--priority …]` | `POST /api/tasks/{id}/plan` |
| Elegir la siguiente tarea (prioridad, complejidad y, si empatan, dependencias) | `orch next [--mine]` | `GET /api/tasks/next` |
| Antes de modificar un archivo: ¿lo reserva otro agente? | `orch files check <rutas…>` · reservar: `orch files claim WEB-050 <rutas…>` | `POST /api/tasks/file-locks/check` |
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
- **Plan obligatorio.** Toda tarea que redacta un agente llega con plan, complejidad y prioridad (si falta algo,
  422), y ninguna tarea se empieza sin plan (`orch claim` devuelve 409). Ver `core-rules/05-task-classification-standard.md`.
- **Orden.** La prioridad decide el orden (crítica → alta → media → baja; a igual prioridad, la de mayor complejidad;
  si coinciden, la que desbloquea a la otra y después la que ya estaba en curso): `orch next`.
- **Asignación automática.** Las tareas se asignan solas al agente activo con el rol requerido; si está inactivo, al
  activo disponible. No uses `--agent` salvo que el usuario lo pida. Ver `core-rules/06-multi-agent-coordination-standard.md`.
- **Trabajo en paralelo.** No modifiques archivos reservados por la tarea en implementación de otro agente
  (`orch files check`); coordínalo con `orch ask` o un relevo. No toques cambios sin commitear que no sean tuyos.
- **Aprobación del plan.** Según Ajustes (por defecto: **complejidad** alta y crítica), tras `orch plan` el plan queda
  «pendiente de revisión» y `orch claim` devuelve 409 hasta que el usuario lo apruebe en el panel. Si pide cambios,
  léelos con `orch inbox`, envía un plan nuevo con `orch plan` y vuelve a esperar. No implementes antes.
- **Agentes deshabilitados** (vista Agentes del panel) no reciben relevos ni tareas (el handoff devuelve 409) y sus
  tareas sin terminar pasan al agente disponible. Si heredas una, verifica su estado y decide el orden con `orch next`.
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

## 5. Artefactos (informes, planes, specs, diagramas, reportes…)

Todo artefacto, diagrama o captura generada en Spec2Ship sigue obligatoriamente **`GLOBAL_DOCS_AND_ARTIFACTS_STANDARD`** y **`ARTIFACT_NAMING_STANDARD`** (`core-rules/04-docs-and-artifacts-standard.md`):

- Proyecto registrado → `~/.ai-orchestrator/projects/<id>/artifacts/<task-or-proj>_<tipo>_<nombre-descriptivo>.<ext>`
- Sin proyecto concreto → `~/.ai-orchestrator/artifacts/orch_<tipo>_<nombre-descriptivo>.<ext>` (`--general`)

Guárdalo con `orch` (añade frontmatter YAML y aplica la nomenclatura estandarizada automáticamente):

```bash
orch artifact save -t "Especificación de sincronización" -f spec.md --type spec --tags sync
orch artifact list            # artefactos del proyecto actual (--all: todos)
orch artifact export s2s-019_qa_recorrido-usuario-nuevo.md --format pdf   # copia a ~/Downloads (pdf | docx | md)
```

**Se generan solos con nomenclatura estandarizada (no los guardes a mano):**
- `orch plan <tarea>` → `<task-code>_spec_plan-tecnico.md` (tipo `plan`).
- `orch test <tarea> …` / `orch qa <tarea> …` → `<task-code>_qa_reporte-qa.md` (tipo `qa`) y capturas en `media/<task-code>/<task-code>_qa_<descripcion>.png`.
- Acción `project-map` → `<proj-code>_doc_mapa-proyecto.md` (tipo `map`); acción `monthly-report` → `<proj-code>_doc_reporte-mensual-<YYYY-MM>.md` (tipo `monthly`).

El panel (`Artefactos`) los lista con vista previa A4 y los exporta a `~/Downloads` preservando el nombre estandarizado en PDF, Word o Markdown.
API: `GET/POST /api/artifacts` · `GET/PUT/DELETE /api/artifacts/{proyecto}/{nombre}` · `POST /api/artifacts/{proyecto}/{nombre}/export`.

## 6. Seguridad de la API local

- Solo escucha en `127.0.0.1`; rechaza `Host`/`Origin` que no sean locales.
- Las escrituras (POST/PUT/PATCH/DELETE) exigen `X-Orchestrator-Client` y `Authorization: Bearer <token>`.
  El token vive en `~/.ai-orchestrator/config.json` (permisos 600); `orch` lo lee solo (o `ORCH_TOKEN`).
- Envía siempre `ORCH_AGENT` con tu nombre: el panel detecta así qué agente está conectado.

Documentación interactiva de la API: `http://localhost:8000/docs`.
