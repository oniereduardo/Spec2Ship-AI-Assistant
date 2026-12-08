// Constantes y helpers del sistema de diseño.

// Color fijo por proyecto (se reutiliza en badges, columnas, sinapsis y minimapa).
export const PROJECT_PALETTE = ['#7C7CF0', '#2FB67C', '#E5A04B', '#E06C9F', '#4CB8C4', '#82AAFF', '#F5B17A']

export function projectColor(p, index = 0) {
  return p?.color || PROJECT_PALETTE[index % PROJECT_PALETTE.length]
}

// Columnas del tablero (diseño) ← estados del backend.
export const COLUMNS = [
  { id: 'planning', label: 'Planificación', color: '#8B93A1', statuses: ['pending', 'planning'] },
  { id: 'implementation', label: 'Implementación', color: '#4C8DFF', statuses: ['in_progress'] },
  { id: 'testing', label: 'Pruebas / QA', color: '#D29922', statuses: ['testing'] },
  { id: 'done', label: 'Completadas', color: '#2FB67C', statuses: ['done'] },
]
export const COLUMN_TARGET = { planning: 'planning', implementation: 'in_progress', testing: 'testing', done: 'done' }
export const STATUS = {
  pending: { label: 'Pendiente', color: '#8B93A1' },
  planning: { label: 'Planificación', color: '#8B93A1' },
  in_progress: { label: 'Implementación', color: '#4C8DFF' },
  testing: { label: 'Pruebas / QA', color: '#D29922' },
  done: { label: 'Completada', color: '#2FB67C' },
}
export const PRIORITY = {
  critical: { label: 'Urgente', color: '#F05252', n: 3 },
  high: { label: 'Alta', color: '#F08A3C', n: 3 },
  medium: { label: 'Media', color: '#D29922', n: 2 },
  low: { label: 'Baja', color: '#8B93A1', n: 1 },
}
// S2S-107: complejidad = cuánto cuesta (rango de horas y si el plan necesita aprobación); la prioridad decide el orden
export const COMPLEXITY = {
  critical: { label: 'Crítica', color: '#C062E8', hours: [16, 40] },
  high: { label: 'Alta', color: '#7C7CF0', hours: [6, 16] },
  medium: { label: 'Media', color: '#4C8DFF', hours: [2, 6] },
  low: { label: 'Baja', color: '#8B93A1', hours: [0, 2] },
}

/** Aviso si las horas no caben en el rango de la complejidad (mismo criterio que el backend); null si caben. */
export function complexityHoursWarning(complexity, hours) {
  const range = COMPLEXITY[complexity]?.hours
  if (!range || hours == null || Number.isNaN(Number(hours))) return null
  const h = Number(hours)
  return h < range[0] || h > range[1] ? { range, split: h > COMPLEXITY.critical.hours[1] } : null
}

export const TASK_TYPE = {
  feature: { label: 'Nueva Funcionalidad', color: '#4C8DFF' },
  modification: { label: 'Modificación', color: '#7C7CF0' },
  bugfix: { label: 'Bugfix', color: '#F05252' },
  refactor: { label: 'Refactor', color: '#2FB67C' },
}
// Estados de los casos de uso en la red.
export const UCST = {
  planned: { label: 'Planificado', color: '#8B93A1' },
  implemented: { label: 'Implementado', color: '#4C8DFF' },
  tested: { label: 'Testeado', color: '#2FB67C' },
}

