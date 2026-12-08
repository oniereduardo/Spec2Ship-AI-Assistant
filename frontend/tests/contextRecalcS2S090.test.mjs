import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

import {
  buildContextRequestPath,
  createContextRecalculator,
  executeContextRecalculation,
  matchesCachedContext,
} from '../src/features/memory-graph/utils/contextRecalc.js'

const __dirname = dirname(fileURLToPath(import.meta.url))

test('buildContextRequestPath construye la query normalizada y omite role vacío', () => {
  assert.equal(
    buildContextRequestPath({ projectId: 'spec2ship', role: 'architect', maxDepth: 2, maxNodes: 24 }),
    '/api/graph/context?project_id=spec2ship&max_depth=2&max_nodes=24&known_rules=*&role=architect',
  )
  assert.equal(
    buildContextRequestPath({ projectId: 'novapay', role: '', maxDepth: 5 }),
    '/api/graph/context?project_id=novapay&max_depth=3&max_nodes=24&known_rules=*',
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
  assert.equal(seenPath, '/api/graph/context?project_id=spec2ship&max_depth=1&max_nodes=24&known_rules=*&role=frontend_dev')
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

// ── S2S-091: Regresión React 18 <StrictMode> (no quedarse en Recalculando…) ─

test('createContextRecalculator vuelve a false tras ciclo mount -> unmount -> mount de React 18 StrictMode', async () => {
  const states = []
  let modalOpen = true
  let cached = null

  const ctrl = createContextRecalculator({
    fetcher: async () => ({ items: [{ node: { id: 'r1' } }], estimated_tokens: 310 }),
    minDurationMs: 20,
  })

  // Simula el doble ciclo de useEffect en React 18 <StrictMode>: mount -> cleanup -> remount.
  ctrl.mount()
  ctrl.unmount()
  ctrl.mount()
  assert.equal(ctrl.isMounted(), true)

  const res = await ctrl.run(
    { projectId: 'spec2ship', role: 'backend_dev', maxDepth: 2 },
    {
      onStart: () => { modalOpen = false },
      onRecalculatingChange: (v) => states.push(v),
      onSuccess: (payload) => { cached = payload },
      onError: () => assert.fail('No debía invocar onError en caso exitoso'),
    },
  )

  assert.equal(modalOpen, false, 'El modal debe ocultarse inmediatamente al iniciar el recálculo')
  assert.deepEqual(states, [true, false], 'El indicador Recalculando… debe volver a false al concluir')
  assert.equal(res?.estimated_tokens, 310)
  assert.equal(cached?.projectId, 'spec2ship')
  assert.equal(cached?.role, 'backend_dev')
})

test('createContextRecalculator restaura recalculating=false ante error HTTP bajo StrictMode', async () => {
  const states = []
  let seenErr = null

  const ctrl = createContextRecalculator({
    fetcher: async () => { throw new Error('502 Bad Gateway') },
    minDurationMs: 20,
  })
  ctrl.mount()
  ctrl.unmount()
  ctrl.mount()

  await ctrl.run(
    { projectId: 'spec2ship', role: 'architect', maxDepth: 2 },
    {
      onRecalculatingChange: (v) => states.push(v),
      onSuccess: () => assert.fail('No debía invocar onSuccess ante error'),
      onError: (e) => { seenErr = e },
    },
  )

  assert.deepEqual(states, [true, false], 'El botón Contexto IA debe restaurarse incluso si la API falla')
  assert.match(seenErr?.message || '', /502 Bad Gateway/)
})

test('createContextRecalculator descarta respuestas obsoletas y respeta desmontaje real en vuelo', async () => {
  const resolvers = []
  const ctrl = createContextRecalculator({
    fetcher: () => new Promise((r) => resolvers.push(r)),
    minDurationMs: 0,
  })
  ctrl.mount()

  const states = []
  const successes = []
  const p1 = ctrl.run(
    { projectId: 'spec2ship', role: 'architect', maxDepth: 1 },
    {
      onRecalculatingChange: (v) => states.push(`p1:${v}`),
      onSuccess: ({ data }) => successes.push(data.tag),
    },
  )
  const p2 = ctrl.run(
    { projectId: 'spec2ship', role: 'qa_engineer', maxDepth: 2 },
    {
      onRecalculatingChange: (v) => states.push(`p2:${v}`),
      onSuccess: ({ data }) => successes.push(data.tag),
    },
  )

  // Esperar un microtick a que ambos fetchers estén registrados
  await Promise.resolve()
  resolvers[0]({ tag: 'stale' })
  await p1
  assert.deepEqual(successes, [], 'La petición obsoleta no debe sobrescribir caché ni apagar spinner')
  assert.deepEqual(states, ['p1:true', 'p2:true'])

  resolvers[1]({ tag: 'fresh' })
  await p2
  assert.deepEqual(successes, ['fresh'])
  assert.deepEqual(states, ['p1:true', 'p2:true', 'p2:false'])

  // Desmontaje real en vuelo: no debe disparar callbacks post-unmount
  const postUnmount = []
  const p3 = ctrl.run(
    { projectId: 'spec2ship', role: 'architect', maxDepth: 2 },
    {
      onRecalculatingChange: (v) => postUnmount.push(v),
      onSuccess: () => postUnmount.push('success'),
    },
  )
  await Promise.resolve()
  ctrl.unmount()
  resolvers[2]({ tag: 'after-unmount' })
  await p3
  assert.deepEqual(postUnmount, [true], 'Tras unmount() real no deben ejecutarse setState tardíos')
})

test('NetworkPage usa createContextRecalculator con mount() y unmount() compatibles con StrictMode', () => {
  const src = readFileSync(resolve(__dirname, '../src/pages/NetworkPage.jsx'), 'utf8')
  assert.match(src, /createContextRecalculator/)
  assert.match(src, /ctrl\.mount\(\)/)
  assert.match(src, /ctrl\.unmount\(\)/)
  assert.doesNotMatch(src, /useEffect\(\(\)\s*=>\s*\(\)\s*=>\s*\{\s*mountedRef\.current\s*=\s*false\s*\},\s*\[\]\)/)
})
