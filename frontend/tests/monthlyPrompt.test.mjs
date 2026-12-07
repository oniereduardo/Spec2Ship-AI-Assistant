import { test } from 'node:test'
import assert from 'node:assert/strict'
import { buildMonthlyDraftPrompt, monthLabelFromArtifact } from '../src/features/artifacts/utils/monthlyPrompt.js'

test('extrae mes y año del nombre o etiquetas del artefacto', () => {
  assert.equal(monthLabelFromArtifact({ name: 'reporte-mensual-2026-11.md', tags: [] }), 'Noviembre 2026')
  assert.equal(monthLabelFromArtifact({ name: 'resumen.md', tags: ['reporte', '2026-03'] }), 'Marzo 2026')
  assert.equal(monthLabelFromArtifact({ name: 'otro.md', tags: [] }), 'Mes Año')
})

test('el mensaje de redacción incluye todas las reglas del reporte mensual', () => {
  const msg = buildMonthlyDraftPrompt({
    project_id: 'general',
    name: 'reporte-mensual-2026-11.md',
    path: '/tmp/reporte-mensual-2026-11.md',
    tags: ['reporte', '2026-11'],
  })
  assert.match(msg, /📅 Resumen de Tareas Realizadas — Noviembre 2026/)
  assert.match(msg, /### 🔹 Proyecto/)
  assert.match(msg, /\* \*\*Tarea \(N h\):\*\*/)
  assert.match(msg, /suma real de horas estimadas/)
  assert.doesNotMatch(msg, /160 h/)
  assert.match(msg, /pasado/)
  assert.match(msg, /sin códigos de tarea/)
  assert.match(msg, /orch artifact save .*--type monthly/)
})
