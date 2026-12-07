# 🔖 Estándar Global de Estructura de Commits (`GLOBAL_COMMIT_STANDARD`)

> Regla global permanente y obligatoria para **todos los proyectos registrados o futuros** en el orquestador, independientemente del stack tecnológico.
> **Vigencia prospectiva:** Aplica únicamente a los **nuevos commits** creados a partir de su activación. Está prohibido reescribir historial previo (`git rebase`, `git commit --amend` sobre historial existente o `force-push`).

Todo commit generado en cualquier proyecto debe ser **atómico** (un único propósito lógico por commit) y seguir estrictamente el estándar **Conventional Commits con trazabilidad de tarea**.

---

## 1. Formato del mensaje

```text
<tipo>(<alcance>): [<TASK-CODE>] <resumen imperativo en minúsculas, máx. 72 caracteres>

- <Detalle técnico concreto del cambio realizado: qué se hizo y por qué, no solo qué archivos>
- <Criterio de aceptación cubierto o hallazgo QA resuelto, ej: Cierra CA-01 / Fix QA>
```

## 2. Tipos permitidos

- `feat`: Nueva funcionalidad para el usuario o sistema.
- `fix`: Corrección de un bug o hallazgo detectado en QA.
- `refactor`: Reestructuración de código sin cambiar comportamiento funcional.
- `test`: Creación o actualización de pruebas unitarias, de integración o regresión.
- `docs`: Cambios en documentación, planes o artefactos.
- `chore` / `ci`: Mantenimiento, scripts de inicio, dependencias o pipelines CI/CD.

## 3. Reglas estrictas

1. **Prohibido hacer commits masivos** mezclando funcionalidades distintas o combinando `feat` con `fix` no relacionados.
2. **Trazabilidad obligatoria:** Todo commit debe incluir `[<TASK-CODE>]` entre corchetes (ej. `[S2S-020]`) para garantizar trazabilidad directa entre el Kanban, Git y el reporte QA.
3. **Correcciones durante QA:** Si durante la fase `PRUEBAS / QA` se corrige un defecto detectado en el ciclo, el commit debe usar `fix(<alcance>): [<TASK-CODE>] ...` e incluir su prueba de regresión correspondiente.

---

## 4. Disparador Automático al Completar Tarea (`AUTO_COMMIT_ON_COMPLETE`)

Siempre que una tarea cambie su estado a `COMPLETADAS` (`done`) en el tablero del orquestador, el agente debe ejecutar automáticamente el cierre en Git siguiendo estos pasos:

1. **Verificar cambios pendientes en el repositorio del proyecto:**
   - Ejecutar `git status` para comprobar si existen archivos creados o modificados asociados a la tarea que aún no tengan commit.
   - Si no hay cambios sin commitear (porque ya se realizaron commits atómicos durante `IMPLEMENTACIÓN` o `PRUEBAS / QA`), omitir este paso sin generar commits vacíos y registrar el hash del último commit en la tarea.

2. **Staging selectivo y validación rápida:**
   - Añadir únicamente los archivos que pertenecen al alcance de la tarea (`git add <archivos_de_la_tarea>`), evitando incluir archivos temporales, credenciales o cambios ajenos.

3. **Ejecutar el commit siguiendo `GLOBAL_COMMIT_STANDARD`:**
   - Confirmar los cambios usando el formato obligatorio con el código de la tarea:
     ```bash
     git commit -m "<tipo>(<alcance>): [<TASK-CODE>] <resumen imperativo>" -m "- <Detalle técnico del cambio y criterios CA-XX cubiertos>"
     ```
   - Registrar el hash del commit generado en la actividad de la tarea completada (`orch task status <TASK-CODE> done -m "QA ok" --files <archivos> --commits <hash>`) para mantener trazabilidad directa.
