import test from 'node:test'
import assert from 'node:assert/strict'
import { easeOutCubic, getReducedMotion, runThemeWave } from '../src/shared/utils/motion.js'

test('easeOutCubic empieza en 0, termina en 1 y desacelera hacia el final', () => {
  assert.equal(easeOutCubic(0), 0)
  assert.equal(easeOutCubic(1), 1)
  assert.equal(easeOutCubic(-0.5), 0)
  assert.equal(easeOutCubic(1.5), 1)
  assert.ok(easeOutCubic(0.5) > 0.85 && easeOutCubic(0.5) < 0.9)
})

test('getReducedMotion es seguro fuera del navegador (SSR/Node)', () => {
  assert.equal(getReducedMotion(), false)
})

test('runThemeWave ejecuta applyFn directamente fuera del navegador', () => {
  let called = 0
  runThemeWave(() => { called += 1 }, { x: 100, y: 20 })
  assert.equal(called, 1)
})
