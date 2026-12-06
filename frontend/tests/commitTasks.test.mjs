import { test } from 'node:test'
import assert from 'node:assert/strict'
import { splitCommitSubject } from '../src/shared/utils/commitTasks.js'

test('enlaza un código de tarea dentro del asunto del commit', () => {
  const parts = splitCommitSubject('fix(NW-042): corregir inicio', { 'NW-042': 233 })
  assert.deepEqual(parts, [
    { text: 'fix(', task: null },
    { text: 'NW-042', task: { id: 233, code: 'NW-042' } },
    { text: '): corregir inicio', task: null },
  ])
})

test('enlaza varios códigos sin distinguir mayúsculas', () => {
  const parts = splitCommitSubject('feat: NW-041 y nw-042 listos', { 'NW-041': 230, 'NW-042': 233 })
  assert.deepEqual(parts, [
    { text: 'feat: ', task: null },
    { text: 'NW-041', task: { id: 230, code: 'NW-041' } },
    { text: ' y ', task: null },
    { text: 'nw-042', task: { id: 233, code: 'NW-042' } },
    { text: ' listos', task: null },
  ])
})

test('no confunde prefijos como CD-5 dentro de CD-50', () => {
  const parts = splitCommitSubject('feat(CD-50): otra tarea', { 'CD-5': 5 })
  assert.deepEqual(parts, [{ text: 'feat(CD-50): otra tarea', task: null }])

  const both = splitCommitSubject('feat(CD-50): incluye CD-5', { 'CD-5': 5, 'CD-50': 50 })
  assert.deepEqual(both, [
    { text: 'feat(', task: null },
    { text: 'CD-50', task: { id: 50, code: 'CD-50' } },
    { text: '): incluye ', task: null },
    { text: 'CD-5', task: { id: 5, code: 'CD-5' } },
  ])
})

test('sin mapa o sin coincidencias devuelve el texto íntegro', () => {
  assert.deepEqual(splitCommitSubject('chore: inicio', null), [{ text: 'chore: inicio', task: null }])
  assert.deepEqual(splitCommitSubject('chore: inicio', {}), [{ text: 'chore: inicio', task: null }])
  assert.deepEqual(splitCommitSubject('chore: inicio', { 'NP-001': 1 }), [{ text: 'chore: inicio', task: null }])
})
