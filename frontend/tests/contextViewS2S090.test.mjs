import test from 'node:test'
import assert from 'node:assert/strict'

import {
  agentPayload,
  approxTokens,
  countByKind,
  depthLabel,
  groupContextItems,
  relevance,
  tokenBudget,
} from '../src/features/memory-graph/utils/contextView.js'

const node = (id, kind, label = id) => ({ id, node_kind: kind, label })
const CTX = {
  project_id: 'spec2ship',
  estimated_tokens: 100,
  truncated: true,
  mandatory_rules: [{ id: 'rule:a' }, { id: 'rule:b' }],
  items: [
    { node: node('rule:b', 'business_rule', 'Regla B'), depth: 1, score: 18.5 },
    { node: node('api:z', 'contract', 'Z'), depth: 0, score: 10 },
    { node: node('rule:a', 'business_rule', 'Regla A'), depth: 1, score: 18.5 },
    { node: node('uc:1', 'use_case'), depth: 0, score: 12 },
    { node: node('api:a', 'contract', 'A'), depth: 1, score: 15 },
    { node: node('rule:local', 'business_rule', 'Local'), depth: 2, score: 4 },
    { node: node('raro', 'desconocido'), depth: 0, score: 1 },
  ],
}

test('groupContextItems: reglas obligatorias primero y luego un grupo por tipo, ordenado por relevancia', () => {
  const groups = groupContextItems(CTX)
  assert.deepEqual(groups.map((g) => g.id), ['mandatory', 'use_case', 'contract', 'business_rule'])
  assert.equal(groups[0].mandatory, true)
  assert.deepEqual(groups[0].items.map((it) => it.node.id), ['rule:a', 'rule:b'])
  assert.deepEqual(groups.find((g) => g.id === 'contract').items.map((it) => it.node.id), ['api:a', 'api:z'])
  // Tipo desconocido → caso de uso; la regla no obligatoria va en su propio grupo
  assert.deepEqual(groups.find((g) => g.id === 'use_case').items.map((it) => it.node.id), ['uc:1', 'raro'])
  assert.deepEqual(groups.find((g) => g.id === 'business_rule').items.map((it) => it.node.id), ['rule:local'])
})

test('groupContextItems tolera contextos vacíos o incompletos', () => {
  assert.deepEqual(groupContextItems(null), [])
  assert.deepEqual(groupContextItems({ items: [{ depth: 0 }] }), [])
})

test('countByKind cuenta todos los nodos (también las reglas obligatorias) en el orden de los grupos', () => {
  assert.deepEqual(countByKind(CTX), [
    { kind: 'use_case', count: 2 },
    { kind: 'contract', count: 2 },
    { kind: 'business_rule', count: 3 },
  ])
})

test('relevance es relativa al máximo, acotada y con un mínimo visible', () => {
  assert.equal(relevance(18.5, 18.5), 1)
  assert.equal(relevance(9.25, 18.5), 0.5)
  assert.equal(relevance(0, 10), 0.06)
  assert.equal(relevance(5, 0), 0)
  assert.equal(relevance('x', 10), 0)
})

test('tokenBudget mide la respuesta real y la compara con lo declarado y el máximo', () => {
  const b = tokenBudget(CTX, 2000)
  assert.equal(b.real, approxTokens(JSON.stringify(CTX)))
  assert.equal(b.declared, 100)
  assert.equal(b.level, 'ok')
  assert.equal(b.truncated, true)
  const big = { ...CTX, items: Array.from({ length: 200 }, (_, i) => ({ node: node(`n${i}`, 'contract', 'x'.repeat(80)), depth: 0, score: 1 })) }
  const bb = tokenBudget(big, 2000)
  assert.ok(bb.over && bb.pct === 1 && bb.level === 'bad')
  assert.equal(tokenBudget(null), null)
})

test('agentPayload devuelve la respuesta tal cual (JSON) y depthLabel describe el grado', () => {
  assert.deepEqual(JSON.parse(agentPayload(CTX)), CTX)
  assert.equal(agentPayload(null), '')
  assert.equal(depthLabel(0, false), 'propio')
  assert.equal(depthLabel(2, false), '2.º grado')
  assert.equal(depthLabel(1, true), '1st hop')
  assert.equal(depthLabel(3, true), '3rd hop')
})

test('S2S-088: reglas obligatorias que llegan solo en mandatory_rules (sin repetirse como nodos)', async () => {
  const { contextSize } = await import('../src/features/memory-graph/utils/contextView.js')
  const ctx = {
    mandatory_rules: [{ id: 'rule:x', label: 'Regla X', path: 'core-rules/x.md' }, { id: 'rule:y', label: 'Regla Y' }],
    items: [{ node: node('api:1', 'contract'), depth: 0, score: 3 }],
  }
  const groups = groupContextItems(ctx)
  assert.deepEqual(groups.map((g) => g.id), ['mandatory', 'contract'])
  assert.deepEqual(groups[0].items.map((it) => [it.node.id, it.node.canonical_key]), [['rule:x', 'core-rules/x.md'], ['rule:y', 'rule:y']])
  assert.deepEqual(countByKind(ctx), [{ kind: 'contract', count: 1 }, { kind: 'business_rule', count: 2 }])
  assert.equal(contextSize(ctx), 3)
  assert.equal(contextSize(CTX), 7) // formato anterior: reglas también en items, sin contar dos veces
})