export function tint(hex, a) {
  if (!hex || hex[0] !== '#') return `rgba(139,147,161,${a})`
  const n = parseInt(hex.slice(1), 16)
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`
}

// S2S-112: hora de la máquina donde corre Spec2Ship. El backend envía su desfase (utc_offset_min) con los ajustes; con él
// el panel agrupa por día y muestra horas con el reloj del sistema aunque la tabla de zonas del navegador no coincida.
let machineOffsetMin = null
export function setMachineOffset(min) { machineOffsetMin = Number.isFinite(min) ? min : null }

/** Fecha «de pared» de la máquina: un Date cuyos campos UTC (getUTCDate, getUTCHours…) son la hora local del sistema. */
export function wallClock(iso = Date.now()) {
  const d = new Date(iso)
  const off = machineOffsetMin ?? -d.getTimezoneOffset()
  return new Date(d.getTime() + off * 60000)
}

/** Fecha y hora completas con el reloj de la máquina (para los títulos de las horas). */
export function fmtDateTime(iso, lang = 'es') {
  return wallClock(iso).toLocaleString(lang === 'en' ? 'en' : 'es', { timeZone: 'UTC', dateStyle: 'medium', timeStyle: 'short' })
}

// Los días se cuentan con el reloj de la máquina (wallClock: sus campos UTC son la hora local del sistema), no con la
// zona horaria del navegador, que puede estar desfasada (S2S-112).
const startOfDay = (d) => Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate())

/** Clave del día local de un mensaje, para agruparlos. */
export function dayKey(iso) {
  const d = wallClock(iso)
  return `${d.getUTCFullYear()}-${d.getUTCMonth()}-${d.getUTCDate()}`
}

/** «Hoy», «Ayer», el día de la semana si es de esta semana, o la fecha («8 de diciembre», con año si no es este). */
export function dayLabel(iso, lang = 'es', nowIso = Date.now()) {
  const en = lang === 'en'
  const d = wallClock(iso)
  const now = wallClock(nowIso)
  const days = Math.round((startOfDay(now) - startOfDay(d)) / 86400000)
  if (days === 0) return en ? 'Today' : 'Hoy'
  if (days === 1) return en ? 'Yesterday' : 'Ayer'
  const loc = en ? 'en' : 'es'
  const txt = days > 1 && days < 7
    ? d.toLocaleDateString(loc, { weekday: 'long', timeZone: 'UTC' })
    : d.toLocaleDateString(loc, {
        day: 'numeric',
        month: 'long',
        timeZone: 'UTC',
        ...(d.getUTCFullYear() !== now.getUTCFullYear() ? { year: 'numeric' } : {}),
      })
  return txt.charAt(0).toUpperCase() + txt.slice(1)
}

export function ago(iso, now = Date.now(), lang = 'es') {
  if (!iso) return ''
  const en = lang === 'en'
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (s < 45) return en ? 'now' : 'ahora'
  const m = Math.round(s / 60)
  if (m < 60) return en ? `${m}m ago` : `hace ${m} min`
  const h = Math.round(m / 60)
  if (h < 24) return en ? `${h}h ago` : `hace ${h} h`
  const d = Math.round(h / 24)
  if (d < 45) return en ? `${d}d ago` : `hace ${d} d`
  return new Date(iso).toLocaleDateString(en ? 'en' : 'es', { day: 'numeric', month: 'short' })
}

export function home(path = '') {
  return path.replace(/^\/Users\/[^/]+/, '~')
}

// Tokens de JSON coloreados para las consolas.
export function jsonToks(line) {
  const out = []
  const re = /("(?:[^"\\]|\\.)*")(\s*:)?|(-?\b\d+(?:\.\d+)?\b)|\b(true|false|null)\b/g
  let last = 0
  let m
  while ((m = re.exec(line))) {
    if (m.index > last) out.push({ t: line.slice(last, m.index), c: 'var(--muted)' })
    if (m[1] && m[2]) { out.push({ t: m[1], c: 'var(--hl-f)' }); out.push({ t: m[2], c: 'var(--muted)' }) }
    else if (m[1]) out.push({ t: m[1], c: 'var(--hl-s)' })
    else if (m[3]) out.push({ t: m[3], c: 'var(--hl-n)' })
    else out.push({ t: m[4], c: 'var(--hl-k)' })
    last = re.lastIndex
  }
  if (last < line.length) out.push({ t: line.slice(last), c: 'var(--muted)' })
  return out
}
