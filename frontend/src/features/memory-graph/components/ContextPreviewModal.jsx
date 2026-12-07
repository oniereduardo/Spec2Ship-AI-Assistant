import { useEffect, useState } from 'react'
import { api } from '@/core/api'
import { useT } from '@/core/i18n'
import { Btn, Field, Modal, inputStyle } from '@/shared/components/Form'
import { NODE_KINDS, nodeKindLabel, directionBadge } from '@/features/memory-graph/utils/kinds'
import { buildContextRequestPath, matchesCachedContext } from '@/features/memory-graph/utils/contextRecalc'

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
      const res = await api.get(path)
      setCtx(res)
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

  return (
    <Modal
      title={L('ContextBuilder · Memoria IA', 'ContextBuilder · AI Memory')}
      kicker={L('Grafo de memoria', 'Memory graph')}
      onClose={onClose}
      width={680}
      footer={
        <>
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--muted)' }}>
            {ctx
              ? `${ctx.items?.length ?? 0} ${L('nodos', 'nodes')} · ~${ctx.estimated_tokens ?? 0} tokens${ctx.truncated ? ` (${L('recortado', 'truncated')})` : ''}`
              : L('GET /api/graph/context', 'GET /api/graph/context')}
          </span>
          <span style={{ marginLeft: 'auto' }} />
          <Btn type="button" onClick={handleRecalculate} loading={loading} disabled={!projectId}>{L('Recalcular', 'Refresh')}</Btn>
          <Btn primary type="button" onClick={onClose}>{L('Cerrar', 'Close')}</Btn>
        </>
      }
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <p style={{ margin: 0, fontSize: 12.5, color: 'var(--muted)', lineHeight: 1.5 }}>
          {L(
            'Vista previa del contexto relacional (1er y 2do grado) que el orquestador inyecta a los agentes IA según el rol y la metodología del proyecto.',
            'Preview of the relational context (1st and 2nd degree) that the orchestrator injects into AI agents based on project role and methodology.',
          )}
        </p>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 110px', gap: 10 }}>
          <Field label={L('Proyecto', 'Project')}>
            <select value={projectId} onChange={(e) => setProjectId(e.target.value)} style={inputStyle}>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </Field>
          <Field label={L('Rol del agente', 'Agent role')}>
            <select value={role} onChange={(e) => setRole(e.target.value)} style={inputStyle}>
              {ROLES.map(([val, esLbl, enLbl]) => (
                <option key={val} value={val}>{en ? enLbl : esLbl}</option>
              ))}
            </select>
          </Field>
          <Field label={L('Grado', 'Depth')}>
            <select value={maxDepth} onChange={(e) => setMaxDepth(Number(e.target.value))} style={inputStyle}>
              <option value={1}>1 {L('grado', 'hop')}</option>
              <option value={2}>2 {L('grados', 'hops')}</option>
              <option value={3}>3 {L('grados', 'hops')}</option>
            </select>
          </Field>
        </div>

        {error && (
          <div style={{ padding: '8px 10px', borderRadius: 7, border: '1px solid rgba(240,82,82,.4)', background: 'rgba(240,82,82,.08)', color: '#F05252', fontSize: 12 }}>
            {error}
          </div>
        )}

        {ctx && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, fontSize: 11.5 }}>
            <span className="mono" style={{ padding: '3px 8px', borderRadius: 999, background: 'var(--bg)', border: '1px solid var(--line)' }}>
              {L('Metodología', 'Methodology')}: <strong>{ctx.methodology_key}</strong>
            </span>
            <span className="mono" style={{ padding: '3px 8px', borderRadius: 999, background: 'var(--bg)', border: '1px solid var(--line)' }}>
              {L('Cross-project', 'Cross-project')}: <strong>{ctx.cross_project_links?.length ?? 0}</strong>
            </span>
            <span className="mono" style={{ padding: '3px 8px', borderRadius: 999, background: 'var(--bg)', border: '1px solid var(--line)' }}>
              {L('Aristas', 'Edges')}: <strong>{ctx.edges?.length ?? 0}</strong>
            </span>
          </div>
        )}

        <div style={{ maxHeight: 340, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6, paddingRight: 2 }}>
          {loading && !ctx && (
            <div style={{ padding: 20, textAlign: 'center', color: 'var(--muted)', fontSize: 12.5 }}>
              {L('Calculando contexto…', 'Building context…')}
            </div>
          )}
          {ctx && (ctx.items?.length ?? 0) === 0 && (
            <div style={{ padding: 20, textAlign: 'center', color: 'var(--muted)', fontSize: 12.5 }}>
              {L('No hay nodos relacionados todavía. Ejecuta «Ingestar contratos» o «Sincronizar».', 'No related nodes yet. Run “Ingest contracts” or “Sync”.')}
            </div>
          )}
          {(ctx?.items ?? []).map((it) => {
            const n = it.node
            const kind = n.node_kind || n.type || 'use_case'
            const km = NODE_KINDS[kind] || NODE_KINDS.use_case
            const dir = directionBadge(n.direction, en)
            return (
              <button
                key={n.id}
                type="button"
                className="hv"
                onClick={() => { onSelectNode?.(n.id); onClose() }}
                style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 10px', borderRadius: 8, border: '1px solid var(--line)', background: 'var(--bg)', textAlign: 'left', width: '100%' }}
              >
                <span className="mono" style={{ fontSize: 9.5, fontWeight: 700, padding: '2px 5px', borderRadius: 4, background: `${km.color}22`, color: km.color, flex: 'none' }}>
                  {km.short}
                </span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span className="trunc" style={{ fontWeight: 500, fontSize: 12.5 }}>{n.label}</span>
                    {dir && (
                      <span className="mono" style={{ fontSize: 9.5, padding: '1px 5px', borderRadius: 4, border: `1px solid ${dir.color}66`, color: dir.color }}>
                        {dir.label}
                      </span>
                    )}
                    {it.via_cross_project && (
                      <span className="mono" style={{ fontSize: 9.5, padding: '1px 5px', borderRadius: 4, background: 'rgba(124,124,240,.15)', color: 'var(--acc)' }}>
                        CROSS
                      </span>
                    )}
                  </div>
                  <div className="mono trunc" style={{ fontSize: 10.5, color: 'var(--muted)', marginTop: 2 }}>
                    {n.canonical_key || n.id} · {nodeKindLabel(kind, en)}
                  </div>
                </div>
                <div className="mono" style={{ fontSize: 10.5, color: 'var(--muted)', textAlign: 'right', flex: 'none' }}>
                  <div>d={it.depth}</div>
                  <div style={{ color: 'var(--fg)', fontWeight: 600 }}>{it.score}</div>
                </div>
              </button>
            )
          })}
        </div>
      </div>
    </Modal>
  )
}
