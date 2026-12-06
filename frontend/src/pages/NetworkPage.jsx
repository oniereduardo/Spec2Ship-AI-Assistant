import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useAnalyzers } from '@/features/projects/utils/analyzers'
import { api } from '@/core/api'
import { useData, useToast } from '@/core/live'
import { usePresence } from '@/shared/utils/motion'
import { STATUS, UCST, home, tint } from '@/shared/utils/util'
import { ucStatusLabel, useT } from '@/core/i18n'
import Icon from '@/shared/components/Icons'
import OverlayPortal from '@/shared/components/OverlayPortal'
import { Btn } from '@/shared/components/Form'
import { ErrorLine, ProjectIcon, StackBadges } from '@/shared/components/Shared'
import { ResizeHandle, usePanelWidth } from '@/shared/components/Resizable'
import { useConfirm } from '@/shared/components/Confirm'
import { EdgeForm, NodeForm } from '@/features/memory-graph/components/GraphForms'

const CELL_W = 820
const CELL_H = 600

function layout(nodes, projects) {
  const projs = projects.filter((p) => nodes.some((n) => n.id === `project:${p.id}`))
  const cols = Math.max(1, Math.ceil(Math.sqrt(projs.length)))
  const rows = Math.max(1, Math.ceil(projs.length / cols))
  const W = cols * CELL_W
  const H = rows * CELL_H
  const pos = {}
  projs.forEach((p, i) => {
    const cx = (i % cols) * CELL_W + CELL_W / 2
    const cy = Math.floor(i / cols) * CELL_H + CELL_H / 2
    pos[`project:${p.id}`] = { x: cx, y: cy }
    const ucs = nodes.filter((n) => n.type === 'use_case' && n.project_id === p.id).sort((a, b) => a.label.localeCompare(b.label))
    const r0 = Math.max(150, ucs.length * 14)
    ucs.forEach((u, j) => {
      const a = (-90 + (j * 360) / Math.max(1, ucs.length)) * (Math.PI / 180)
      const r = r0 + (j % 2) * 26
      pos[u.id] = { x: Math.round(cx + Math.cos(a) * r), y: Math.round(cy + Math.sin(a) * r) }
    })
  })
  return { pos, W, H }
}

