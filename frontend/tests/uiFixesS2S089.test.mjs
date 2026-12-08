import test from 'node:test'
import assert from 'node:assert/strict'

import { isInstalledInAgent, normalizeAgentNames } from '../src/features/integrations/utils/mcpAgents.js'
import { resolveActiveTrafficLinkIds } from '../src/features/memory-graph/utils/activeTraffic.js'
import { isOutsideElement } from '../src/shared/utils/outsideClick.js'

const SAMPLE_LINKS = [
  { id: 'e-s2s-rule', source: 'project:spec2ship', target: 'rule:core:02-commit-standard', type: 'GOVERNED_BY' },
  { id: 'e-np-rule', source: 'project:novapay', target: 'rule:core:02-commit-standard', type: 'GOVERNED_BY' },
  { id: 'e-s2s-uc1', source: 'spec2ship:uc:mcps', target: 'project:spec2ship', type: 'belongs_to' },
  { id: 'e-s2s-uc2', source: 'spec2ship:uc:tasks', target: 'project:spec2ship', type: 'belongs_to' },
  { id: 'e-np-api', source: 'project:novapay', target: 'canonical:api:rest:POST:/api/v1/transfers', type: 'EXPOSES' },
  { id: 'e-nw-api', source: 'project:novawallet', target: 'canonical:api:rest:POST:/api/v1/transfers', type: 'CONSUMES' },
  { id: 'e-api-rule', source: 'canonical:api:rest:POST:/api/v1/transfers', target: 'rule:core:security', type: 'GOVERNED_BY' },
  { id: 'e-np-other', source: 'project:novapay', target: 'canonical:api:rest:GET:/api/v1/health', type: 'EXPOSES' },
  { id: 'e-uc-dep', source: 'spec2ship:uc:mcps', target: 'spec2ship:uc:tasks', type: 'depends_on' },
]

// ── CA-01: Normalización de configuredAgents en McpsPage ────────────────────

test('normalizeAgentNames extrae nombres desde objetos de agente y cadenas sin fallar', () => {
  const configured = [
    { name: 'Antigravity', color: '#4C8DFF', configured: true, presence: 'online' },
    { name: 'Claude Code', color: '#D97757', configured: true, presence: 'idle' },
    'OpenCode',
    { name: 'antigravity' }, // duplicado case-insensitive
    { name: '   ' },
    null,
    undefined,
    42,
  ]
  assert.deepEqual(normalizeAgentNames(configured), ['Antigravity', 'Claude Code', 'OpenCode'])
  assert.deepEqual(normalizeAgentNames(null), [])
  assert.deepEqual(normalizeAgentNames([]), [])
})

test('isInstalledInAgent compara de forma segura sin lanzar con datos mixtos', () => {
  assert.equal(isInstalledInAgent(['Antigravity', 'Claude Code'], 'antigravity'), true)
  assert.equal(isInstalledInAgent(['claude-code'], 'Claude Code'), true)
  assert.equal(isInstalledInAgent(['Antigravity'], 'OpenCode'), false)
  assert.equal(isInstalledInAgent([null, 123, 'OpenCode'], 'opencode'), true)
  assert.equal(isInstalledInAgent(null, 'Antigravity'), false)
  assert.equal(isInstalledInAgent(['Antigravity'], { name: 'Antigravity' }), false)
})

// ── CA-02: Iluminación selectiva en EnterpriseMemoryGraph ───────────────────

test('resolveActiveTrafficLinkIds ignora eventos bulk o no-activity (0 aristas iluminadas)', () => {
  for (const ev of ['graph.synced', 'graph.updated', 'task.updated', 'log.created', 'message.created', 'artifact.created', 'test.created']) {
    const ids = resolveActiveTrafficLinkIds(
      { event: ev, payload: { project_id: 'spec2ship', spec2ship: { features: 10 }, novapay: { features: 5 } } },
      SAMPLE_LINKS,
    )
    assert.deepEqual(ids, [], `Evento ${ev} no debe iluminar aristas`)
  }
})

test('resolveActiveTrafficLinkIds nunca ilumina todas las aristas de un proyecto sin nodo concreto', () => {
  const ids = resolveActiveTrafficLinkIds(
    { event: 'graph.activity', payload: { agent: 'Claude Code', action: 'ping', project_id: 'spec2ship', node_id: 'project:spec2ship' } },
    SAMPLE_LINKS,
  )
  assert.deepEqual(ids, [])
})

test('read_memory_node en regla global solo ilumina las aristas GOVERNED_BY de esa regla', () => {
  const ids = resolveActiveTrafficLinkIds(
    {
      event: 'graph.activity',
      payload: {
        agent: 'Claude Code',
        action: 'read_memory_node',
        project_id: '',
        node_id: 'rule:core:02-commit-standard',
        node_ids: ['rule:core:02-commit-standard', 'project:spec2ship', 'project:novapay'],
      },
    },
    SAMPLE_LINKS,
  )
  assert.deepEqual(ids.sort(), ['e-np-rule', 'e-s2s-rule'])
})

