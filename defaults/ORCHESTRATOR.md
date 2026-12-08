# 🛰️ Spec2Ship Project Assistant — Regla maestra

Punto de entrada único para los agentes de IA (Claude Code, Antigravity, OpenCode u otros) en cualquier proyecto registrado.

## Qué leer y en qué orden
1. `core-rules/00-orchestrator-protocol.md` — cómo coordinarse y reportar (obligatorio).
2. Estándares globales obligatorios (aplican automáticamente a todos los proyectos registrados o futuros, independientemente del stack):
   - `core-rules/01-task-planning-standard.md` (`GLOBAL_TASK_PLANNING_STANDARD`)
   - `core-rules/02-commit-standard.md` (`GLOBAL_COMMIT_STANDARD`)
   - `core-rules/03-qa-report-standard.md` (`GLOBAL_QA_REPORT_STANDARD`)
   - `core-rules/04-docs-and-artifacts-standard.md` (`GLOBAL_DOCS_AND_ARTIFACTS_STANDARD` y `ARTIFACT_NAMING_STANDARD`)
   - `core-rules/05-task-classification-standard.md` (`GLOBAL_TASK_CLASSIFICATION_STANDARD`: complejidad, prioridad, rol y plan obligatorio)
   - `core-rules/06-multi-agent-coordination-standard.md` (`GLOBAL_MULTI_AGENT_COORDINATION_STANDARD`: asignación por rol y estado, reservas de archivos y relevo de agentes deshabilitados)
3. `core-rules/<tu-herramienta>.md` — notas de tu herramienta (`claude-code.md`, `antigravity.md`, `opencode.md`), si existe.
4. `projects/<id>/rules/*.md` — reglas propias del proyecto (si existen).
5. `projects/<id>/context/PROJECT_MAP.md` — mapa del código (Map-First).
6. Habilidades: `skills/` y `projects/<id>/skills/` (inventario: `GET /api/skills`).

## Dónde vive cada cosa (carpeta de datos, por defecto `~/.ai-orchestrator`)
| Carpeta | Contenido |
| :--- | :--- |
| `core-rules/` | Reglas globales y el protocolo de Spec2Ship. |
| `skills/` | Habilidades compartidas por todos los proyectos. |
| `mcps/mcps.json` | Registro de MCPs (sin secretos). |
| `actions/actions.json` | Acciones propias del usuario (`orch action list` / `orch action run <id>`). Los repositorios también pueden declarar `.spec2ship/actions.json`, que no puede usar `secret:`. Las acciones externas y las de repositorio solo las confirma el usuario desde un navegador emparejado: un agente no puede ejecutarlas con `orch action run`; pídeselo al usuario. |
| `projects/orchestrator.db` | Proyectos, tareas, mensajes, tests y red de casos de uso (SQLite). |
| `projects/<id>/` | `context/` (mapa del código), `rules/`, `skills/` y `artifacts/` del proyecto. |
| `artifacts/` | Artefactos generales (sin proyecto). |
| `app/` | El programa (repositorio de Spec2Ship Project Assistant). |

## Arranque
```bash
~/.ai-orchestrator/start.sh        # backend + panel
~/.ai-orchestrator/start.sh --api  # solo backend (sirve también el panel compilado en :8000)
~/.ai-orchestrator/stop.sh
~/.ai-orchestrator/bin/orch-open [carpeta] [--view tasks]  # arranca si hace falta y abre el panel del proyecto
```
