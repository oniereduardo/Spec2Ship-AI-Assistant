/**
 * Determina si un evento de puntero/ratón ocurrió fuera del contenedor `container`.
 * Prioriza `composedPath()` para mantener precisión ante desmontajes o Shadow DOM,
 * con respaldo en `container.contains(event.target)`.
 */
export function isOutsideElement(container, event) {
  if (!container || !event) return false
  if (typeof event.composedPath === 'function') {
    const path = event.composedPath()
    if (Array.isArray(path) && path.length > 0) {
      return !path.includes(container)
    }
  }
  const target = event.target
  if (!target || typeof container.contains !== 'function') return false
  return !container.contains(target)
}
