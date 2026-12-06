import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { api, baseUrl, eventsUrl } from '@/core/api'
import { useSettings } from '@/core/settings'
import { getCurrentLang, statusLabel } from '@/core/i18n'
import { usePresence } from '@/shared/utils/motion'

// ---- Conexión en vivo (SSE) con pausa, último evento y «flash» de tareas ----
const LiveContext = createContext(null)

function describe(msg) {
  const p = msg.payload || {}
  const en = getCurrentLang() === 'en'
  const ref = p.code || (p.id ? `#${p.id}` : '')
  switch (msg.event) {
    case 'task.created': return p.bulk ? (en ? 'tasks imported' : 'tareas importadas') : `${ref} · ${en ? 'created' : 'creada'}`
    case 'task.updated': return `${ref} → ${statusLabel(p.status, en ? 'en' : 'es')}`
    case 'task.deleted': return `#${p.id} · ${en ? 'moved to trash' : 'a la papelera'}`
    case 'task.restored': return `${ref} · ${en ? 'restored' : 'restaurada'}`
    case 'log.created': return p.message || 'log'
    case 'handoff': return p.message || (en ? 'handoff' : 'relevo')
    case 'test.created': return `tests ${p.status} · ${p.passed ?? 0}✓ ${p.failed ?? 0}✗`
    case 'graph.synced': return en ? 'network synced from code' : 'red sincronizada desde el código'
    case 'doc.updated': case 'doc.created': return `doc · ${p.path}`
    case 'mcp.run': return `${p.id} · ${p.ok ? 'ok' : (en ? 'failed' : 'falló')}`
    case 'artifact.created': return `${en ? 'artifact' : 'artefacto'} · ${p.title}`
    case 'artifact.updated': return `${en ? 'artifact edited' : 'artefacto editado'} · ${p.title}`
    case 'artifact.exported': return `${en ? 'exported' : 'exportado'} ${String(p.format).toUpperCase()} · ${String(p.path).split('/').pop()}`
    case 'artifact.deleted': return `${en ? 'artifact trashed' : 'artefacto a la papelera'} · ${p.name}`
    case 'artifact.restored': return `${en ? 'artifact restored' : 'artefacto restaurado'} · ${p.name}`
    case 'trash.emptied': return en ? 'trash emptied' : 'papelera vaciada'
    case 'backup.created': return `${en ? 'backup saved' : 'copia guardada'} · ${p.name}`
    case 'agent.seen': return `${p.agent} ${en ? 'connected' : 'conectado'}`
    case 'agent.updated': return `${p.agent} ${en ? 'updated' : 'actualizado'}`
    case 'integration.updated': return `${en ? 'integration' : 'integración'} · ${p.id}`
    case 'integration.tested': return `${p.id} · ${p.ok ? (en ? 'connected' : 'conectada') : 'error'}`
    case 'action.created': return `${en ? 'action created' : 'acción creada'} · ${p.id}`
    case 'action.updated': return `${en ? 'action updated' : 'acción editada'} · ${p.id}`
    case 'action.deleted': return `${en ? 'action deleted' : 'acción eliminada'} · ${p.id}`
    case 'action.finished': return `${en ? 'action' : 'acción'} ${p.id} · ${p.ok ? 'ok' : (en ? 'failed' : 'falló')}`
    case 'project.updated': return `${en ? 'project' : 'proyecto'} · ${p.name || p.id}`
    case 'settings.updated': return en ? 'settings saved' : 'ajustes guardados'
    case 'message.created': return `${p.sender} → ${p.recipient === '*' ? (en ? 'agents' : 'agentes') : p.recipient}: ${String(p.body).slice(0, 60)}`
    case 'message.read': return en ? `${p.reader} read ${p.count} message${p.count === 1 ? '' : 's'}` : `${p.reader} leyó ${p.count} mensaje${p.count === 1 ? '' : 's'}`
    default: return msg.event
  }
}

const RETRY_S = 10

