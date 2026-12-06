import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '@/core/api'
import { statusLabel, ucStatusLabel, useT } from '@/core/i18n'
import Icon from '@/shared/components/Icons'
import { useScrollLock } from '@/shared/utils/scroll'
import { usePresence, useReducedMotion } from '@/shared/utils/motion'
import { humanSkillName } from '@/shared/components/Shared'

const fold = (t) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

/** Resalta los términos buscados dentro del fragmento (sin distinguir tildes). */
function Hl({ text, q }) {
  const terms = q.split(/\s+/).filter((t) => t.length > 1).map(fold)
  if (!terms.length) return text
  const f = fold(text)
  const marks = []
  terms.forEach((t) => { let i = f.indexOf(t); while (i >= 0) { marks.push([i, i + t.length]); i = f.indexOf(t, i + t.length) } })
  marks.sort((a, b) => a[0] - b[0])
  const out = []
  let pos = 0
  marks.forEach(([a, b], k) => { if (a < pos) return; out.push(text.slice(pos, a)); out.push(<mark key={k} style={{ background: 'rgba(124,124,240,.28)', color: 'var(--fg)', borderRadius: 3, padding: '0 1px' }}>{text.slice(a, b)}</mark>); pos = b })
  out.push(text.slice(pos))
  return out
}

const NAV = [
  ['dashboard', 'Dashboard', 'Dashboard'],
  ['tasks', 'Tablero de tareas', 'Task board'],
  ['agents', 'Agentes', 'Agents'],
  ['repo', 'Repositorio', 'Repository'],
  ['docs', 'Guías y reglas', 'Guides & rules'],
  ['artifacts', 'Artefactos', 'Artifacts'],
  ['skills', 'Habilidades', 'Skills'],
  ['mcp', 'MCPs y conectores', 'MCPs & connectors'],
  ['network', 'Red de casos de uso', 'Use-case network'],
  ['actions', 'Acciones', 'Actions'],
]

