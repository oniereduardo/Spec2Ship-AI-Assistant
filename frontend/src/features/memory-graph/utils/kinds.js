/** Metadatos visuales y etiquetas i18n para los 7 tipos de nodo del Grafo de Memoria (S2S-059). */

export const NODE_KINDS = {
  project: { color: '#7C7CF0', short: 'PRJ', es: 'Proyectos', en: 'Projects', singularEs: 'Proyecto', singularEn: 'Project' },
  use_case: { color: '#2FB67C', short: 'UC', es: 'Casos de uso', en: 'Use cases', singularEs: 'Caso de uso', singularEn: 'Use case' },
  contract: { color: '#38BDF8', short: 'API', es: 'Contratos', en: 'Contracts', singularEs: 'Contrato', singularEn: 'Contract' },
  event: { color: '#F59E0B', short: 'EVT', es: 'Eventos', en: 'Events', singularEs: 'Evento', singularEn: 'Event' },
  package: { color: '#A78BFA', short: 'PKG', es: 'Paquetes', en: 'Packages', singularEs: 'Paquete', singularEn: 'Package' },
  business_rule: { color: '#F472B6', short: 'RUL', es: 'Reglas', en: 'Rules', singularEs: 'Regla de negocio', singularEn: 'Business rule' },
  capability: { color: '#2DD4BF', short: 'CAP', es: 'Capacidades', en: 'Capabilities', singularEs: 'Capacidad', singularEn: 'Capability' },
}

export const ECOSYSTEM_EDGES = new Set(['EXPOSES', 'CONSUMES', 'IMPLEMENTS', 'GOVERNED_BY', 'DEPENDS_ON', 'cross_project_link'])

export const EDGE_COLORS = {
  EXPOSES: '#2FB67C',
  CONSUMES: '#F59E0B',
  IMPLEMENTS: '#7C7CF0',
  GOVERNED_BY: '#F472B6',
  DEPENDS_ON: '#38BDF8',
}

export function nodeKindOf(node) {
  if (!node) return 'use_case'
  if (node.type === 'project') return 'project'
  const k = node.node_kind || node.type || 'use_case'
  return NODE_KINDS[k] ? k : 'use_case'
}

export function nodeKindLabel(kind, en, plural = false) {
  const meta = NODE_KINDS[kind] || NODE_KINDS.use_case
  if (plural) return en ? meta.en : meta.es
  return en ? meta.singularEn : meta.singularEs
}

export function directionBadge(direction, en) {
  if (direction === 'exposes') return { label: en ? 'EXPOSES' : 'EXPONE', color: '#2FB67C' }
  if (direction === 'consumes') return { label: en ? 'CONSUMES' : 'CONSUME', color: '#F59E0B' }
  return null
}