test('test_api_endpoint ilumina únicamente la arista exacta del contrato probado en el proyecto', () => {
  const ids = resolveActiveTrafficLinkIds(
    {
      event: 'graph.activity',
      payload: {
        agent: 'Claude Code',
        action: 'test_api_endpoint',
        project_id: 'novapay',
        node_id: 'canonical:api:rest:POST:/api/v1/transfers',
        node_ids: ['project:novapay', 'canonical:api:rest:POST:/api/v1/transfers'],
      },
    },
    SAMPLE_LINKS,
  )
  assert.deepEqual(ids, ['e-np-api'])
})

test('inspect_contract sin project_id ilumina solo las conexiones directas de ese único contrato', () => {
  const ids = resolveActiveTrafficLinkIds(
    {
      event: 'graph.activity',
      payload: {
        agent: 'Claude Code',
        action: 'inspect_contract',
        node_id: 'canonical:api:rest:POST:/api/v1/transfers',
        canonical_key: 'api:rest:POST:/api/v1/transfers',
      },
    },
    SAMPLE_LINKS,
  )
  assert.deepEqual(ids.sort(), ['e-api-rule', 'e-np-api', 'e-nw-api'])
})

test('get_project_context ilumina únicamente las aristas de los nodos consultados (y soporta objetos source/target)', () => {
  const objLinks = SAMPLE_LINKS.map((l) => ({ ...l, source: { id: l.source }, target: { id: l.target } }))
  const ids = resolveActiveTrafficLinkIds(
    {
      event: 'graph.activity',
      payload: {
        agent: 'Claude Code',
        action: 'context',
        project_id: 'spec2ship',
        node_id: 'project:spec2ship',
        node_ids: ['rule:core:02-commit-standard', 'spec2ship:uc:mcps'],
      },
    },
    objLinks,
  )
  assert.deepEqual(ids.sort(), ['e-s2s-rule', 'e-s2s-uc1'])
})

test('resolveActiveTrafficLinkIds respeta edge_ids explícitos cuando el backend los envía', () => {
  const ids = resolveActiveTrafficLinkIds(
    {
      event: 'graph.activity',
      payload: { agent: 'Claude Code', action: 'custom', project_id: 'spec2ship', edge_ids: ['e-uc-dep'] },
    },
    SAMPLE_LINKS,
  )
  assert.deepEqual(ids, ['e-uc-dep'])
})

// ── CA-03 y CA-04: Detección de clic externo en NotificationCenter ──────────

test('isOutsideElement detecta clics fuera y dentro usando composedPath y fallback contains', () => {
  const insideChild = { id: 'notif-card' }
  const outsideCanvas = { id: 'force-graph-canvas' }
  const container = {
    contains(node) {
      return node === container || node === insideChild
    },
  }

  // Clic en canvas externo (composedPath no incluye el contenedor)
  assert.equal(isOutsideElement(container, { target: outsideCanvas, composedPath: () => [outsideCanvas, {}] }), true)
  // Clic dentro del panel o botón de campana
  assert.equal(isOutsideElement(container, { target: insideChild, composedPath: () => [insideChild, container] }), false)
  // Fallback sin composedPath
  assert.equal(isOutsideElement(container, { target: outsideCanvas }), true)
  assert.equal(isOutsideElement(container, { target: insideChild }), false)
  // Entradas nulas seguras (CA-04)
  assert.equal(isOutsideElement(null, { target: outsideCanvas }), false)
  assert.equal(isOutsideElement(container, null), false)
})

test('S2S-089: la vista previa del contexto desde el panel (sin agente) no ilumina ninguna conexión', () => {
  const payload = {
    action: 'context',
    project_id: 'spec2ship',
    node_id: 'project:spec2ship',
    node_ids: ['rule:core:02-commit-standard', 'spec2ship:uc:mcps'],
  }
  assert.deepEqual(resolveActiveTrafficLinkIds({ event: 'graph.activity', payload }, SAMPLE_LINKS), [])
  assert.deepEqual(resolveActiveTrafficLinkIds({ event: 'graph.activity', payload: { ...payload, agent: '  ' } }, SAMPLE_LINKS), [])
  assert.deepEqual(
    resolveActiveTrafficLinkIds({ event: 'graph.activity', payload: { ...payload, agent: 'Antigravity' } }, SAMPLE_LINKS).sort(),
    ['e-s2s-rule', 'e-s2s-uc1'],
  )
})

test('S2S-089: edge_ids explícitos sin agente tampoco iluminan', () => {
  const ids = resolveActiveTrafficLinkIds(
    { event: 'graph.activity', payload: { action: 'custom', project_id: 'spec2ship', edge_ids: ['e-uc-dep'] } },
    SAMPLE_LINKS,
  )
  assert.deepEqual(ids, [])
})
