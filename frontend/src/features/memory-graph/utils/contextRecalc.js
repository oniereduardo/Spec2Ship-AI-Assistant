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
    // S2S-088: los agentes ya tienen las reglas obligatorias en sus instrucciones y las piden como referencia
    // (orch y get_task_context lo hacen por defecto): la vista previa muestra lo mismo que reciben
    known_rules: '*',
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

/**
 * Controlador de ciclo de vida para el recálculo del Contexto IA compatible con
 * React 18 `<StrictMode>` (`mount -> unmount -> mount`): siempre restablece `mounted`
 * en `mount()` y garantiza que `onRecalculatingChange(false)` se dispare al finalizar
 * (tanto en éxito como en error) mientras el componente siga montado y sea la petición vigente.
 */
export function createContextRecalculator({ fetcher, minDurationMs = 650 }) {
  let mounted = false
  let seq = 0

  return {
    mount() {
      mounted = true
    },
    unmount() {
      mounted = false
    },
    isMounted() {
      return mounted
    },
    async run(
      { projectId, role = '', maxDepth = 2, maxNodes = 24 },
      { onStart, onSuccess, onError, onRecalculatingChange } = {},
    ) {
      if (!projectId || !mounted) return null
      const mySeq = ++seq
      onStart?.({ projectId, role, maxDepth })
      onRecalculatingChange?.(true)
      try {
        const data = await executeContextRecalculation({
          fetcher,
          params: { projectId, role, maxDepth, maxNodes },
          minDurationMs,
        })
        if (!mounted || seq !== mySeq) return null
        onSuccess?.({ projectId, role, maxDepth, data })
        return data
      } catch (err) {
        if (!mounted || seq !== mySeq) return null
        onError?.(err)
        return null
      } finally {
        if (mounted && seq === mySeq) {
          onRecalculatingChange?.(false)
        }
      }
    },
  }
}
