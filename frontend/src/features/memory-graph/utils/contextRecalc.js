/**
 * Construye la ruta de consulta para `GET /api/graph/context` con los filtros
 * elegidos en el modal de Contexto IA.
 */
export function buildContextRequestPath({ projectId, role = '', maxDepth = 2, maxNodes = 24 } = {}) {
  const pid = typeof projectId === 'string' ? projectId.trim() : ''
  if (!pid) return null
  const depth = Number.isFinite(Number(maxDepth)) ? Math.max(1, Math.min(3, Number(maxDepth))) : 2
  const nodes = Number.isFinite(Number(maxNodes)) ? Math.max(1, Number(maxNodes)) : 24
  const qs = new URLSearchParams({
    project_id: pid,
    max_depth: String(depth),
    max_nodes: String(nodes),
  })
  if (typeof role === 'string' && role.trim()) qs.set('role', role.trim())
  return `/api/graph/context?${qs.toString()}`
}

/** Comprueba si el contexto en caché corresponde exactamente a la selección actual. */
export function matchesCachedContext(cache, { projectId, role = '', maxDepth = 2 } = {}) {
  if (!cache || !cache.data) return false
  return (
    cache.projectId === projectId &&
    (cache.role || '') === (role || '') &&
    Number(cache.maxDepth ?? 2) === Number(maxDepth ?? 2)
  )
}

/**
 * Ejecuta el recálculo del contexto garantizando una duración mínima perceptible
 * para el indicador de carga («Recalculando…») sin sumar latencia a respuestas lentas.
 */
export async function executeContextRecalculation({
  fetcher,
  params,
  minDurationMs = 650,
}) {
  const path = buildContextRequestPath(params)
  if (!path) {
    throw new Error('Missing project_id')
  }
  const wait = minDurationMs > 0
    ? new Promise((resolve) => setTimeout(resolve, minDurationMs))
    : Promise.resolve()

  const [result] = await Promise.all([
    Promise.resolve().then(() => fetcher(path)),
    wait,
  ])
  return result
}
