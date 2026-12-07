# OpenCode con el orquestador

- Usa `ORCH_AGENT="<tu nombre en Ajustes › Agentes>"` en cada llamada a `orch` (por ejemplo `OpenCode`).
- **Buzón automático:** con la entrega automática instalada (Ajustes › Agentes › Instalar), el plugin `~/.config/opencode/plugins/orch-inbox.js` ejecuta `orch inbox --hook=plain` y añade los mensajes del usuario a tu contexto. Sin él, revisa el buzón con `orch inbox` al empezar cada tarea.
- Responde con `orch reply <id> "…"`; para decisiones que solo puede tomar el usuario, `orch ask <tarea> "…"`.
- Sigue el protocolo `00-orchestrator-protocol.md`, los estándares globales (`01-task-planning-standard.md`, `02-commit-standard.md`, `03-qa-report-standard.md`) y las reglas del proyecto (`projects/<id>/rules/`).
