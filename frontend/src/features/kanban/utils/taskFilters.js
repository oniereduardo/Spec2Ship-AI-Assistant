export const DEFAULT_FILTERS = { q: '', agent: '', priority: '', complexity: '', tag: '', sprint: '' }

const fold = (s) => String(s ?? '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')

export function filterTasks(tasks, raw) {
  const f = { ...DEFAULT_FILTERS, ...(raw ?? {}) }
  const terms = fold(f.q).split(/\s+/).filter(Boolean)
  return (tasks ?? []).filter((t) => {
    if (f.agent === '__none__' && t.agent) return false
    if (f.agent && f.agent !== '__none__' && t.agent !== f.agent) return false
    if (f.priority && t.priority !== f.priority) return false
    if (f.complexity && (t.complexity || 'medium') !== f.complexity) return false
    if (f.tag && !(t.tags ?? []).includes(f.tag)) return false
    if (f.sprint === '__none__' && t.sprint) return false
    if (f.sprint && f.sprint !== '__none__' && t.sprint !== f.sprint) return false
    if (terms.length) {
      const hay = fold([t.code, t.title, t.description, t.agent, t.sprint, ...(t.tags ?? [])].join(' '))
      if (!terms.every((term) => hay.includes(term))) return false
    }
    return true
  })
}

export function countActiveFilters(raw) {
  const f = { ...DEFAULT_FILTERS, ...(raw ?? {}) }
  return Object.values(f).filter((v) => String(v ?? '').trim() !== '').length
}