export default function Palette({ onClose, go, byId }) {
  const { lang, en, L } = useT()
  const reduced = useReducedMotion()
  const [alive, setAlive] = useState(true)
  const { state } = usePresence(alive, 200)
  const [q, setQ] = useState('')
  const [idx, setIdx] = useState(0)
  const [all, setAll] = useState(null)
  const [deep, setDeep] = useState(null)
  const input = useRef(null)
  const prevFocus = useRef(typeof document !== 'undefined' ? document.activeElement : null)
  const closingRef = useRef(false)
  const timerRef = useRef(null)
  useScrollLock()

  const requestClose = useCallback(() => {
    if (closingRef.current) return
    closingRef.current = true
    if (reduced) { onClose?.(); return }
    setAlive(false)
    timerRef.current = setTimeout(() => onClose?.(), 200)
  }, [onClose, reduced])

  const KIND = useMemo(() => (en
    ? { task: 'TASK', message: 'MSG', doc: 'GUIDE', skill: 'SKILL', artifact: 'ARTIF.' }
    : { task: 'TAREA', message: 'MENSAJE', doc: 'GUÍA', skill: 'SKILL', artifact: 'ARTEF.' }
  ), [en])

  useEffect(() => {
    input.current?.focus()
    const prev = prevFocus.current
    return () => {
      clearTimeout(timerRef.current)
      if (prev && typeof prev.focus === 'function' && document.contains(prev)) {
        try { prev.focus() } catch { /* ignore */ }
      }
    }
  }, [])
  useEffect(() => {
    Promise.allSettled([
      api.get('/api/tasks?limit=2000'), api.get('/api/docs'), api.get('/api/skills'), api.get('/api/mcps'), api.get('/api/graph'), api.get('/api/artifacts'),
    ]).then(([t, d, s, m, g, ar]) => {
      const v = (r) => (r.status === 'fulfilled' ? r.value : null)
      const items = NAV.map(([id, esL, enL]) => ({ label: en ? enL : esL, sub: L('vista', 'view'), kind: L('VISTA', 'VIEW'), c: 'var(--acc)', go: () => go(id) }))
      ;(v(t) ?? []).forEach((x) => items.push({ key: `tasks:${x.id}:plan`, label: x.title, sub: `${x.code ?? '#' + x.id} · ${statusLabel(x.status, lang)}`, kind: KIND.task, c: byId[x.project_id]?.color, go: () => go('tasks', String(x.id)) }))
      ;(v(ar) ?? []).forEach((x) => items.push({ label: x.title, sub: `${byId[x.project_id]?.short ?? 'General'} · ${x.type}`, kind: KIND.artifact, c: byId[x.project_id]?.color ?? '#8B93A1', go: () => go('artifacts', `${x.project_id}/${x.name}`) }))
      ;(v(d) ?? []).forEach((x) => items.push({ label: x.name.replace(/\.md$/i, ''), sub: x.scope === 'global' ? L('Global', 'Global') : (byId[x.project_id]?.short ?? ''), kind: KIND.doc, c: '#8B93A1', go: () => go('docs', x.path) }))
      ;(v(s) ?? []).forEach((x) => items.push({ label: humanSkillName(x.name), sub: x.triggers[0] || x.description, kind: 'SKILL', c: '#7C7CF0', go: () => go('skills', x.id) }))
      ;(v(m)?.servers ?? []).forEach((x) => items.push({ label: x.name, sub: x.description || (x.type === 'openapi' ? 'OpenAPI' : 'MCP'), kind: x.type === 'external-script' ? 'SCRIPT' : 'MCP', c: x.status === 'active' ? '#2FB67C' : '#F05252', go: () => go('mcp', x.id) }))
      ;(v(g)?.nodes ?? []).forEach((x) => items.push({ label: x.label, sub: x.type === 'project' ? L('proyecto', 'project') : `${L('caso de uso', 'use case')} · ${byId[x.project_id]?.short ?? x.project_id} · ${ucStatusLabel(x.status, lang)}`, kind: L('NODO', 'NODE'), c: byId[x.project_id]?.color, go: () => go('network', x.id) }))
      setAll(items)
    })
  }, [go, byId, en, lang, KIND]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const s = q.trim()
    if (s.length < 2) { setDeep(null); return undefined }
    const t = setTimeout(() => {
      api.get(`/api/search?q=${encodeURIComponent(s)}&limit=30`).then((r) => setDeep({ q: s, ...r })).catch(() => setDeep({ q: s, results: [], total: 0 }))
    }, 220)
    return () => clearTimeout(t)
  }, [q])

  const res = useMemo(() => {
    if (!all) return []
    const s = fold(q.trim())
    const quick = s ? all.filter((i) => fold(`${i.label} ${i.sub} ${i.kind}`).includes(s)) : all.slice(0, 6).concat(all.filter((i) => i.kind === KIND.task).slice(0, 6))
    const out = quick.slice(0, deep?.results?.length ? 6 : 14)
    if (deep && s) {
      const seen = new Set(out.map((i) => i.key).filter(Boolean))
      deep.results.filter((r) => !r.project_id || r.project_id === 'general' || byId[r.project_id]).forEach((r) => {
        const key = `${r.view}:${r.arg}`
        if (seen.has(key)) return
        seen.add(key)
        out.push({ key, deep: true, first: !out.some((x) => x.deep), label: r.title, sub: r.sub, snippet: r.snippet, kind: KIND[r.kind] ?? r.kind.toUpperCase(), c: byId[r.project_id]?.color ?? '#8B93A1', go: () => go(r.view, r.arg) })
      })
    }
    return out
  }, [all, q, deep, byId, go, KIND])
  const cur = Math.min(idx, Math.max(0, res.length - 1))
  const pick = (it) => { it.go(); requestClose() }
  const listRef = useRef(null)
  const itemRefs = useRef({})
  const [hl, setHl] = useState(null)

  const syncHl = useCallback(() => {
    const el = itemRefs.current[cur]
    const list = listRef.current
    if (el && list) {
      el.scrollIntoView({ block: 'nearest' })
      let y = 0
      let node = el
      while (node && node !== list) {
        y += node.offsetTop
        node = node.offsetParent
      }
      setHl({ y, h: el.offsetHeight })
    } else {
      setHl(null)
    }
  }, [cur])

  useEffect(() => {
    syncHl()
    const raf = requestAnimationFrame(syncHl)
    return () => cancelAnimationFrame(raf)
  }, [syncHl, res.length, q, deep])

  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setIdx((i) => Math.min(Math.max(0, res.length - 1), i + 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setIdx((i) => Math.max(0, i - 1)) }
    else if (e.key === 'Enter') { e.preventDefault(); if (res[cur]) pick(res[cur]) }
    else if (e.key === 'Escape') { e.stopPropagation(); requestClose() }
  }

  return (
    <div className="modal-backdrop" data-state={state} onClick={requestClose} style={{ position: 'fixed', inset: 0, background: 'rgba(5,6,9,.5)', zIndex: 60, display: 'flex', justifyContent: 'center', padding: '12vh 16px 16px' }}>
      <div className="modal-panel glass-strong" data-state={state} role="dialog" aria-modal="true" aria-label={L('Paleta de comandos', 'Command palette')} onKeyDown={onKey} onClick={(e) => e.stopPropagation()} style={{ width: 'min(760px, 100%)', height: 'fit-content', maxHeight: '76vh', borderRadius: 14, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <label style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '0 16px', height: 52, borderBottom: '1px solid var(--line)' }}>
          <Icon name="search" size={17} stroke={2} style={{ color: 'var(--muted)' }} />
          <span className="sr-only">{L('Buscar', 'Search')}</span>
          <input ref={input} className="bare-input" value={q} onChange={(e) => { setQ(e.target.value); setIdx(0) }} placeholder={L('Buscar en tareas, planes, mensajes, guías y artefactos…', 'Search tasks, plans, messages, guides, and artifacts…')} style={{ flex: 1, border: 0, outline: 'none', background: 'transparent', fontSize: 15, height: '100%' }} />
          <span className="mono" style={{ fontSize: 10.5, padding: '1px 6px', borderRadius: 4, border: '1px solid var(--line)', color: 'var(--muted)' }}>esc</span>
        </label>
        <div ref={listRef} className={`menu-list ${hl ? 'has-hl' : ''}`} style={{ overflowY: 'auto', padding: 6 }}>
          {hl && res.length > 0 && <span className="menu-hl glass-pill pal-hl" aria-hidden="true" style={{ height: hl.h, transform: `translate3d(0, ${hl.y}px, 0)` }} />}
          {!all && Array.from({ length: 6 }).map((_, i) => <div key={i} className="skel" style={{ height: 30, margin: 4 }} />)}
          {res.map((p, i) => (
            <div key={i}>
              {p.first && <div style={{ fontSize: 10.5, color: 'var(--muted)', letterSpacing: '.06em', textTransform: 'uppercase', padding: '10px 10px 4px' }}>{L('En el contenido', 'In content')} <span className="mono">{deep?.total}</span></div>}
              <button ref={(el) => { if (el) itemRefs.current[i] = el; else delete itemRefs.current[i] }} className={`pal ${i === cur ? 'on' : ''}`} onClick={() => pick(p)} onMouseEnter={() => setIdx(i)} style={{ width: '100%', display: 'flex', alignItems: p.deep ? 'flex-start' : 'center', gap: 10, padding: '8px 10px', borderRadius: 7, textAlign: 'left' }}>
                <span style={{ width: 8, height: 8, borderRadius: '50%', background: p.c || '#8B93A1', flex: 'none', marginTop: p.deep ? 5 : 0 }} />
                <span style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 2 }}>
                  <span className="trunc">{p.deep ? <Hl text={p.label} q={q} /> : p.label}</span>
                  {p.deep && <span style={{ fontSize: 12, color: 'var(--muted)', lineHeight: 1.45, overflow: 'hidden', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical' }}><Hl text={p.snippet} q={q} /></span>}
                </span>
                <span className="mono trunc" style={{ fontSize: 11, color: 'var(--muted)', maxWidth: 200 }}>{p.sub}</span>
                <span className="mono" style={{ fontSize: 10, padding: '1px 6px', borderRadius: 4, background: 'var(--elev)', color: 'var(--muted)', minWidth: 52, textAlign: 'center' }}>{p.kind}</span>
              </button>
            </div>
          ))}
          {q.trim().length >= 2 && deep?.q !== q.trim() && <div className="mono" style={{ padding: '8px 10px', fontSize: 11, color: 'var(--muted)' }}>{L('buscando en el contenido…', 'searching content…')}</div>}
          {all && !res.length && (q.trim().length < 2 || deep?.q === q.trim()) && <div style={{ padding: 28, textAlign: 'center', color: 'var(--muted)' }}>{L('Sin resultados', 'No results')}</div>}
        </div>
        <div className="mono" style={{ display: 'flex', gap: 16, padding: '8px 14px', borderTop: '1px solid var(--line)', fontSize: 10.5, color: 'var(--muted)', background: 'var(--elev)' }}>
          <span>{L('↑↓ navegar', '↑↓ navigate')}</span><span>{L('↵ abrir', '↵ open')}</span><span>{L('esc cerrar', 'esc close')}</span>
          <span style={{ marginLeft: 'auto' }}>
            {L(`${res.length} resultados`, `${res.length} results`)}
            {deep?.total > 30 ? L(` · ${deep.total} en el contenido (los 30 mejores)`, ` · ${deep.total} in content (top 30)`) : ''}
          </span>
        </div>
      </div>
    </div>
  )
}
