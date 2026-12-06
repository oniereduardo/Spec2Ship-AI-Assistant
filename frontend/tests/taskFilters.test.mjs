import { test } from 'node:test'
import assert from 'node:assert/strict'
import { countActiveFilters, filterTasks } from '../src/features/kanban/utils/taskFilters.js'

const SAMPLE = [
  { id: 1, code: 'NP-001', title: 'Pago biométrico', description: 'Huella y FaceID', agent: 'Claude Code', priority: 'high', tags: ['seguridad', 'ui'], sprint: 'Sprint 12' },
  { id: 2, code: 'NW-002', title: 'Estado vacío', description: 'Lista sin movimientos', agent: 'Antigravity', priority: 'medium', tags: ['ui'], sprint: 'Sprint 13' },
  { id: 3, code: 'EZ-003', title: 'Cola offline', description: 'Isar DB', agent: '', priority: 'critical', tags: ['blocked'], sprint: '' },
]

test('filtra por agente, prioridad, etiqueta, sprint y texto sin tildes', () => {
  assert.deepEqual(filterTasks(SAMPLE, { agent: 'Antigravity' }).map((t) => t.id), [2])
  assert.deepEqual(filterTasks(SAMPLE, { agent: '__none__' }).map((t) => t.id), [3])
  assert.deepEqual(filterTasks(SAMPLE, { priority: 'critical' }).map((t) => t.id), [3])
  assert.deepEqual(filterTasks(SAMPLE, { tag: 'ui' }).map((t) => t.id), [1, 2])
  assert.deepEqual(filterTasks(SAMPLE, { sprint: 'Sprint 12' }).map((t) => t.id), [1])
  assert.deepEqual(filterTasks(SAMPLE, { sprint: '__none__' }).map((t) => t.id), [3])
  assert.deepEqual(filterTasks(SAMPLE, { q: 'biometrico huella' }).map((t) => t.id), [1])
  assert.deepEqual(filterTasks(SAMPLE, { q: 'vacio', tag: 'ui' }).map((t) => t.id), [2])
})

test('cuenta filtros activos correctamente', () => {
  assert.equal(countActiveFilters({}), 0)
  assert.equal(countActiveFilters({ q: '  ', agent: 'Antigravity', priority: 'high' }), 2)
})
