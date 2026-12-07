import test from 'node:test'
import assert from 'node:assert/strict'

import {
  buildContextRequestPath,
  executeContextRecalculation,
  matchesCachedContext,
} from '../src/features/memory-graph/utils/contextRecalc.js'

test('buildContextRequestPath construye la query normalizada y omite role vacío', () => {
  assert.equal(
    buildContextRequestPath({ projectId: 'spec2ship', role: 'architect', maxDepth: 2, maxNodes: 24 }),
    '/api/graph/context?project_id=spec2ship&max_depth=2&max_nodes=24&role=architect',
  )
  assert.equal(
    buildContextRequestPath({ projectId: 'novapay', role: '', maxDepth: 5 }),
    '/api/graph/context?project_id=novapay&max_depth=3&max_nodes=24',
  )
  assert.equal(buildContextRequestPath({ projectId: '   ' }), null)
  assert.equal(buildContextRequestPath({}), null)
})

test('matchesCachedContext solo acierta cuando proyecto, rol y profundidad coinciden exactamente', () => {
  const cache = { projectId: 'spec2ship', role: 'backend_dev', maxDepth: 2, data: { items: [] } }
  assert.equal(matchesCachedContext(cache, { projectId: 'spec2ship', role: 'backend_dev', maxDepth: 2 }), true)
  assert.equal(matchesCachedContext(cache, { projectId: 'spec2ship', role: 'architect', maxDepth: 2 }), false)
  assert.equal(matchesCachedContext(cache, { projectId: 'novapay', role: 'backend_dev', maxDepth: 2 }), false)
  assert.equal(matchesCachedContext(cache, { projectId: 'spec2ship', role: 'backend_dev', maxDepth: 3 }), false)
  assert.equal(matchesCachedContext(null, { projectId: 'spec2ship' }), false)
})

test('executeContextRecalculation invoca el endpoint correcto y respeta minDurationMs', async () => {
  let seenPath = ''
  const t0 = Date.now()
  const res = await executeContextRecalculation({
    fetcher: async (path) => {
      seenPath = path
      return { items: [{ node: { id: 'n1' } }], estimated_tokens: 420 }
    },
    params: { projectId: 'spec2ship', role: 'frontend_dev', maxDepth: 1 },
    minDurationMs: 40,
  })
  const elapsed = Date.now() - t0
  assert.equal(seenPath, '/api/graph/context?project_id=spec2ship&max_depth=1&max_nodes=24&role=frontend_dev')
  assert.equal(res.estimated_tokens, 420)
  assert.ok(elapsed >= 30, `Esperado >= 30ms para visibilidad del spinner, obtenido ${elapsed}ms`)
})

test('executeContextRecalculation propaga errores inmediatamente y rechaza sin projectId', async () => {
  await assert.rejects(
    () => executeContextRecalculation({ fetcher: async () => ({}), params: { projectId: '' }, minDurationMs: 0 }),
    /Missing project_id/,
  )
  await assert.rejects(
    () =>
      executeContextRecalculation({
        fetcher: async () => {
          throw new Error('500 context error')
        },
        params: { projectId: 'spec2ship', role: 'architect', maxDepth: 2 },
        minDurationMs: 200,
      }),
    /500 context error/,
  )
})
