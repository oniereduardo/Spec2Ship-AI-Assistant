import test from 'node:test'
import assert from 'node:assert/strict'
import { diffLines } from '../src/shared/utils/diff.js'

test('detecta líneas añadidas en un JSON de hooks', () => {
  const before = '{\n  "theme": "dark"\n}\n'
  const after = '{\n  "theme": "dark",\n  "hooks": {\n    "SessionStart": []\n  }\n}\n'
  const d = diffLines(before, after)
  assert.ok(d.some((x) => x.kind === 'add' && x.text.includes('"hooks"')))
  assert.ok(d.some((x) => x.kind === 'ctx' && x.text.trim() === '{'))
})

test('archivo nuevo marca todas las líneas como añadidas', () => {
  const d = diffLines('', 'line1\nline2\n')
  assert.deepEqual(d, [
    { kind: 'add', text: 'line1' },
    { kind: 'add', text: 'line2' },
  ])
})

test('retirar archivo completo marca todas las líneas como eliminadas', () => {
  const d = diffLines('a\nb\n', '')
  assert.deepEqual(d, [
    { kind: 'del', text: 'a' },
    { kind: 'del', text: 'b' },
  ])
})
