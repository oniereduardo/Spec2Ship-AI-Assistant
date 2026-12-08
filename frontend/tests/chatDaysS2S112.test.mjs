// S2S-112: los días del chat («Hoy», «Ayer») se cuentan con el reloj de la máquina, no con la zona del navegador,
// que puede estar desfasada (Chrome da UTC−5 para Cuba en diciembre mientras macOS usa UTC−4).
import test from 'node:test'
import assert from 'node:assert/strict'
import { dayKey, dayLabel, fmtDateTime, setMachineOffset } from '../src/shared/utils/util.js'

const MSG = '2026-12-08T04:48:48+00:00' // 00:48 del 8 en UTC−4; 23:48 del 7 en UTC−5
const NOW = '2026-12-08T07:31:00Z'

test('con el desfase de la máquina (UTC−4) un mensaje de pasada la medianoche es de hoy', () => {
  setMachineOffset(-240)
  assert.equal(dayLabel(MSG, 'es', NOW), 'Hoy')
  assert.equal(dayLabel(MSG, 'en', NOW), 'Today')
  assert.equal(dayKey(MSG), dayKey(NOW))
  assert.match(fmtDateTime(MSG, 'es'), /0?0:48/)
})

test('con UTC−5 el mismo mensaje cae en ayer', () => {
  setMachineOffset(-300)
  assert.equal(dayLabel(MSG, 'es', NOW), 'Ayer')
  assert.notEqual(dayKey(MSG), dayKey(NOW))
})

test('días de esta semana por nombre y fechas más antiguas con su día y mes', () => {
  setMachineOffset(0)
  assert.equal(dayLabel('2026-12-05T12:00:00Z', 'es', NOW), 'Sábado')
  assert.equal(dayLabel('2026-11-20T12:00:00Z', 'es', NOW), '20 de noviembre')
  assert.match(dayLabel('2025-11-20T12:00:00Z', 'es', NOW), /2025/)
})

test('sin desfase de la máquina usa la zona del navegador', () => {
  setMachineOffset(undefined)
  const local = new Date(MSG)
  const key = `${local.getFullYear()}-${local.getMonth()}-${local.getDate()}`
  assert.equal(dayKey(MSG), key)
})
