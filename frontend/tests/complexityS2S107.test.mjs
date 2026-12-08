import test from 'node:test'
import assert from 'node:assert/strict'

import { COMPLEXITY, complexityHoursWarning } from '../src/shared/utils/util.js'
import { filterTasks, countActiveFilters } from '../src/features/kanban/utils/taskFilters.js'

test('S2S-107: rangos de horas por complejidad, iguales a los del backend', () => {
  assert.deepEqual(Object.fromEntries(Object.entries(COMPLEXITY).map(([k, v]) => [k, v.hours])),
    { critical: [16, 40], high: [6, 16], medium: [2, 6], low: [0, 2] })
})

test('S2S-107: aviso solo si las horas no caben en el rango (extremos incluidos)', () => {
  assert.equal(complexityHoursWarning('medium', 2), null)
  assert.equal(complexityHoursWarning('medium', 6), null)
  assert.deepEqual(complexityHoursWarning('medium', 12), { range: [2, 6], split: false })
  assert.deepEqual(complexityHoursWarning('critical', 60), { range: [16, 40], split: true })
  assert.equal(complexityHoursWarning('low', null), null)
  assert.equal(complexityHoursWarning('desconocida', 3), null)
})

test('S2S-107: filtro por complejidad (las tareas sin complejidad cuentan como media)', () => {
  const tasks = [{ id: 1, complexity: 'high' }, { id: 2, complexity: 'low' }, { id: 3 }]
  assert.deepEqual(filterTasks(tasks, { complexity: 'high' }).map((t) => t.id), [1])
  assert.deepEqual(filterTasks(tasks, { complexity: 'medium' }).map((t) => t.id), [3])
  assert.equal(countActiveFilters({ complexity: 'low' }), 1)
})
