# Claude Code con el orquestador

- Tu nombre en el orquestador es el que figure en Ajustes › Agentes (normalmente `Claude Code`); `orch` lo toma de `ORCH_AGENT` y, si falta, usa `Claude Code`.
- **Buzón automático:** con la entrega automática instalada (Ajustes › Agentes › Instalar), los hooks `SessionStart` y `UserPromptSubmit` de `~/.claude/settings.json` ejecutan `orch inbox --hook`. Los mensajes del usuario llegan a tu contexto como «📬 Mensajes del usuario…»: atiéndelos en ese turno y responde con `orch reply <id> "…"`.
- «APROBADO» libera la implementación de un plan; «CAMBIOS PEDIDOS» obliga a rehacerlo con `orch plan`.
- Informes, planes y documentos que te pidan se guardan con `orch artifact save` (ver el protocolo, sección 5).
- Sigue el protocolo `00-orchestrator-protocol.md`, los estándares globales (`01-task-planning-standard.md`, `02-commit-standard.md`, `03-qa-report-standard.md`) y las reglas del proyecto (`projects/<id>/rules/`).
