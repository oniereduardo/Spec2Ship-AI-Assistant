---
name: code-review
description: Revisa el código implementado contra las reglas de Spec2Ship (core-rules), las del proyecto (projects/<id>/rules) y las habilidades que apliquen. Detecta errores críticos y propone el código corregido.
---

# Revisión de código contra las reglas del proyecto

Úsala para auditar un archivo, un módulo o un cambio y comprobar que cumple las reglas acordadas para el proyecto.

## Pasos

1. **Reúne las reglas que aplican**, en este orden (lo posterior prevalece):
   - `~/.ai-orchestrator/core-rules/*.md`;
   - `~/.ai-orchestrator/projects/<id>/rules/*.md`;
   - las habilidades relacionadas con lo que revisas (`GET /api/skills`), por ejemplo la de la capa de datos si revisas un repositorio.

2. **Audita el código.** Busca, como mínimo:
   - lógica de negocio dentro de la interfaz o de los controladores;
   - textos, colores o configuraciones escritos a mano donde las reglas piden recursos o constantes;
   - estados de carga, vacío y error sin tratar;
   - operaciones que bloquean el hilo principal o la respuesta al usuario;
   - errores capturados sin tratar o silenciados;
   - pruebas ausentes para el comportamiento nuevo;
   - secretos, credenciales o datos personales en el código o en los registros.

3. **Informa de cada falta como ERROR CRÍTICO** o **ADVERTENCIA**, indicando el archivo, la línea y qué regla incumple (con la ruta de la regla).

4. **Propón el código corregido** para cada error crítico, en bloques de código o editando directamente si el usuario lo permite.

5. Si la revisión forma parte de una tarea de Spec2Ship, registra el resultado: `orch log <tarea> "Revisión: N errores críticos, M advertencias" --kind decision`.

## Criterio de éxito
El usuario recibe la lista de errores y advertencias con la regla que incumplen y el código corregido para cada error crítico.