export function LiveProvider({ children, mockData }) {
  const { settings, reload: reloadSettings } = useSettings()
  const toast = useToast()
  const en = settings.language === 'en'
  const transport = settings.transport || 'sse'
  const pollS = settings.poll_s || 3
  const [connected, setConnected] = useState(!!mockData)
  const [paused, setPaused] = useState(false)
  const [lastEvent, setLastEvent] = useState('')
  const [flash, setFlash] = useState({})
  const [latency, setLatency] = useState(mockData ? 4 : null)
  const [offline, setOffline] = useState(null) // null | { since, attempt, retryIn }
  const [reconnecting, setReconnecting] = useState(false)
  const listeners = useRef(new Set())
  const pausedRef = useRef(false)
  pausedRef.current = paused
  const offlineRef = useRef(null)
  offlineRef.current = offline
  const [epoch, setEpoch] = useState(0) // fuerza reabrir el transporte tras reconectar

  const emit = useCallback((msg) => listeners.current.forEach((fn) => fn(msg)), [])

  const health = useCallback(async () => {
    const t0 = performance.now()
    try {
      const r = await fetch(`${baseUrl()}/api/health`, { cache: 'no-store' })
      if (!r.ok) throw new Error(String(r.status))
      setLatency(Math.round(performance.now() - t0))
      return true
    } catch { return false }
  }, [])

  const goOffline = useCallback(() => {
    setConnected(false)
    setOffline((o) => o ?? { since: Date.now(), attempt: 1, retryIn: RETRY_S })
  }, [])

  const backOnline = useCallback(() => {
    const was = offlineRef.current
    setOffline(null)
    setReconnecting(false)
    if (was) {
      toast(en ? 'Connection restored' : 'Conexión restablecida', `${transport === 'sse' ? 'SSE' : 'polling'} · ${latency ?? '–'} ms`)
      reloadSettings()
      emit({ event: 'reconnect', payload: {} })
      setEpoch((e) => e + 1)
    }
  }, [emit, reloadSettings, toast, transport, latency, en])

  const retryNow = useCallback(async () => {
    setReconnecting(true)
    const ok = await health()
    if (ok) backOnline()
    else {
      setReconnecting(false)
      setOffline((o) => (o ? { ...o, attempt: o.attempt + 1, retryIn: RETRY_S } : o))
    }
  }, [health, backOnline])

  // Cuenta atrás de reintentos mientras no hay conexión.
  useEffect(() => {
    if (!offline) return undefined
    const t = setInterval(() => {
      const o = offlineRef.current
      if (!o) return
      if (o.retryIn <= 1) retryNow()
      else setOffline({ ...o, retryIn: o.retryIn - 1 })
    }, 1000)
    return () => clearInterval(t)
  }, [Boolean(offline), retryNow]) // eslint-disable-line react-hooks/exhaustive-deps

  // Transporte: SSE (con polling de respaldo si cae) o polling puro.
  useEffect(() => {
    if (offline || mockData) return undefined
    let es
    let timer
    const onMsg = (msg) => {
      if (pausedRef.current) return
      setLastEvent(describe(msg))
      const id = msg.payload?.task_id ?? (msg.event.startsWith('task.') ? msg.payload?.id : null)
      const parent = msg.payload?.parent_id
      if (id || parent) {
        const now = Date.now()
        setFlash((f) => ({ ...f, ...(id ? { [id]: now } : {}), ...(parent ? { [parent]: now } : {}) }))
      }
      emit(msg)
    }
    if (transport === 'sse') {
      let lastBeat = Date.now()
      es = new EventSource(eventsUrl())
      es.addEventListener('ready', () => { lastBeat = Date.now(); setConnected(true); health() })
      es.addEventListener('ping', () => { lastBeat = Date.now() })
      // Un proxy puede dejar el stream abierto aunque el backend haya caído: latido + salud cada 10 s.
      timer = setInterval(async () => {
        const ok = await health()
        if (!ok) { es.close(); goOffline() }
        else if (Date.now() - lastBeat > 25000) { es.close(); setEpoch((x) => x + 1) }
      }, 10000)
      es.onmessage = (e) => { lastBeat = Date.now(); try { onMsg(JSON.parse(e.data)) } catch { /* ping */ } }
      es.onerror = async () => {
        es.close()
        if (await health()) setTimeout(() => setEpoch((x) => x + 1), 1500)
        else goOffline()
      }
    } else {
      const tick = async () => {
        if (await health()) {
          setConnected(true)
          if (!pausedRef.current) emit({ event: 'poll', payload: {} })
        } else goOffline()
      }
      tick()
      timer = setInterval(tick, pollS * 1000)
    }
    return () => { es?.close(); clearInterval(timer) }
  }, [transport, pollS, epoch, Boolean(offline)]) // eslint-disable-line react-hooks/exhaustive-deps

  const subscribe = useCallback((fn) => { listeners.current.add(fn); return () => listeners.current.delete(fn) }, [])
  const displayEvent = lastEvent || (en ? 'waiting for events…' : 'esperando eventos…')
  const value = { connected, paused, setPaused, lastEvent: displayEvent, flash, subscribe, latency, offline, reconnecting, retryNow, transport, pollS, mockData }
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>
}

export const useLive = () => useContext(LiveContext)

