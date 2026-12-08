import { useEffect, useMemo, useState } from 'react'
import { api } from '@/core/api'
import { useT } from '@/core/i18n'
import { Btn, Field, GlassTabs, Modal, Seg, inputStyle } from '@/shared/components/Form'
import { CopyBtn } from '@/shared/components/Shared'
import Icon from '@/shared/components/Icons'
import { NODE_KINDS, nodeKindLabel, directionBadge } from '@/features/memory-graph/utils/kinds'
import { buildContextRequestPath, matchesCachedContext } from '@/features/memory-graph/utils/contextRecalc'
import {
  DEFAULT_MAX_TOKENS,
  agentPayload,
  contextSize,
  countByKind,
  depthLabel,
  groupContextItems,
  relevance,
  tokenBudget,
} from '@/features/memory-graph/utils/contextView'

const ROLES = [
  ['', 'Todos / General', 'All / General'],
  ['architect', 'Arquitecto', 'Architect'],
  ['backend_dev', 'Backend Dev', 'Backend Dev'],
  ['frontend_dev', 'Frontend Dev', 'Frontend Dev'],
  ['mobile_dev', 'Mobile Dev', 'Mobile Dev'],
  ['qa_engineer', 'QA Engineer', 'QA Engineer'],
  ['pm', 'Product / PM', 'Product / PM'],
  ['devops', 'DevOps', 'DevOps'],
]

const LEVEL_COLOR = { ok: 'var(--ok)', warn: 'var(--warn)', bad: 'var(--bad)' }
// useGrouping 'always': en español Intl no agrupa los números de cuatro cifras (6595 → 6.595)
const fmt = (n, en) => Number(n || 0).toLocaleString(en ? 'en-US' : 'es-ES', { useGrouping: 'always' })