export default function Network({ project, projects, byId, arg, go, setCrumb }) {
  const { lang, en, L } = useT()
  const [form, setForm] = useState(null)
  const confirmDel = useConfirm()
  const toast = useToast()
  const removeSel = async (what) => {
    const isEdge = what.startsWith('e:')
    const ok = await confirmDel({
      always: true, danger: true, ok: L('Eliminar', 'Delete'),
      title: isEdge ? L('¿Eliminar esta conexión?', 'Delete this connection?') : L('¿Eliminar este caso de uso y sus conexiones?', 'Delete this use case and its connections?'),
      detail: L('Si viene del código, volverá a aparecer al sincronizar.', 'If it comes from code, it will reappear on the next sync.'),
      prefix: '✕', command: what,
    })
    if (!ok) return
    try { await api.del(isEdge ? `/api/graph/edges/${what.slice(2)}` : `/api/graph/nodes/${encodeURIComponent(what)}`); toast(L('Eliminado de la red', 'Removed from network'), what); setSel(null) } catch (e) { toast(L('No se pudo eliminar', 'Could not delete'), e.message, true) }
  }
  const { data, error, reload } = useData('/api/graph', ['graph'])
  const { data: tasks } = useData('/api/tasks?limit=2000', ['task'])
  const [view, setView] = useState({ z: 0.6, px: 40, py: 10 })
  const [hover, setHover] = useState(null)
  const [sel, setSel] = useState(arg || null)
  const [crossOnly, setCrossOnly] = useState(false)
  const [stF, setStF] = useState({ planned: true, implemented: true, tested: true })
  const [syncing, setSyncing] = useState(false)
  const panel = usePanelWidth('network-inspector', { initial: 320, min: 280, max: () => window.innerWidth - 240 - 320 })
  const netRef = useRef(null)
  const drag = useRef(null)
  const [dragging, setDragging] = useState(false)

  useEffect(() => { setCrumb(`${L('ecosistema', 'ecosystem')} / ${project === 'all' ? L('todos', 'all') : project}`) }, [project, setCrumb, en]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (arg) setSel(arg) }, [arg])
  // Conserva la selección durante la animación de salida del inspector.
  const lastSelRef = useRef(null)
  useEffect(() => { if (sel) lastSelRef.current = sel }, [sel])
  const paneSel = sel ?? lastSelRef.current
  const { mounted: inspMounted, state: inspState } = usePresence(!!sel, 260)
  useEffect(() => {
    if (!sel) return undefined
    const onKey = (e) => { if (e.key === 'Escape' && !document.querySelector('[role=dialog][aria-modal=true], [role=alertdialog]')) setSel(null) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [sel])

  const nodes = data?.nodes ?? []
  const { pos, W, H } = useMemo(() => layout(nodes, projects), [nodes, projects])
  const nodeById = useMemo(() => Object.fromEntries(nodes.map((n) => [n.id, n])), [nodes])
  const edges = useMemo(() => (data?.edges ?? []).filter((e) => pos[e.source] && pos[e.target]), [data, pos])
  const pOf = (n) => byId[n?.project_id] ?? { color: '#8B93A1', short: n?.project_id, name: n?.project_id }

  const size = () => ({ w: netRef.current?.clientWidth ?? 1100, h: netRef.current?.clientHeight ?? 800 })
  const fit = useCallback(() => {
    const { w, h } = size()
    const left = w > 900 ? 276 : 0
    const z = Math.min((w - left) / W, h / H) * 0.94
    setView({ z, px: left + (w - left - W * z) / 2, py: (h - H * z) / 2 })
  }, [W, H])
  useEffect(() => { if (data) setTimeout(fit, 30) }, [data, fit])
  const zoomBy = (f, cx, cy) => setView((v) => {
    const { w, h } = size()
    const mx = cx ?? w / 2, my = cy ?? h / 2
    const z2 = Math.max(0.2, Math.min(2.4, v.z * f))
    return { z: z2, px: mx - (mx - v.px) * (z2 / v.z), py: my - (my - v.py) * (z2 / v.z) }
  })

  const focusSet = useCallback((id) => {
    const set = new Set([id])
    if (id?.startsWith('e:')) {
      const e = edges.find((x) => `e:${x.id}` === id)
      if (e) [e.source, e.target].forEach((k) => { set.add(k); set.add(`project:${nodeById[k]?.project_id}`) })
      return set
    }
    const n = nodeById[id]
    if (!n) return set
    const ucs = n.type === 'project' ? nodes.filter((m) => m.project_id === n.project_id).map((m) => m.id) : [n.id, `project:${n.project_id}`]
    ucs.forEach((k) => set.add(k))
    edges.forEach((e) => {
      if (e.type === 'belongs_to') return
      const touch = n.type === 'project' ? ucs.includes(e.source) || ucs.includes(e.target) : e.source === n.id || e.target === n.id
      if (touch) [e.source, e.target].forEach((k) => { set.add(k); set.add(`project:${nodeById[k]?.project_id}`) })
    })
    return set
  }, [edges, nodes, nodeById])

  const focus = hover ? focusSet(hover) : sel ? focusSet(sel) : null
  const projSet = project !== 'all' ? focusSet(`project:${project}`) : null
  const crossIds = new Set(edges.filter((e) => e.type === 'cross_project_link').flatMap((e) => [e.source, e.target]))
  const ops = {}
  nodes.forEach((n) => {
    let op = 1
    if (n.type === 'use_case' && !stF[n.status]) op = 0
    else if (projSet && !projSet.has(n.id)) op = 0.12
    else if (focus) op = focus.has(n.id) ? 1 : 0.14
    else if (crossOnly && n.type === 'use_case' && !crossIds.has(n.id)) op = 0.25
    ops[n.id] = op
  })

  const intEdges = []
  const xEdges = []
  edges.forEach((e) => {
    const a = pos[e.source], b = pos[e.target]
    const vis = Math.min(ops[e.source] ?? 0, ops[e.target] ?? 0)
    if (vis === 0) return
    const lit = focus ? focus.has(e.source) && focus.has(e.target) : true
    if (e.type !== 'cross_project_link') {
      if (crossOnly) return
      const base = e.type === 'belongs_to' ? 0.3 : 0.18
      intEdges.push({ id: e.id, x1: a.x, y1: a.y, x2: b.x, y2: b.y, c: pOf(nodeById[e.source]).color, w: focus && lit ? 1.6 : 1, dash: e.type === 'triggers' ? '3 4' : undefined, op: focus ? (lit ? 0.7 : 0.05) : projSet ? vis * 0.4 : base })
    } else {
      const hot = sel === `e:${e.id}` || hover === `e:${e.id}`
      const c1 = pOf(nodeById[e.source]).color, c2 = pOf(nodeById[e.target]).color
      xEdges.push({ e, x1: a.x, y1: a.y, x2: b.x, y2: b.y, mx: Math.round((a.x + b.x) / 2), my: Math.round((a.y + b.y) / 2), c1, c2, hot, w: hot ? 3 : 2, op: focus ? (lit ? 1 : 0.08) : projSet && vis < 1 ? 0.15 : 1 })
    }
  })

  const sync = async () => {
    setSyncing(true)
    try {
      const r = await api.post('/api/graph/sync', {})
      const total = Object.values(r.synced).reduce((n, x) => n + x.features, 0)
      toast(L('Red sincronizada desde el código', 'Network synced from code'), `${total} ${L('módulos', 'modules')}`)
      reload()
    } catch (e) { toast(L('No se pudo sincronizar', 'Sync failed'), e.message, true) } finally { setSyncing(false) }
  }

  const onDown = (e) => {
    if (e.target.closest?.('button, input, label, aside, textarea, select, [data-panel]')) return
    drag.current = { x: e.clientX, y: e.clientY, px: view.px, py: view.py, moved: false }
    setDragging(true)
    try { e.currentTarget.setPointerCapture(e.pointerId) } catch { /* */ }
  }
  const onMove = (e) => {
    const d = drag.current
    if (!d) return
    const dx = e.clientX - d.x, dy = e.clientY - d.y
    if (Math.abs(dx) + Math.abs(dy) > 3) d.moved = true
    setView((v) => ({ ...v, px: d.px + dx, py: d.py + dy }))
  }
  const onUp = () => { const d = drag.current; drag.current = null; setDragging(false); if (d && !d.moved) setSel(null) }
  const onWheel = (e) => { if (e.target.closest?.('[data-panel]')) return; const r = netRef.current.getBoundingClientRect(); zoomBy(e.deltaY < 0 ? 1.1 : 1 / 1.1, e.clientX - r.left, e.clientY - r.top) }

  const MW = 220, f = MW / W, MH = Math.round(H * f)
  const { w: vw, h: vh } = size()

  return (
    <section ref={netRef} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onWheel={onWheel}
      className="fill-view" style={{ position: 'relative', minHeight: 0, overflow: 'hidden', cursor: dragging ? 'grabbing' : 'grab', backgroundColor: 'transparent', backgroundImage: 'radial-gradient(var(--line) 1.2px, transparent 1.2px)', backgroundSize: `${24 * view.z}px ${24 * view.z}px`, backgroundPosition: `${view.px}px ${view.py}px`, touchAction: 'none' }}>
      <div className={data ? 'net-canvas' : undefined} style={{ position: 'absolute', left: 0, top: 0, width: W, height: H, transformOrigin: '0 0', transform: `translate(${view.px}px, ${view.py}px) scale(${view.z})` }}>
        <svg width={W} height={H} style={{ position: 'absolute', left: 0, top: 0, overflow: 'visible' }} aria-hidden="true">
          {intEdges.map((e) => <line key={e.id} className="edge" x1={e.x1} y1={e.y1} x2={e.x2} y2={e.y2} style={{ stroke: e.c, strokeWidth: e.w, opacity: e.op, strokeDasharray: e.dash }} />)}
          {xEdges.map((x) => (
            <g key={x.e.id} className="edge" style={{ opacity: x.op }}>
              <line x1={x.x1} y1={x.y1} x2={x.x2} y2={x.y2} style={{ stroke: x.c1, strokeWidth: 8, opacity: 0.1, strokeLinecap: 'round' }} />
              <line x1={x.x1} y1={x.y1} x2={x.mx} y2={x.my} style={{ stroke: x.c1, strokeWidth: x.w, opacity: 0.9 }} />
              <line x1={x.mx} y1={x.my} x2={x.x2} y2={x.y2} style={{ stroke: x.c2, strokeWidth: x.w, opacity: 0.9 }} />
              <line className="flow" x1={x.x1} y1={x.y1} x2={x.x2} y2={x.y2} style={{ stroke: '#FFFFFF', strokeWidth: 1.6, strokeDasharray: '3 11', opacity: 0.55, strokeLinecap: 'round' }} />
            </g>
          ))}
        </svg>
        {nodes.map((n) => {
          const p = pOf(n), at = pos[n.id], op = ops[n.id]
          if (!at || op === 0) return null
          const hot = sel === n.id || hover === n.id
          const isProj = n.type === 'project'
          const st = UCST[n.status] ?? UCST.planned
          const ucCount = nodes.filter((m) => m.type === 'use_case' && m.project_id === n.project_id).length
          return (
            <button key={n.id} className="nnode" onClick={() => setSel(n.id)} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)} aria-label={`${isProj ? L('Proyecto', 'Project') : L('Caso de uso', 'Use case')} ${n.label}`}
              style={{ position: 'absolute', left: at.x, top: at.y, transform: 'translate(-50%, -50%)', opacity: op, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6 }}>
              {isProj ? <>
                <span className="ncore" style={{ width: 78, height: 78, borderRadius: '50%', overflow: 'hidden', display: 'grid', placeItems: 'center', background: `radial-gradient(circle at 50% 40%, ${tint(p.color, 0.22)}, var(--card) 70%)`, border: `1.5px solid ${p.color}`, boxShadow: `0 0 0 ${hot ? 8 : 5}px ${tint(p.color, hot ? 0.28 : 0.12)}, 0 0 42px ${tint(p.color, hot ? 0.55 : 0.3)}`, color: p.color }}>
                  <ProjectIcon project={p} size={78} circle />
                </span>
                <span style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2, padding: '3px 8px', borderRadius: 6, background: 'var(--card)', border: '1px solid var(--line)' }}>
                  <span style={{ fontWeight: 600, fontSize: 12.5, whiteSpace: 'nowrap' }}>{n.label}</span>
                  <span className="mono" style={{ fontSize: 10, color: 'var(--muted)' }}>{ucCount} {L('casos de uso', 'use cases')}</span>
                </span>
              </> : <>
                <span className="ncore" style={{ width: 16, height: 16, borderRadius: '50%', background: 'var(--card)', border: `2.5px solid ${st.color}`, boxShadow: `0 0 0 ${hot ? 8 : 5}px ${tint(p.color, hot ? 0.28 : 0.12)}` }} />
                <span className="mono" style={{ position: 'absolute', top: 26, fontSize: 10.5, whiteSpace: 'nowrap', padding: '1px 6px', borderRadius: 4, background: hot ? tint(p.color, 0.3) : 'var(--card)', color: 'var(--fg)' }}>{n.label}</span>
              </>}
            </button>
          )
        })}
        {xEdges.map((x) => (
          <button key={`c${x.e.id}`} className="mono edge" onClick={() => setSel(`e:${x.e.id}`)} onMouseEnter={() => setHover(`e:${x.e.id}`)} onMouseLeave={() => setHover(null)}
            style={{ position: 'absolute', left: x.mx, top: x.my, transform: 'translate(-50%, -50%)', fontSize: 10, padding: '2px 7px', borderRadius: 999, background: 'var(--card)', border: `1px solid ${x.hot ? x.c1 : 'var(--line)'}`, color: 'var(--fg)', opacity: x.op, whiteSpace: 'nowrap', boxShadow: '0 2px 10px rgba(0,0,0,.25)' }}>
            {x.e.relation_label || 'link'}
          </button>
        ))}
      </div>

      {/* Filtros */}
      <div data-panel style={{ position: 'absolute', left: 14, top: 14, width: 248, background: 'var(--card)', border: '1px solid var(--line)', borderRadius: 10, padding: 12, display: 'flex', flexDirection: 'column', gap: 10, boxShadow: '0 10px 30px rgba(0,0,0,.25)' }}>
        <span style={{ fontSize: 10.5, color: 'var(--muted)', letterSpacing: '.06em', textTransform: 'uppercase' }}>{L('Filtros', 'Filters')}</span>
        <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
          <input type="checkbox" checked={crossOnly} onChange={() => setCrossOnly((c) => !c)} style={{ accentColor: 'var(--acc)', width: 14, height: 14 }} />
          <span>{L('Solo conexiones entre proyectos', 'Cross-project links only')}</span>
        </label>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {Object.entries(UCST).map(([k, v]) => (
            <button key={k} onClick={() => setStF((s) => ({ ...s, [k]: !s[k] }))} aria-pressed={stF[k]} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '3px 8px', borderRadius: 999, border: '1px solid var(--line)', fontSize: 11.5, opacity: stF[k] ? 1 : 0.4, background: 'var(--bg)' }}>
              <span style={{ width: 8, height: 8, borderRadius: '50%', border: `2px solid ${v.color}` }} />{ucStatusLabel(k, lang)}
            </button>
          ))}
        </div>
        <div style={{ borderTop: '1px solid var(--line)', paddingTop: 10, display: 'flex', flexDirection: 'column', gap: 6, fontSize: 11.5, color: 'var(--muted)' }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}><span style={{ width: 22, height: 1, background: 'var(--subtle)' }} />{L('Relación interna (imports)', 'Internal relation (imports)')}</span>
          <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}><span style={{ width: 22, height: 2, background: 'linear-gradient(90deg, #7C7CF0, #2FB67C)' }} />{L('Integración entre proyectos', 'Cross-project integration')}</span>
        </div>
        <Btn type="button" onClick={sync} loading={syncing} style={{ padding: '6px 10px', background: 'var(--elev)', fontSize: 12 }}>
          <Icon name="refresh" size={13} stroke={2} />{L('Sincronizar desde el código', 'Sync from code')}
        </Btn>
        <button className="hv" onClick={() => setForm({ kind: 'node' })} style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6, padding: '6px 10px', borderRadius: 7, border: '1px solid var(--line)', fontSize: 12 }}>
          <Icon name="plus" size={13} stroke={2} />{L('Nuevo caso de uso', 'New use case')}
        </button>
        <span className="mono" style={{ fontSize: 10.5, color: 'var(--muted)' }}>{data ? L(`${data.stats.nodes} nodos · ${data.stats.edges} aristas`, `${data.stats.nodes} nodes · ${data.stats.edges} edges`) : L('cargando…', 'loading…')}</span>
      </div>
      {error && <div style={{ position: 'absolute', left: 280, top: 14, right: 14 }}><ErrorLine text={error} /></div>}
      {data && nodes.length === 0 && (
        <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', pointerEvents: 'none', color: 'var(--muted)' }}>{L('La red está vacía: pulsa «Sincronizar desde el código».', 'The network is empty: click “Sync from code”.')}</div>
      )}

      <div className="mono" style={{ position: 'absolute', left: sel ? `calc(50% - ${Math.round(panel.width / 2)}px)` : '50%', top: 14, transform: 'translateX(-50%)', fontSize: 11, color: 'var(--muted)', padding: '5px 10px', borderRadius: 999, background: 'var(--card)', border: '1px solid var(--line)', whiteSpace: 'nowrap', pointerEvents: 'none', maxWidth: 'calc(100% - 300px)', overflow: 'hidden', textOverflow: 'ellipsis' }}>
        {L('hover = modo foco · clic = inspeccionar · arrastra para mover · rueda = zoom', 'hover = focus · click = inspect · drag = pan · wheel = zoom')}
      </div>

      <div style={{ position: 'absolute', left: 14, bottom: 14, display: 'flex', gap: 4, padding: 4, background: 'var(--card)', border: '1px solid var(--line)', borderRadius: 9 }}>
        <button className="hv" onClick={() => zoomBy(1 / 1.2)} aria-label={L('Alejar', 'Zoom out')} style={{ width: 30, height: 30, borderRadius: 6, display: 'grid', placeItems: 'center' }}><Icon name="minus" size={14} stroke={2} /></button>
        <span className="mono" style={{ minWidth: 46, display: 'grid', placeItems: 'center', fontSize: 11, color: 'var(--muted)' }}>{Math.round(view.z * 100)}%</span>
        <button className="hv" onClick={() => zoomBy(1.2)} aria-label={L('Acercar', 'Zoom in')} style={{ width: 30, height: 30, borderRadius: 6, display: 'grid', placeItems: 'center' }}><Icon name="plus" size={14} stroke={2} /></button>
        <button className="hv" onClick={fit} aria-label={L('Ajustar a la vista', 'Fit to view')} style={{ width: 30, height: 30, borderRadius: 6, display: 'grid', placeItems: 'center' }}><Icon name="fit" size={14} stroke={2} /></button>
      </div>

      <button aria-label={L('Minimapa: clic para centrar', 'Minimap: click to center')} onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); const wx = (e.clientX - r.left) / f, wy = (e.clientY - r.top) / f; setView((v) => ({ ...v, px: vw / 2 - wx * v.z, py: vh / 2 - wy * v.z })) }}
        style={{ position: 'absolute', bottom: 14, right: 14, width: MW + 2, height: MH + 2, background: 'var(--card)', border: '1px solid var(--line)', borderRadius: 9, overflow: 'hidden', cursor: 'crosshair' }}>
        <span style={{ position: 'absolute', left: 1, top: 1, width: MW, height: MH, display: 'block' }}>
          {nodes.filter((n) => ops[n.id] > 0 && pos[n.id]).map((n) => {
            const s = n.type === 'project' ? 8 : 4
            return <span key={n.id} style={{ position: 'absolute', left: pos[n.id].x * f, top: pos[n.id].y * f, width: s, height: s, margin: `-${s / 2}px 0 0 -${s / 2}px`, borderRadius: '50%', background: pOf(n).color, opacity: ops[n.id] < 0.5 ? 0.35 : 1 }} />
          })}
          <span style={{ position: 'absolute', left: (-view.px / view.z) * f, top: (-view.py / view.z) * f, width: (vw / view.z) * f, height: (vh / view.z) * f, border: '1.5px solid var(--acc)', borderRadius: 3, background: 'rgba(124,124,240,.08)' }} />
        </span>
      </button>

      {inspMounted && paneSel && <Inspector panel={panel} sel={paneSel} state={inspState} nodes={nodes} nodeById={nodeById} edges={edges} tasks={tasks ?? []} pOf={pOf} onSelect={setSel} onClose={() => setSel(null)} openTask={(id) => go('tasks', String(id))}
        onEdit={(x) => setForm(x)} onDelete={removeSel} onSyncProject={async (pid) => {
          setSyncing(true)
          try {
            const r = await api.post('/api/graph/sync', { project_id: pid })
            const total = Object.values(r.synced).reduce((n, x) => n + x.features, 0)
            toast(L('Módulos sincronizados', 'Modules synced'), `${total} ${L('módulos', 'modules')} · ${pid}`)
            reload()
          } catch (e) { toast(L('No se pudo sincronizar', 'Sync failed'), e.message, true) } finally { setSyncing(false) }
        }} syncing={syncing} />}
      {form?.kind === 'node' && <NodeForm node={form.node} projects={projects} defaultProject={project !== 'all' ? project : undefined} onClose={() => setForm(null)} onSaved={(n) => setSel(n.id)} />}
      {form?.kind === 'edge' && <EdgeForm source={form.source} edge={form.edge} nodes={nodes} pOf={pOf} onClose={() => setForm(null)} onSaved={(e) => setSel(`e:${e.id}`)} />}
    </section>
  )
}

