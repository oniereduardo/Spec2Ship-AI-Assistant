/**
 * Utilidades de presentación de la ventana «Contexto IA» (S2S-090): agrupar nodos por tipo, relevancia relativa
 * y tamaño real de la respuesta que recibe el agente.
 */
import { NODE_KINDS } from './kinds.js'

// Orden de los grupos: primero lo que orienta la tarea (casos de uso, contratos…), las reglas no obligatorias al final
const KIND_ORDER = ['use_case', 'contract', 'event', 'package', 'capability', 'business_rule', 'project']

export const DEFAULT_MAX_TOKENS = 2000

const kindOf = (node) => {
  const k = node?.node_kind || node?.type || 'use_case'
  return NODE_KINDS[k] ? k : 'use_case'
}

/**
 * Agrupa los nodos del contexto: primero las reglas obligatorias (el agente las recibe siempre) y después un grupo
 * por tipo, cada uno ordenado por relevancia. Devuelve [{ id, kind, mandatory, items }] sin grupos vacíos.
 */
export function groupContextItems(ctx) {
  const items = Array.isArray(ctx?.items) ? ctx.items : []
  const rules = Array.isArray(ctx?.mandatory_rules) ? ctx.mandatory_rules : []
  const mandatoryIds = new Set(rules.map((r) => r.id))
  // S2S-088: las reglas obligatorias llegan en `mandatory_rules` (ya no repetidas como nodos); las versiones
  // anteriores del backend las repetían en `items`, así que se toman de ahí si están.
  const mandatory = rules.map((r) => items.find((it) => it?.node?.id === r.id) ?? {
    node: { id: r.id, node_kind: 'business_rule', label: r.label, canonical_key: r.path || r.id },
    depth: 1,
    score: 1,
  })
  const byKind = new Map()
  for (const it of items) {
    if (!it?.node || mandatoryIds.has(it.node.id)) continue
    const k = kindOf(it.node)
    if (!byKind.has(k)) byKind.set(k, [])
    byKind.get(k).push(it)
  }
  const byScore = (a, b) => (b.score ?? 0) - (a.score ?? 0) || (a.depth ?? 0) - (b.depth ?? 0) || String(a.node.label).localeCompare(String(b.node.label))
  const groups = []
  if (mandatory.length) groups.push({ id: 'mandatory', kind: 'business_rule', mandatory: true, items: [...mandatory].sort(byScore) })
  for (const k of KIND_ORDER) {
    if (byKind.has(k)) groups.push({ id: k, kind: k, mandatory: false, items: byKind.get(k).sort(byScore) })
  }
  return groups
}

/** Número de nodos que recibe el agente: los del contexto más las reglas obligatorias (sin contarlas dos veces). */
export function contextSize(ctx) {
  const items = Array.isArray(ctx?.items) ? ctx.items : []
  const ids = new Set(items.map((it) => it?.node?.id).filter(Boolean))
  return ids.size + (ctx?.mandatory_rules ?? []).filter((r) => !ids.has(r.id)).length
}

/** Recuento por tipo (incluidas las reglas obligatorias) para los chips de resumen, en el orden de los grupos. */
export function countByKind(ctx) {
  const out = new Map()
  const seen = new Set()
  for (const it of ctx?.items ?? []) {
    if (!it?.node) continue
    seen.add(it.node.id)
    const k = kindOf(it.node)
    out.set(k, (out.get(k) ?? 0) + 1)
  }
  const extraRules = (ctx?.mandatory_rules ?? []).filter((r) => !seen.has(r.id)).length
  if (extraRules) out.set('business_rule', (out.get('business_rule') ?? 0) + extraRules)
  return KIND_ORDER.filter((k) => out.has(k)).map((k) => ({ kind: k, count: out.get(k) }))
}

/**
 * Relevancia relativa (0–1) de cada nodo frente al más relevante del grupo: la puntuación del ContextBuilder no tiene
 * escala fija, así que una barra relativa se entiende mejor que el número suelto.
 */
export function relevance(score, maxScore) {
  const s = Number(score)
  const m = Number(maxScore)
  if (!Number.isFinite(s) || !Number.isFinite(m) || m <= 0) return 0
  return Math.max(0.06, Math.min(1, s / m))
}

/** Tokens aproximados de un texto (≈ 4 caracteres por token, la misma regla que el backend). */
export const approxTokens = (text) => Math.ceil(String(text ?? '').length / 4)

/** La respuesta tal y como la recibe el agente (orch --json o MCP get_project_context). */
export function agentPayload(ctx) {
  return ctx ? JSON.stringify(ctx, null, 2) : ''
}

/**
 * Presupuesto de tokens: lo que ocupa de verdad la respuesta (`real`, sin sangrías) frente a lo que declara el
 * ContextBuilder (`declared`) y al máximo pedido. `level` colorea la barra: ok ≤ 100 %, warn ≤ 200 %, bad por encima.
 */
export function tokenBudget(ctx, maxTokens = DEFAULT_MAX_TOKENS) {
  if (!ctx) return null
  const real = approxTokens(JSON.stringify(ctx))
  const declared = Number(ctx.estimated_tokens) || 0
  const max = Number(maxTokens) > 0 ? Number(maxTokens) : DEFAULT_MAX_TOKENS
  const ratio = real / max
  return {
    real,
    declared,
    max,
    pct: Math.min(1, ratio),
    over: ratio > 1,
    level: ratio <= 1 ? 'ok' : ratio <= 2 ? 'warn' : 'bad',
    truncated: Boolean(ctx.truncated),
  }
}

/** Grado del nodo respecto al proyecto: 0 = del propio proyecto, 1–3 = vecinos a esa distancia. */
export function depthLabel(depth, en) {
  const d = Number(depth) || 0
  if (d === 0) return en ? 'own' : 'propio'
  return en ? `${d}${d === 1 ? 'st' : d === 2 ? 'nd' : 'rd'} hop` : `${d}.º grado`
}