/** Ventana «Contexto IA»: qué recibe un agente del grafo de memoria para un proyecto y un rol (S2S-090). */
export function ContextPreviewModal({
  projects,
  initialProject,
  initialRole = 'architect',
  initialMaxDepth = 2,
  cachedContext = null,
  onClose,
  onSelectNode,
  onRecalculate,
}) {
  const { en, L } = useT()
  const initialPid = initialProject && initialProject !== 'all' ? initialProject : (projects[0]?.id ?? '')
  const [projectId, setProjectId] = useState(initialPid)
  const [role, setRole] = useState(initialRole)
  const [maxDepth, setMaxDepth] = useState(initialMaxDepth)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [tab, setTab] = useState('nodes')
  const [open, setOpen] = useState({ mandatory: false })
  const [ctx, setCtx] = useState(() => (
    matchesCachedContext(cachedContext, { projectId: initialPid, role: initialRole, maxDepth: initialMaxDepth })
      ? cachedContext.data
      : null
  ))

  const load = async (pid = projectId, r = role, d = maxDepth) => {
    const path = buildContextRequestPath({ projectId: pid, role: r, maxDepth: d, maxNodes: 24 })
    if (!path) return
    setLoading(true)
    setError('')
    try {
      setCtx(await api.get(path))
    } catch (e) {
      setError(e.message || L('No se pudo calcular el contexto', 'Could not build context'))
      setCtx(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!projectId) return
    if (matchesCachedContext(cachedContext, { projectId, role, maxDepth })) {
      setCtx(cachedContext.data)
      setError('')
      return
    }
    load(projectId, role, maxDepth)
  }, [projectId, role, maxDepth]) // eslint-disable-line react-hooks/exhaustive-deps

  const handleRecalculate = () => {
    if (!projectId) return
    if (typeof onRecalculate === 'function') {
      onRecalculate({ projectId, role, maxDepth })
      return
    }
    load(projectId, role, maxDepth)
  }

  const groups = useMemo(() => groupContextItems(ctx), [ctx])
  const kinds = useMemo(() => countByKind(ctx), [ctx])
  const budget = useMemo(() => tokenBudget(ctx, DEFAULT_MAX_TOKENS), [ctx])
  const payload = useMemo(() => (tab === 'agent' ? agentPayload(ctx) : ''), [ctx, tab])
  const total = contextSize(ctx)
  const isOpen = (g) => open[g.id] ?? !g.mandatory

  return (
    <Modal
      title={L('Contexto IA del proyecto', 'Project AI context')}
      kicker={L('Grafo de memoria · lo que recibe el agente', 'Memory graph · what the agent receives')}
      onClose={onClose}
      width={760}
      footer={
        <>
          <span style={{ fontSize: 11.5, color: 'var(--muted)', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <Icon name="info" size={13} />
            {L('Pulsa un nodo para verlo en el grafo.', 'Click a node to show it in the graph.')}
          </span>
          <span style={{ marginLeft: 'auto' }} />
          <Btn type="button" onClick={handleRecalculate} loading={loading} disabled={!projectId}>
            <Icon name="refresh" size={13} stroke={2} />{L('Recalcular', 'Refresh')}
          </Btn>
          <Btn primary type="button" onClick={onClose}>{L('Cerrar', 'Close')}</Btn>
        </>
      }
    >
      <p style={{ margin: 0, fontSize: 12.5, color: 'var(--muted)', lineHeight: 1.5 }}>
        {L(
          'Los nodos de la memoria que Spec2Ship entrega a un agente de este rol cuando pide contexto: reglas obligatorias, casos de uso, contratos y vecinos hasta el grado elegido.',
          'The memory nodes Spec2Ship hands to an agent with this role when it asks for context: mandatory rules, use cases, contracts and neighbours up to the chosen depth.',
        )}
      </p>

      {/* Controles */}
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1.3fr) minmax(0, 1fr) auto', gap: 10, alignItems: 'start' }}>
        <Field label={L('Proyecto', 'Project')}>
          <select value={projectId} onChange={(e) => setProjectId(e.target.value)} style={inputStyle}>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </Field>
        <Field label={L('Rol del agente', 'Agent role')}>
          <select value={role} onChange={(e) => setRole(e.target.value)} style={inputStyle}>
            {ROLES.map(([val, esLbl, enLbl]) => <option key={val} value={val}>{en ? enLbl : esLbl}</option>)}
          </select>
        </Field>
        <Field label={L('Grados de relación', 'Relation depth')} group>
          <Seg
            label={L('Grados de relación', 'Relation depth')}
            value={maxDepth}
            onChange={(v) => setMaxDepth(Number(v))}
            options={[[1, '1'], [2, '2'], [3, '3']]}
          />
        </Field>
      </div>

      {error && (
        <div role="alert" style={{ padding: '8px 10px', borderRadius: 8, border: '1px solid rgba(240,82,82,.4)', background: 'rgba(240,82,82,.08)', color: 'var(--bad)', fontSize: 12 }}>
          {error}
        </div>
      )}

      {/* Resumen: tokens y composición */}
      {ctx && budget && (
        <div className="fade" style={{ border: '1px solid var(--line)', borderRadius: 10, padding: '10px 12px', display: 'flex', flexDirection: 'column', gap: 9, background: 'var(--bg)' }}>
          <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' }}>
            <span style={{ fontSize: 13, fontWeight: 600 }}>
              ≈ {fmt(budget.real, en)} tokens
            </span>
            <span className="mono" style={{ fontSize: 11, color: 'var(--muted)' }}>
              {L(`de ${fmt(budget.max, en)} previstos · ${total} nodos`, `of ${fmt(budget.max, en)} planned · ${total} nodes`)}
            </span>
            {budget.truncated && (
              <span className="mono" title={L('Había más nodos relacionados de los que caben en el presupuesto', 'There were more related nodes than fit in the budget')}
                style={{ fontSize: 10.5, padding: '1px 6px', borderRadius: 999, border: '1px solid rgba(210,153,34,.45)', color: 'var(--warn)' }}>
                {L('recortado', 'truncated')}
              </span>
            )}
            {budget.declared > 0 && budget.real > budget.declared * 1.5 && (
              <span style={{ marginLeft: 'auto', fontSize: 11, color: 'var(--warn)' }}
                title={L('El ContextBuilder solo cuenta los nodos: no incluye los extractos de las reglas ni los metadatos', 'The ContextBuilder only counts nodes: it leaves out rule excerpts and metadata')}>
                {L(`declara ${fmt(budget.declared, en)}`, `declares ${fmt(budget.declared, en)}`)}
              </span>
            )}
          </div>
          <div role="meter" aria-label={L('Tokens del contexto', 'Context tokens')} aria-valuemin={0} aria-valuemax={budget.max} aria-valuenow={budget.real}
            style={{ height: 6, borderRadius: 999, background: 'var(--elev)', overflow: 'hidden' }}>
            <div style={{ width: `${Math.round(budget.pct * 100)}%`, height: '100%', borderRadius: 999, background: LEVEL_COLOR[budget.level], transition: 'width var(--dur-slow) var(--ease-out)' }} />
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {kinds.map(({ kind, count }) => (
              <span key={kind} className="mono" style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 10.5, padding: '2px 7px', borderRadius: 999, border: '1px solid var(--line)' }}>
                <span style={{ width: 6, height: 6, borderRadius: '50%', background: NODE_KINDS[kind].color }} />
                {nodeKindLabel(kind, en, true)} {count}
              </span>
            ))}
            {ctx.methodology_key && (
              <span className="mono" style={{ fontSize: 10.5, padding: '2px 7px', borderRadius: 999, border: '1px solid var(--line)', color: 'var(--muted)' }}>
                {L('Metodología', 'Methodology')}: {ctx.methodology?.name || ctx.methodology_key}
              </span>
            )}
            {(ctx.cross_project_links?.length ?? 0) > 0 && (
              <span className="mono" title={ctx.cross_project_links.join(', ')} style={{ fontSize: 10.5, padding: '2px 7px', borderRadius: 999, background: 'rgba(124,124,240,.12)', color: 'var(--acc)' }}>
                Cross-project {ctx.cross_project_links.length}
              </span>
            )}
          </div>
        </div>
      )}

      {ctx && (
        <GlassTabs
          label={L('Vista del contexto', 'Context view')}
          value={tab}
          onChange={setTab}
          style={{ alignSelf: 'flex-start', display: 'flex', padding: 3, borderRadius: 10, gap: 2 }}
          btnStyle={{ fontSize: 12 }}
          options={[
            { id: 'nodes', label: L('Nodos', 'Nodes'), count: total },
            { id: 'agent', label: L('Respuesta para el agente', 'Agent response'), icon: 'code' },
          ]}
        />
      )}

      {/* Carga */}
      {loading && !ctx && (
        <div aria-busy="true" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {[0, 1, 2, 3, 4].map((i) => <div key={i} className="skel" style={{ height: 40, opacity: 1 - i * 0.15 }} />)}
        </div>
      )}

      {/* Vacío */}
      {ctx && total === 0 && (
        <div style={{ padding: '22px 16px', textAlign: 'center', border: '1px dashed var(--line)', borderRadius: 10, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6 }}>
          <Icon name="network" size={20} />
          <span style={{ fontWeight: 500, fontSize: 13 }}>{L('Aún no hay nodos relacionados', 'No related nodes yet')}</span>
          <span style={{ fontSize: 12, color: 'var(--muted)', maxWidth: 440 }}>
            {L('Pulsa «Sync» o «Ingestar» en la barra del grafo para leer los módulos y contratos del proyecto.', 'Use “Sync” or “Ingest” in the graph toolbar to read the project modules and contracts.')}
          </span>
        </div>
      )}

      {/* Nodos agrupados por tipo */}
      {ctx && total > 0 && tab === 'nodes' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {groups.map((g) => {
            const km = NODE_KINDS[g.kind] || NODE_KINDS.use_case
            const maxScore = Math.max(...g.items.map((it) => Number(it.score) || 0))
            const expanded = isOpen(g)
            const title = g.mandatory ? L('Reglas obligatorias', 'Mandatory rules') : nodeKindLabel(g.kind, en, true)
            return (
              <section key={g.id} style={{ border: '1px solid var(--line)', borderRadius: 10, overflow: 'hidden' }}>
                <button
                  type="button"
                  className="hv"
                  aria-expanded={expanded}
                  onClick={() => setOpen((o) => ({ ...o, [g.id]: !expanded }))}
                  style={{ display: 'flex', alignItems: 'center', gap: 8, width: '100%', padding: '8px 11px', textAlign: 'left' }}
                >
                  <span style={{ width: 8, height: 8, borderRadius: '50%', background: km.color, flex: 'none' }} />
                  <span style={{ fontWeight: 500, fontSize: 12.5 }}>{title}</span>
                  <span className="mono" style={{ fontSize: 11, color: 'var(--muted)' }}>{g.items.length}</span>
                  {g.mandatory && (
                    <span style={{ fontSize: 11.5, color: 'var(--muted)' }}>· {L('siempre incluidas', 'always included')}</span>
                  )}
                  <span style={{ marginLeft: 'auto', display: 'grid', transform: expanded ? 'rotate(180deg)' : 'none', transition: 'transform var(--dur) var(--ease-out)', color: 'var(--muted)' }}>
                    <Icon name="chevron" size={14} />
                  </span>
                </button>
                {expanded && (
                  <div className="fade" style={{ borderTop: '1px solid var(--line)' }}>
                    {g.items.map((it, i) => {
                      const n = it.node
                      const dir = directionBadge(n.direction, en)
                      const rel = relevance(it.score, maxScore)
                      return (
                        <button
                          key={n.id}
                          type="button"
                          className="hv"
                          onClick={() => { onSelectNode?.(n.id); onClose() }}
                          style={{ display: 'grid', gridTemplateColumns: '34px minmax(0, 1fr) auto', alignItems: 'center', gap: 10, width: '100%', padding: '7px 11px', textAlign: 'left', borderTop: i ? '1px solid var(--line)' : 'none' }}
                        >
                          <span className="mono" style={{ fontSize: 9.5, fontWeight: 700, padding: '2px 0', textAlign: 'center', borderRadius: 4, background: `${km.color}22`, color: km.color }}>
                            {km.short}
                          </span>
                          <span style={{ minWidth: 0 }}>
                            <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                              <span className="trunc" style={{ fontWeight: 500, fontSize: 12.5 }}>{n.label}</span>
                              {dir && <span className="mono" style={{ fontSize: 9.5, padding: '1px 5px', borderRadius: 4, border: `1px solid ${dir.color}66`, color: dir.color, flex: 'none' }}>{dir.label}</span>}
                              {it.via_cross_project && <span className="mono" style={{ fontSize: 9.5, padding: '1px 5px', borderRadius: 4, background: 'rgba(124,124,240,.15)', color: 'var(--acc)', flex: 'none' }}>CROSS</span>}
                            </span>
                            <span className="mono trunc" style={{ display: 'block', fontSize: 10.5, color: 'var(--muted)', marginTop: 2 }}>
                              {n.canonical_key || n.id}
                            </span>
                          </span>
                          <span style={{ display: 'flex', alignItems: 'center', gap: 8, flex: 'none' }} title={`${L('Puntuación', 'Score')} ${it.score}`}>
                            <span className="mono" style={{ fontSize: 10.5, color: 'var(--muted)', minWidth: 58, textAlign: 'right' }}>{depthLabel(it.depth, en)}</span>
                            <span aria-label={L(`Relevancia ${Math.round(rel * 100)} %`, `Relevance ${Math.round(rel * 100)}%`)}
                              style={{ width: 44, height: 4, borderRadius: 999, background: 'var(--elev)', overflow: 'hidden' }}>
                              <span style={{ display: 'block', width: `${Math.round(rel * 100)}%`, height: '100%', background: km.color, borderRadius: 999 }} />
                            </span>
                          </span>
                        </button>
                      )
                    })}
                  </div>
                )}
              </section>
            )
          })}
        </div>
      )}

      {/* Respuesta tal y como la recibe el agente */}
      {ctx && total > 0 && tab === 'agent' && (
        <div className="fade" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontSize: 12, color: 'var(--muted)', flex: 1 }}>
              {L('Lo que recibe con ', 'What it receives with ')}
              <code className="mono" style={{ fontSize: 11 }}>orch graph context</code>
              {L(' o el MCP ', ' or the MCP tool ')}
              <code className="mono" style={{ fontSize: 11 }}>get_project_context</code>.
            </span>
            <CopyBtn onClick={() => navigator.clipboard?.writeText(payload)} style={{ padding: '4px 9px', borderRadius: 7, border: '1px solid var(--line)', fontSize: 12 }} />
          </div>
          <pre className="mono" style={{ margin: 0, maxHeight: 320, overflow: 'auto', padding: '10px 12px', borderRadius: 9, border: '1px solid var(--line)', background: 'var(--bg)', fontSize: 11, lineHeight: 1.5, whiteSpace: 'pre' }}>
            {payload}
          </pre>
        </div>
      )}
    </Modal>
  )
}
