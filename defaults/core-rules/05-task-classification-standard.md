# 🧭 Estándar Global de Clasificación de Tareas (`GLOBAL_TASK_CLASSIFICATION_STANDARD`)

> Regla global permanente y obligatoria para **todos los proyectos registrados o futuros**. Define cómo elige el agente la **complejidad**, la **prioridad** y el **rol requerido** de una tarea a partir de la petición del usuario. Procedimiento paso a paso con ejemplos: skill `task-classification`.

Dos ejes independientes:

| Eje | Responde a | Decide |
| :--- | :--- | :--- |
| **Complejidad** (`low` · `medium` · `high` · `critical`) | ¿Cuánto cuesta y cuánto riesgo tiene? | El **tiempo asignado** (rango de horas) y si el plan **necesita la aprobación del usuario** (ajuste «Requerir aprobación del plan»: complejidad alta y crítica). |
| **Prioridad** (`low` · `medium` · `high` · `critical`) | ¿Cuándo hay que hacerla? | El **orden de implementación**: crítica → alta → media → baja. A igual prioridad, primero la de mayor complejidad (`orch next`). |

Una tarea puede ser **urgente y sencilla** (prioridad crítica, complejidad baja: se hace ya y sin esperar aprobación) o **grande y sin prisa** (prioridad baja, complejidad alta: espera su turno y su plan necesita aprobación). No uses uno para expresar el otro.

---

## 1. Plan obligatorio

- Toda tarea que redacta un agente llega con **plan de implementación** (`GLOBAL_TASK_PLANNING_STANDARD`), **complejidad** y **prioridad**, sea cual sea su tamaño:
  `orch task new "Título" -f plan.md --complexity <nivel> --priority <nivel> --role <rol> [--hours N]`
  Sin alguno de los tres, Spec2Ship la rechaza (422).
- Ninguna tarea se empieza (`orch claim` o paso a implementación) sin plan. Si el usuario creó la tarea desde el panel sin plan, escríbelo con `orch plan <CÓDIGO> -f plan.md` antes de empezar.
- La ficha del plan lleva la línea: `- **Estimación, Complejidad y Prioridad:** 6 h · Complejidad **Alta** · Prioridad **Media**` y, si no es `developer`, `- **Rol requerido:** `docs``.
- Las subtareas no necesitan plan propio: son los pasos del plan de su tarea.

## 2. Complejidad → tiempo asignado

| Complejidad | Horas | Señales típicas |
| :--- | :--- | :--- |
| **Baja** | ≤ 2 h | Un archivo o módulo; cambio local y conocido (texto, estilo, validación, ajuste de configuración); sin cambios de datos ni de contratos; se prueba con un test existente o uno nuevo sencillo. |
| **Media** | 2–6 h | Varios archivos de un mismo módulo o de dos capas (API + panel); lógica nueva acotada; tests nuevos; sin migraciones de datos ni contratos públicos que cambien de forma incompatible. |
| **Alta** | 6–16 h | Varios módulos o proyectos; cambios de esquema o migraciones; contratos de API o eventos que cambian; seguridad, autenticación o secretos; integraciones externas; incertidumbre técnica que exige investigar. |
| **Crítica** | 16–40 h | Cambia la arquitectura o el modelo de datos de forma transversal; datos irreversibles o migraciones de producción; varios equipos o proyectos coordinados; alto riesgo de regresión o seguridad. Más de 40 h: **divide en varias tareas**. |

Cómo decidir:
1. Lista los archivos y módulos que tocará el plan (sección 2 del plan). Usa `orch context` / `get_task_context` para ver qué módulos y contratos están implicados y qué falló antes en ellos.
2. Parte del nivel que marca el tamaño y **sube un nivel** por cada factor de riesgo presente (máximo crítica): cambio de esquema o datos, contrato público, seguridad o secretos, integración externa, varios proyectos, fallos de QA o reaperturas previas en esos módulos, incertidumbre.
3. Estima las horas **dentro del rango** del nivel resultante. Si no caben, cambia el nivel o divide la tarea: Spec2Ship acepta horas fuera de rango pero lo avisa y lo deja en el log.

## 3. Prioridad → orden de implementación

| Prioridad | Cuándo |
| :--- | :--- |
| **Crítica** (Urgente) | Producción caída o bloqueada; fallo de seguridad o pérdida de datos; el usuario no puede trabajar; el usuario dice que es urgente o para hoy. |
| **Alta** | Bloquea otras tareas o a otra persona; tiene fecha comprometida cercana; error visible que afecta a muchos usuarios sin solución alternativa. |
| **Media** | Mejora o funcionalidad planificada sin fecha inmediata; error con solución alternativa. Es el valor por defecto si la petición no indica urgencia. |
| **Baja** | Documentación, aspecto visual, limpieza o mejoras «cuando se pueda». |

Reglas:
- **Lo que diga el usuario manda.** Si pide urgencia, orden o fecha, úsalo y cítalo en el objetivo de la ficha.
- Un **bugfix** hereda al menos la prioridad de lo que rompe (un fallo en producción es crítica aunque el arreglo sea de complejidad baja).
- Una tarea que **bloquea** a otras tiene al menos la prioridad de la más prioritaria que bloquea.
- No subas la prioridad para «que se haga antes» lo que solo es complejo: la complejidad no ordena, solo decide tiempo y aprobación.

## 4. Antes de crear la tarea

1. Busca duplicados (`GLOBAL_TASK_DEDUPLICATION_RULE`): reabre o añade subtareas en lugar de duplicar.
2. Clasifica complejidad y prioridad con las tablas anteriores y explica en una línea del objetivo por qué.
3. Elige el rol requerido (§6) y escribe el plan completo. Créala con `-f plan.md --complexity --priority --role --hours` y **sin `--agent`**: Spec2Ship la asigna al agente adecuado (`06-multi-agent-coordination-standard.md`).
4. Si su complejidad es alta o crítica (o el usuario configuró «Siempre»), **espera la aprobación** (`orch inbox` → «APROBADO») antes de implementar.
5. Para elegir qué hacer a continuación entre varias tareas: `orch next` (prioridad, complejidad y, si empatan, dependencias).

## 5. Reclasificar

Si al implementar descubres que la tarea es más compleja (o más urgente) de lo previsto, actualízala con `orch task set <CÓDIGO> --complexity <nivel> [--hours N]` o `--priority <nivel>`, explica el motivo con `orch log <CÓDIGO> "…" --kind decision` y, si la nueva complejidad necesita aprobación, vuelve a registrar el plan y espera el visto bueno.

## 6. Rol requerido → a quién se asigna

El rol decide qué agente recibe la tarea (`06-multi-agent-coordination-standard.md` §2). Elige uno del catálogo de Agentes según el tipo y el área de la tarea:

| Tarea | Rol |
| :--- | :--- |
| Funcionalidad, modificación, bugfix o refactor de código (los cuatro tipos actuales) | `developer` |
| Solo documentación (README, guías, CHANGELOG, `docs/`) | `docs` |
| CI/CD, despliegue, instaladores, scripts de arranque | `devops` |
| Solo pruebas, planes de prueba o regresión QA | `tester` |
| Diseño de interfaz o experiencia de usuario sin lógica nueva | `designer` |
| Investigación técnica o decisión de producto previa al código | `researcher` o `architect` |
| Revisión de código de otro agente | `reviewer` |

Si mezcla áreas, el rol es el de la parte principal (casi siempre `developer`). Si no lo indicas, Spec2Ship lo deduce de los archivos del plan y del título.

