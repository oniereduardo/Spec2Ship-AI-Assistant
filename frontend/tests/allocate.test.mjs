import { test } from 'node:test'
import assert from 'node:assert/strict'
import { allocate } from '../src/shared/utils/allocate.js'

const sum = (a) => a.reduce((x, y) => x + y, 0)

test('cubre exactamente los días laborables', () => {
  for (const [hours, total] of [[[12, 6, 20], 21], [[1, 1, 1, 1], 20], [[40, 3, 3, 3, 3], 22], [[8], 21]]) {
    assert.equal(sum(allocate(hours, total)), total, `${hours} → ${total}`)
  }
})

test('cada tarea tiene al menos un día', () => {
  const d = allocate([100, 1, 1, 1], 10)
  assert.ok(d.every((x) => x >= 1))
  assert.equal(sum(d), 10)
})

test('reparto proporcional con restos mayores', () => {
  assert.deepEqual(allocate([12, 6, 20], 21), [7, 3, 11])
})

test('más tareas que días: un día cada una', () => {
  assert.deepEqual(allocate([5, 5, 5], 2), [1, 1, 1])
})

test('sin horas se reparte a partes iguales', () => {
  assert.deepEqual(allocate([0, 0], 10), [5, 5])
  assert.deepEqual(allocate([], 10), [])
})