/** Carga `path` y la recarga cuando llega un evento cuyo nombre empieza por alguno de `topics`. */
export function useData(path, topics = []) {
  const { subscribe, mockData } = useLive()
  const mockHit = mockData && path ? (mockData[path] ?? mockData[path.split('?')[0]] ?? null) : null
  const [data, setData] = useState(mockHit)
  const [error, setError] = useState(null)
  const pathRef = useRef(path)
  pathRef.current = path

  const load = useCallback(async () => {
    const p = pathRef.current
    if (!p) return
    if (mockData) {
      setData(mockData[p] ?? mockData[p.split('?')[0]] ?? null)
      return
    }
    try {
      const d = await api.get(p)
      if (pathRef.current === p) { setData(d); setError(null) }
    } catch (e) { setError(e.message) }
  }, [mockData])

  useEffect(() => { if (!mockData) { setData(null); load() } }, [path, load, mockData])
  const key = topics.join('|')
  useEffect(() => {
    let t
    const unsub = subscribe((msg) => {
      const hit = key && key.split('|').some((p) => msg.event.startsWith(p))
      if (msg.event === 'reconnect' || (msg.event === 'poll' && key) || hit) { clearTimeout(t); t = setTimeout(load, 250) }
    })
    return () => { clearTimeout(t); unsub() }
  }, [subscribe, load, key])

  return { data, error, reload: load }
}

// ---- Toasts ----
const TOAST_MS = 3200
const ToastContext = createContext(() => {})

function ToastItem({ t, onDone }) {
  const [open, setOpen] = useState(true)
  const { mounted, state } = usePresence(open, 200)
  const remRef = useRef(TOAST_MS)
  const startRef = useRef(0)
  const timerRef = useRef(null)

  const arm = useCallback((ms) => {
    clearTimeout(timerRef.current)
    startRef.current = performance.now()
    timerRef.current = setTimeout(() => setOpen(false), Math.max(80, ms))
  }, [])

  useEffect(() => {
    arm(TOAST_MS)
    return () => clearTimeout(timerRef.current)
  }, [arm])

  useEffect(() => {
    if (!mounted) onDone(t.id)
  }, [mounted, onDone, t.id])

  const onEnter = () => {
    clearTimeout(timerRef.current)
    remRef.current = Math.max(200, remRef.current - (performance.now() - startRef.current))
  }
  const onLeave = () => {
    if (open) arm(remRef.current)
  }

  if (!mounted) return null
  return (
    <div
      className="toast-item glass"
      data-state={state}
      role="status"
      onMouseEnter={onEnter}
      onMouseLeave={onLeave}
      onClick={() => setOpen(false)}
      style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '10px 14px 12px', borderRadius: 10, minWidth: 260, maxWidth: 380, cursor: 'pointer' }}
    >
      <span style={{ width: 20, height: 20, borderRadius: '50%', display: 'grid', placeItems: 'center', background: t.bad ? 'rgba(240,82,82,.18)' : 'rgba(47,182,124,.18)', color: t.bad ? 'var(--bad)' : 'var(--ok)', flex: 'none' }}>
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" aria-hidden="true"><path d={t.bad ? 'M6 6l12 12M18 6L6 18' : 'M5 12l5 5 9-10'} /></svg>
      </span>
      <span style={{ display: 'flex', flexDirection: 'column', gap: 1, minWidth: 0 }}>
        <span style={{ fontWeight: 500 }}>{t.text}</span>
        {t.sub && <span className="mono trunc" style={{ fontSize: 10.5, color: 'var(--muted)' }}>{t.sub}</span>}
      </span>
      <span className="toast-bar" aria-hidden="true" style={{ background: t.bad ? 'var(--bad)' : 'var(--ok)', animationDuration: `${TOAST_MS}ms` }} />
    </div>
  )
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const seq = useRef(0)
  const push = useCallback((text, sub = '', bad = false) => {
    const id = ++seq.current
    setToasts((t) => t.concat([{ id, text, sub, bad }]).slice(-4))
    if (typeof window !== 'undefined' && text) {
      window.dispatchEvent(new CustomEvent('spec2ship:web-notification', {
        detail: {
          id: `web-${Date.now()}-${id}`,
          kind: 'web',
          title: String(text),
          body: String(sub || ''),
          agent: '',
          level: bad ? 'error' : 'info',
          read_at: null,
          created_at: new Date().toISOString(),
        },
      }))
    }
  }, [])
  const remove = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div style={{ position: 'fixed', right: 16, bottom: 16, zIndex: 70, display: 'flex', flexDirection: 'column', gap: 8, alignItems: 'flex-end', pointerEvents: 'none' }}>
        {toasts.map((t) => <ToastItem key={t.id} t={t} onDone={remove} />)}
      </div>
    </ToastContext.Provider>
  )
}
export const useToast = () => useContext(ToastContext)
