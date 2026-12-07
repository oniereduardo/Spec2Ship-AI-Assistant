# 📚 Estándar Global de Artefactos, Nomenclatura y Documentación Viva (`GLOBAL_DOCS_AND_ARTIFACTS_STANDARD`)

> Regla global permanente y obligatoria para **todos los proyectos registrados o futuros** en el orquestador, independientemente del stack tecnológico. Reemplaza cualquier convención anterior sobre nombres de artefactos.

---

## 1. Convención Obligatoria de Nombres de Artefactos (`ARTIFACT_NAMING_STANDARD`)

Todo archivo, diagrama, imagen, captura QA o documento generado en cualquier proyecto debe seguir exactamente este formato en **minúsculas (`kebab-case`)**, sin espacios, sin tildes ni caracteres especiales:

```text
<TASK-CODE>_<TIPO-ARTEFACTO>_<nombre-descriptivo>.<ext>
```

Para documentos globales a nivel de proyecto sin una tarea única asociada, usar el prefijo del proyecto:

```text
<PROJ-CODE>_<TIPO-ARTEFACTO>_<nombre-descriptivo>.<ext>
```

*(Para artefactos generales sin proyecto registrado, usar el prefijo `orch`.)*

### Catálogo de `<TIPO-ARTEFACTO>` permitidos

| Tipo | Propósito | Ejemplo |
| :--- | :--- | :--- |
| `cun` | Casos de Uso del Negocio | `s2s-024_cun_gestion-notificaciones.md` |
| `cus` | Casos de Uso del Sistema | `s2s-024_cus_flujo-mensajes-no-leidos.md` |
| `diag-cu` | Diagrama de Casos de Uso | `s2s-024_diag-cu_actores-sistema.png` y `.mmd` |
| `diag-seq` | Diagrama de Secuencia | `s2s-024_diag-seq_sincronizacion-sse.png` y `.mmd` |
| `diag-act` | Diagrama de Actividad / Flujo de Negocio | `s2s-024_diag-act_aprobacion-plan.png` |
| `diag-er` | Diagrama Entidad-Relación / Modelo de Datos | `s2s-059_diag-er_esquema-postgresql.png` |
| `diag-arq` | Diagrama de Arquitectura | `s2s_diag-arq_arquitectura-general.png` |
| `qa` | Informe de Hallazgos, Pruebas y Capturas QA | `s2s-019_qa_recorrido-usuario-nuevo.pdf` |
| `spec` | Especificación Técnica, Plan o Contrato API | `s2s-020_spec_endpoints-tareas.md` |
| `doc` | Documentación Maestra, Mapas o Reportes del Proyecto | `s2s_doc_documentacion-general.md` y `.pdf` |

---

## 2. Artefactos por Cada Nueva Funcionalidad (`Tipo: Nueva Funcionalidad`)

Antes de mover una nueva funcionalidad a `PRUEBAS / QA` o `COMPLETADAS`, el agente debe generar y guardar en la carpeta de artefactos del proyecto (`~/.ai-orchestrator/projects/<id>/artifacts/` o `docs/artifacts/<task-code>/` en el repositorio cuando aplique):

1. **Casos de Uso del Negocio (`cun`):** Proceso de negocio, actores externos, reglas de negocio y valor aportado.
2. **Casos de Uso del Sistema (`cus`):** Flujo principal paso a paso, flujos alternos, excepciones, precondiciones y postcondiciones vinculadas a los `CA-XX` de la tarea.
3. **Diagramas Técnicos y de Flujo (`diag-*`):** Fuente en Mermaid (`.mmd`) + imagen renderizada (`.png` o `.svg`) cubriendo Casos de Uso, Secuencia/Actividad y Entidad-Relación/Arquitectura (cuando aplique).

---

## 3. Documentación Viva Global del Proyecto (`<PROJ-CODE>_doc_documentacion-general.md`)

Cada proyecto debe mantener un documento maestro actualizado incrementalmente cada vez que se implemente una nueva funcionalidad o se realice un cambio grande que modifique la lógica de negocio, arquitectura o modelos de datos:

- **Contenido:** Visión general, arquitectura actual, módulos principales, catálogo actualizado de `CUN` y `CUS`, modelo de datos e integraciones.
- **Soporte visual:** Incrustar las imágenes renderizadas (`diag-arq`, `diag-er`, `diag-act`) siguiendo `ARTIFACT_NAMING_STANDARD` para que sean legibles tanto en Markdown como en exportaciones PDF y DOCX.
- **Trazabilidad:** No borrar funcionalidades vigentes; integrar los nuevos cambios en sus secciones correspondientes y registrar cada actualización en una tabla de historial:

| Fecha | Código Tarea | Resumen del Cambio en Lógica de Negocio |
| :--- | :--- | :--- |
| `YYYY-MM-DD` | `<TASK-CODE>` | `<resumen concreto del cambio integrado>` |
