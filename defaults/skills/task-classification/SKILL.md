---
name: task-classification
description: Procedimiento (GLOBAL_TASK_CLASSIFICATION_STANDARD) para que el agente asigne complejidad, horas, prioridad y rol requerido a una tarea a partir de la petición del usuario, con ejemplos resueltos.
triggers:
  - crear una tarea nueva a partir de una petición del usuario (orch task new)
  - escribir o rehacer el plan de una tarea (orch plan)
  - descubrir al implementar que una tarea es más compleja o más urgente de lo previsto
---

# Clasificar una tarea: complejidad, horas y prioridad

Aplica `core-rules/05-task-classification-standard.md`. **Complejidad** = cuánto cuesta y cuánto riesgo tiene (decide las horas y si el plan necesita aprobación). **Prioridad** = cuándo se hace (decide el orden). Se eligen por separado.

## Procedimiento

1. **Lee la petición** y subraya: qué hay que cambiar, dónde, para quién y si el usuario indica urgencia, fecha u orden.
2. **Busca duplicados** (skill `task-deduplication-and-bugfix-reopen`). Si existe una tarea relacionada, reábrela o añade subtareas: reclasifícala solo si el alcance cambia.
3. **Mide el alcance** con la memoria: `orch context <CÓDIGO>` (o `get_task_context`) si ya hay tarea; si no, `get_project_context` / `search_memory_graph` con el texto de la petición. Anota módulos, contratos y el historial (fallos de QA, reaperturas).
4. **Complejidad**:
   - Nivel base por tamaño: un archivo o módulo → baja; varios archivos de un módulo o dos capas → media; varios módulos o proyectos → alta; transversal a la arquitectura o los datos → crítica.
   - **+1 nivel** por cada factor presente (máximo crítica): migración o cambio de esquema · contrato de API o evento que cambia · seguridad, autenticación o secretos · integración externa · varios proyectos · reaperturas o QA bloqueado previos en esos módulos · incertidumbre que exige investigar.
   - Horas dentro del rango: baja ≤ 2 h · media 2–6 h · alta 6–16 h · crítica 16–40 h. Más de 40 h → divide.
5. **Prioridad**: lo que diga el usuario manda. Si no dice nada: producción caída, seguridad o pérdida de datos → crítica; bloquea otras tareas o tiene fecha cercana → alta; mejora planificada → media; documentación o aspecto → baja. Un bugfix hereda al menos la prioridad de lo que rompe.
6. **Rol requerido** (regla 05 §6): código → `developer`; solo documentación → `docs`; CI o instalación → `devops`; solo pruebas → `tester`; UI sin lógica → `designer`; investigación → `researcher`.
7. **Justifica** en el objetivo de la ficha en una línea («Complejidad alta: cambia el esquema y el contrato de pagos; prioridad alta: bloquea S2S-120»).
8. **Crea la tarea con su plan y sin `--agent`**: `orch task new "Título" -f plan.md --complexity <nivel> --priority <nivel> --role <rol> --hours <N>`. Spec2Ship la asigna al agente activo con ese rol (`06-multi-agent-coordination-standard.md`). Si la complejidad es alta o crítica, espera «APROBADO» en `orch inbox` antes de implementar.

## Ejemplos resueltos

| Petición del usuario | Complejidad | Horas | Prioridad | Por qué |
| :--- | :--- | :--- | :--- | :--- |
| «Cambia el texto del botón Guardar por Guardar cambios» | Baja | 0,5 | Baja | Un archivo y la traducción; sin urgencia. |
| «En producción el login falla para todos desde esta mañana» | Media (o más si toca autenticación en varios sitios) | 3 | **Crítica** | Producción caída: urgente aunque el arreglo sea acotado. Autenticación sube un nivel. |
| «Añade paginación al listado de pedidos (API y panel)» | Media | 4 | Media | Dos capas, lógica acotada, sin cambios de esquema. |
| «Añade el campo descuento a los pedidos y que se vea en las facturas» | Alta | 10 | Media | Migración de esquema + contrato de API que cambia + dos módulos. |
| «Necesito exportar los informes a PDF para la reunión del viernes» | Media | 5 | Alta | Alcance medio; fecha cercana comprometida. |
| «Migra la base de datos de SQLite a PostgreSQL sin perder datos» | Crítica | 30 | Media | Transversal, datos irreversibles, todas las capas; sin fecha. |
| «Integra los avisos con Slack» | Alta | 8 | Baja | Integración externa con secretos; mejora sin urgencia. |
| «Revisa la documentación del README» | Baja | 1,5 | Baja | Solo documentación. |

## Errores frecuentes

- Usar la prioridad para expresar dificultad («es difícil → alta»). La dificultad va en la complejidad.
- Bajar la complejidad para evitar la aprobación del usuario: la aprobación protege los cambios de riesgo.
- Horas fuera del rango sin cambiar de nivel: Spec2Ship lo acepta, pero lo avisa y lo deja en el log.
- Crear la tarea sin plan «para escribirlo luego»: el agente no puede empezarla hasta que tenga plan.
