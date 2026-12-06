# 🧪 Estándar Global de Reportes QA (`GLOBAL_QA_REPORT_STANDARD`)

> Regla global permanente y obligatoria para **todos los proyectos registrados o futuros** en el orquestador, independientemente del stack tecnológico.

Al finalizar la implementación de una funcionalidad, una modificación o un ciclo de pruebas en cualquier proyecto, todo informe QA (en Markdown y sus exportaciones a PDF y DOCX) debe respetar estrictamente las 5 secciones siguientes:

---

## 1. Encabezado y Resumen Ejecutivo

- **Metadatos obligatorios:**
  - **Código de Tarea:** (ej. `S2S-020`)
  - **Fecha:** `YYYY-MM-DD` (UTC o local explícita)
  - **Tipo de Intervención:** `Nueva Funcionalidad` | `Modificación` | `Ciclo QA / Regresión`
  - **Entorno de Ejecución:** SO, versiones de runtimes/SDKs activos y configuración relevante.
  - **Veredicto:** `APROBADO` | `APROBADO CON OBSERVACIONES` | `BLOQUEADO`
- **Resumen:** Máximo 3 líneas con el resultado general y las métricas clave de validación.

## 2. Trazabilidad de Cambios (Código vs. Plan)

Prohibido describir cambios técnicos en párrafos largos. Mapear cada archivo tocado con su propósito y commit en una tabla Markdown GFM:

| Commit | Archivo | Tipo (Nuevo/Modificado/Fix) | Descripción del cambio |
| :--- | :--- | :--- | :--- |
| `<hash>` | `<ruta/relativa>` | `Nuevo` / `Modificado` / `Fix` | `<descripción concisa>` |

## 3. Matriz de Pruebas Ejecutadas (Vinculada a los Criterios de Aceptación)

Cada criterio de aceptación (`CA-XX`) del plan y cada escenario negativo o de regresión probado debe registrarse como una **fila independiente**. Prohibido agrupar múltiples escenarios distintos en un solo párrafo narrativo:

| ID / CA | Escenario / Flujo | Precondición / Datos | Resultado Esperado | Estado (PASS/FAIL/SKIP) | Evidencia (Captura / Log) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `CA-01` | `<flujo principal>` | `<datos/estado inicial>` | `<resultado verificable>` | `PASS` | `<ruta captura o log>` |

## 4. Hallazgos y Correcciones Aplicadas Durante QA

- **Resueltos en el ciclo:** Defectos encontrados durante las pruebas que fueron corregidos en el momento, indicando **archivo y rango de líneas**, qué prueba de regresión se añadió, su hash de commit y **obligatoriamente los dos fragmentos de código** (con resaltado de sintaxis según el lenguaje):
  1. **Código donde se detectó el error (Antes / Defecto):** líneas exactas donde ocurría el fallo.
  2. **Solución aplicada (Después / Corrección):** líneas exactas de la corrección implementada.
- **Pendientes / Riesgos / Limitaciones de entorno:** Validaciones omitidas o bloqueadas (ej. pipelines remotos sin ejecutar, dependencias del host, advertencias de deprecación) que requieran seguimiento. Si existe un error bloqueante localizado en código, incluir también el fragmento de código donde se detectó el error y, si aplica, la solución propuesta.

Formato obligatorio por cada error detectado:

```markdown
#### Hallazgo 1: <descripción concisa del defecto>

- **Archivo:** `src/service.py:L42-L48` · **Prueba de regresión:** `tests/test_service.py::test_fix` · **Commit:** `a1b2c3d`

**Código donde se detectó el error:**

```python
# líneas exactas con el defecto detectado
```

**Solución aplicada:**

```python
# líneas exactas con la corrección aplicada
```
```

## 5. Validación Técnica y Evidencias

- Bloque de código con los comandos exactos ejecutados según el stack del proyecto y su salida resumida (tests pasados, fallidos, warnings).
- Listado de capturas o artefactos generados vinculando cada archivo con el `ID / CA` correspondiente de la Matriz de Pruebas.
- **Incrustación visual obligatoria de capturas QA:** Toda captura tomada durante un test QA debe guardarse en `projects/<id>/artifacts/media/<TASK-CODE>/` (o adjuntarse vía `--screenshots` en `orch test` / `orch qa`) e **incrustarse directamente en el artefacto resultante** con sintaxis de imagen Markdown `![<ID / CA — descripción>](media/<TASK-CODE>/<archivo>.png)` bajo `### Evidencias Visuales (Capturas QA)` para que se renderice en la vista previa del panel y en las exportaciones PDF y DOCX.
- **Cobertura visual completa del flujo, pertinencia y carga completa obligatoria:**
  - **TODAS las pantallas y estados del flujo (sin omitir pasos):** Prohibido adjuntar solo 1 o 2 capturas parciales cuando la tarea abarca varias pantallas, pasos, modales, overlays o estados. El reporte debe incluir en orden secuencial **todas las vistas que intervienen en el flujo implementado o modificado** (punto de entrada, cada paso/pantalla intermedia, modales/drawers abiertos con datos reales, pantallas de transición/éxito y estado final) para que cualquier lector pueda verificar visualmente el recorrido completo.
  - Cada captura debe mostrar **directamente la pantalla, modal, drawer o componente específico de la funcionalidad/modificación de la tarea** (prohibido adjuntar vistas genéricas no relacionadas con el alcance).
  - Antes de capturar, **esperar obligatoriamente a que la página termine de cargar por completo** (sin esqueletos `.skel`, sin textos `cargando…` o `Conectando…`, sin spinners activos y con datos reales renderizados).
  - Inspeccionar visualmente cada captura antes de incluirla en el reporte QA; si aparece en estado de carga o no evidencia la funcionalidad de la tarea, descartarla y volver a capturarla.