function Inspector({ panel, sel, state = 'open', nodes, nodeById, edges, tasks, pOf, onSelect, onClose, openTask, onEdit, onDelete, onSyncProject, syncing }) {
  const { lang, L } = useT()
  const toast = useToast()
  const [changedAnalyzer, setChangedAnalyzer] = useState(null)
  const [savingAnalyzer, setSavingAnalyzer] = useState(false)
  useEffect(() => { setChangedAnalyzer(null) }, [sel])

  const { list: analyzerList, labels: apiLabels } = useAnalyzers()
  const analyzerLabels = { ...apiLabels, manual: L('sin analizador', 'no analyzer'), multi: L('varias tecnologías en subcarpetas', 'several technologies in subfolders') }

  let insp
  let projMeta = null
  const other = (e, from) => nodeById[e.source === from ? e.target : e.source]
  const xItem = (e, from) => { const o = other(e, from); return { key: e.id, label: o?.label, meta: e.relation_label || 'link', c: pOf(o).color, go: () => onSelect(`e:${e.id}`) } }
  const taskItem = (t) => ({ key: `t${t.id}`, label: t.title, meta: t.code || `#${t.id}`, c: STATUS[t.status].color, go: () => openTask(t.id) })

  if (sel.startsWith('e:')) {
    const e = edges.find((x) => `e:${x.id}` === sel)
    if (!e) return null
    const a = nodeById[e.source], b = nodeById[e.target]
    insp = {
      actions: [[L('Editar', 'Edit'), 'edit', () => onEdit({ kind: 'edge', edge: e })], [L('Eliminar', 'Delete'), 'trash', () => onDelete(sel), true]],
      kind: `${L('Integración', 'Integration')} · ${e.relation_label || 'link'}`, title: `${a.label} → ${b.label}`, sub: `${pOf(a).short} → ${pOf(b).short}`, color: pOf(a).color,
      desc: e.description, contract: e.relation_label,
      sections: [{ title: L('Extremos', 'Endpoints'), items: [a, b].map((m) => ({ key: m.id, label: m.label, meta: pOf(m).short, c: pOf(m).color, go: () => onSelect(m.id) })) }],
    }
  } else {
    const n = nodeById[sel]
    if (!n) return null
    const p = pOf(n)
    if (n.type === 'project') {
      projMeta = p
      const ucs = nodes.filter((m) => m.project_id === n.project_id && m.type === 'use_case')
      const xs = edges.filter((e) => e.type === 'cross_project_link' && (nodeById[e.source]?.project_id === n.project_id || nodeById[e.target]?.project_id === n.project_id))
      const act = tasks.filter((t) => t.project_id === n.project_id && t.status !== 'done')
      insp = {
        actions: [[L('Editar', 'Edit'), 'edit', () => onEdit({ kind: 'node', node: n })], [L('Conectar', 'Connect'), 'network', () => onEdit({ kind: 'edge', source: n.id })]],
        kind: L('Proyecto', 'Project'), title: p.name, sub: p.stack ? <StackBadges stack={p.stack} size={16} /> : 'general', color: p.color,
        stats: Object.entries(UCST).map(([k, v]) => ({ v: ucs.filter((u) => u.status === k).length, l: ucStatusLabel(k, lang), c: v.color })),
        sections: [
          { title: L('Casos de uso', 'Use cases'), items: ucs.map((u) => ({ key: u.id, label: u.label, meta: ucStatusLabel(u.status, lang), c: UCST[u.status]?.color, go: () => onSelect(u.id) })) },
          { title: L('Conexiones con otros proyectos', 'Cross-project connections'), items: xs.map((e) => xItem(e, nodeById[e.source]?.project_id === n.project_id ? e.source : e.target)) },
          { title: L('Tareas activas', 'Active tasks'), items: act.slice(0, 30).map(taskItem) },
        ],
      }
    } else {
      const xs = edges.filter((e) => e.type === 'cross_project_link' && (e.source === n.id || e.target === n.id))
      const ints = edges.filter((e) => (e.type === 'depends_on' || e.type === 'triggers') && (e.source === n.id || e.target === n.id))
      const key = n.label.toLowerCase()
      const folder = (n.meta?.path || '').split('/').pop()
      const related = tasks.filter((t) => t.project_id === n.project_id && (n.meta?.task === t.code || [key, folder].filter(Boolean).some((k) => `${t.title} ${t.description}`.toLowerCase().includes(k)))).slice(0, 8)
      const st = UCST[n.status] ?? UCST.planned
      insp = {
        actions: [[L('Editar', 'Edit'), 'edit', () => onEdit({ kind: 'node', node: n })], [L('Conectar', 'Connect'), 'network', () => onEdit({ kind: 'edge', source: n.id })], [L('Eliminar', 'Delete'), 'trash', () => onDelete(n.id), true]],
        kind: `${L('Caso de uso', 'Use case')} · ${ucStatusLabel(n.status, lang)}`, title: n.label, sub: p.name, color: st.color, desc: n.description,
        stats: n.meta?.files != null ? [{ v: n.meta.files, l: L('archivos', 'files'), c: p.color }, { v: n.meta.usecases ?? 0, l: 'use cases', c: p.color }, { v: n.meta.blocs ?? 0, l: 'blocs', c: p.color }] : null,
        sections: [
          { title: L('Integraciones externas', 'External integrations'), items: xs.map((e) => xItem(e, n.id)) },
          { title: L('Relaciones internas', 'Internal relations'), items: ints.map((e) => { const o = other(e, n.id); return { key: e.id, label: `${e.source === n.id ? '→' : '←'} ${o?.label}`, meta: ucStatusLabel(o?.status, lang), c: UCST[o?.status]?.color, go: () => onSelect(o.id) } }) },
          { title: L('Tareas relacionadas', 'Related tasks'), items: related.map(taskItem) },
        ],
      }
    }
  }

  const pickAnalyzer = async (val) => {
    if (!projMeta?.id || savingAnalyzer || (projMeta.analyzer ?? 'auto') === val) return
    setSavingAnalyzer(true)
    try {
      await api.patch(`/api/projects/${encodeURIComponent(projMeta.id)}`, { analyzer: val })
      setChangedAnalyzer(projMeta.id)
      toast(L('Analizador actualizado', 'Analyzer updated'), `${projMeta.name} → ${val}`)
    } catch (e) { toast(L('No se pudo actualizar', 'Could not update'), e.message, true) } finally { setSavingAnalyzer(false) }
  }

  return (
    <OverlayPortal>
    <div className="panel-backdrop panel-backdrop--fixed" data-panel data-state={state} onClick={onClose} aria-hidden="true" />
    <aside data-panel className="liquid-glass panel-overlay" data-state={state} style={{ position: 'fixed', top: 0, right: 0, bottom: 0, width: panel.width, display: 'flex', flexDirection: 'column', overflow: 'hidden', cursor: 'default' }}>
      <ResizeHandle panel={panel} offset={0} label={L('Cambiar el ancho del inspector', 'Resize inspector')} />
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, padding: 14, borderBottom: '1px solid var(--line)' }}>
        <span style={{ width: 10, height: 10, borderRadius: '50%', background: insp.color, marginTop: 5, flex: 'none', boxShadow: `0 0 12px ${insp.color}` }} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div className="mono" style={{ fontSize: 10.5, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: '.05em' }}>{insp.kind}</div>
          <div style={{ fontSize: 15, fontWeight: 600, marginTop: 2, overflowWrap: 'anywhere' }}>{insp.title}</div>
          <div className="mono" style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4, overflowWrap: 'anywhere' }}>{insp.sub}</div>
        </div>
        <button className="hv" onClick={onClose} aria-label={L('Cerrar inspector', 'Close inspector')} style={{ width: 28, height: 28, borderRadius: 6, display: 'grid', placeItems: 'center', flex: 'none' }}><Icon name="close" size={14} stroke={2} /></button>
      </div>
      <div style={{ display: 'flex', gap: 6, padding: '8px 14px', borderBottom: '1px solid var(--line)', flexWrap: 'wrap' }}>
        {insp.actions.map(([l, iconName, fn, isDanger]) => (
          <button key={l} className="hv" onClick={fn} style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '4px 10px', borderRadius: 6, border: `1px solid ${isDanger ? 'rgba(240,82,82,.4)' : 'var(--line)'}`, color: isDanger ? '#F05252' : 'var(--fg)', fontSize: 12, marginLeft: isDanger ? 'auto' : 0 }}>
            <Icon name={iconName} size={12} />{l}
          </button>
        ))}
      </div>
      <div style={{ flex: 1, overflowY: 'auto', padding: 14, display: 'flex', flexDirection: 'column', gap: 16 }}>
        {insp.desc && <p style={{ margin: 0, color: 'var(--muted)', lineHeight: 1.55 }}>{insp.desc}</p>}
        {insp.stats && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 6 }}>
            {insp.stats.map((s) => (
              <div key={s.l} style={{ padding: '7px 8px', borderRadius: 8, background: 'var(--bg)', border: '1px solid var(--line)', minWidth: 0 }}>
                <div style={{ fontSize: 18, fontWeight: 600 }}>{s.v}</div>
                <div className="trunc" style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 10.5, color: 'var(--muted)' }}><span style={{ width: 6, height: 6, borderRadius: '50%', border: `1.5px solid ${s.c}`, flex: 'none' }} /><span className="trunc">{s.l}</span></div>
              </div>
            ))}
          </div>
        )}
        {projMeta?.id && (() => {
          const curAn = projMeta.analyzer || 'auto'
          const det = projMeta.detected_analyzer || 'manual'
          const noAn = curAn === 'manual' || (curAn === 'auto' && det === 'manual')
          const opts = [
            ['auto', det === 'manual' ? L('Automático (sin analizador)', 'Automatic (no analyzer)') : L(`Automático (detectado: ${analyzerLabels[det] ?? det})`, `Automatic (detected: ${analyzerLabels[det] ?? det})`)],
            ...[...new Set([det, curAn])].filter((x) => x && x !== 'auto' && x !== 'manual' && x !== 'multi').map((x) => [x, analyzerLabels[x] ?? x]),
            ['manual', 'Manual'],
          ]
          return (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <span style={{ fontSize: 10.5, color: 'var(--muted)', letterSpacing: '.06em', textTransform: 'uppercase' }}>{L('Analizador de casos de uso', 'Use-case analyzer')}</span>
              <div role="radiogroup" aria-label={L('Analizador de casos de uso', 'Use-case analyzer')} style={{ border: '1px solid var(--line)', borderRadius: 9, overflow: 'hidden', background: 'var(--bg)' }}>
                {opts.map(([val, label], i) => {
                  const on = curAn === val
                  return (
                    <button key={val} type="button" role="radio" aria-checked={on} disabled={savingAnalyzer} onClick={() => pickAnalyzer(val)}
                      style={{ width: '100%', display: 'flex', alignItems: 'center', gap: 8, padding: '8px 10px', borderBottom: i === opts.length - 1 ? 0 : '1px solid var(--line)', background: on ? 'rgba(124,124,240,.1)' : 'transparent', textAlign: 'left', fontSize: 12, color: on ? 'var(--fg)' : 'var(--muted)' }}>
                      <span style={{ width: 13, height: 13, borderRadius: '50%', border: `2px solid ${on ? 'var(--acc)' : 'var(--subtle)'}`, display: 'grid', placeItems: 'center', flex: 'none' }}>
                        {on && <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--acc)' }} />}
                      </span>
                      <span style={{ fontWeight: on ? 500 : 400 }}>{label}</span>
                    </button>
                  )
                })}
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, color: 'var(--muted)' }}>
                {L('Otro analizador', 'Other analyzer')}
                <select value="" disabled={savingAnalyzer} onChange={(e) => e.target.value && pickAnalyzer(e.target.value)}
                  style={{ flex: 1, padding: '4px 7px', borderRadius: 6, border: '1px solid var(--line)', background: 'var(--card)', fontSize: 12 }}>
                  <option value="">{L(`Elegir entre ${analyzerList.length}…`, `Choose among ${analyzerList.length}…`)}</option>
                  {analyzerList.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                </select>
              </label>
              {changedAnalyzer === projMeta.id ? (
                <div style={{ padding: '9px 11px', borderRadius: 8, border: '1px solid var(--line)', background: 'var(--bg)', display: 'flex', flexDirection: 'column', gap: 8, fontSize: 12 }}>
                  <span style={{ color: 'var(--muted)' }}>{L('Se volverán a leer los módulos de este proyecto.', 'Project modules will be rescanned.')}</span>
                  <Btn primary type="button" loading={syncing} onClick={async () => { await onSyncProject(projMeta.id); setChangedAnalyzer(null) }}
                    style={{ alignSelf: 'flex-start', padding: '5px 11px', borderRadius: 6, fontSize: 12 }}>
                    {L('Sincronizar ahora', 'Sync now')}
                  </Btn>
                </div>
              ) : noAn && (
                <div style={{ padding: '9px 11px', borderRadius: 8, border: '1px solid rgba(210,153,34,.45)', background: 'rgba(210,153,34,.08)', display: 'flex', flexDirection: 'column', gap: 8, fontSize: 12 }}>
                  <span style={{ color: '#D29922' }}>{L('Este proyecto no tiene analizador: añade los casos de uso a mano.', 'This project has no analyzer: add use cases manually.')}</span>
                  <button type="button" className="hv" onClick={() => onEdit({ kind: 'node' })}
                    style={{ alignSelf: 'flex-start', padding: '5px 10px', borderRadius: 6, border: '1px solid var(--line)', background: 'var(--card)', fontSize: 12 }}>
                    {L('Añadir caso de uso', 'Add use case')}
                  </button>
                </div>
              )}
            </div>
          )
        })()}
        {insp.sections.map((sec) => (
          <div key={sec.title} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <span style={{ fontSize: 10.5, color: 'var(--muted)', letterSpacing: '.06em', textTransform: 'uppercase', marginBottom: 4 }}>{sec.title} <span className="mono">{sec.items.length || ''}</span></span>
            {sec.items.map((it) => (
              <button key={it.key} className="hv" onClick={it.go} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 8px', borderRadius: 6, textAlign: 'left', width: '100%' }}>
                <span style={{ width: 7, height: 7, borderRadius: '50%', background: it.c, flex: 'none' }} />
                <span className="trunc" style={{ flex: 1 }}>{it.label}</span>
                <span className="mono" style={{ fontSize: 10.5, color: 'var(--muted)' }}>{it.meta}</span>
              </button>
            ))}
            {!sec.items.length && <span style={{ fontSize: 12, color: 'var(--muted)', padding: '0 8px' }}>{L('Ninguna', 'None')}</span>}
          </div>
        ))}
        {insp.contract && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <span style={{ fontSize: 10.5, color: 'var(--muted)', letterSpacing: '.06em', textTransform: 'uppercase' }}>{L('Contrato', 'Contract')}</span>
            <span className="mono" style={{ fontSize: 12, padding: '8px 10px', borderRadius: 7, background: 'var(--bg)', border: '1px solid var(--line)' }}>{insp.contract}</span>
          </div>
        )}
      </div>
    </aside>
    </OverlayPortal>
  )
}
