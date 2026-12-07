import { useEffect, useRef } from 'react'
import { api } from '@/core/api'
import { useLive } from '@/core/live'
import { useSettings } from '@/core/settings'

/**
 * Avisos nativos del sistema operativo (macOS / Linux / Windows) cuando la pestaña del orquestador
 * no está en primer plano (otra pestaña del navegador o navegador minimizado / sin foco).
 * Usa `/api/actions/notify` con `store: false` para no depender de permisos del navegador ni duplicar entradas.
 */
export default function Notifier({ go }) {
  const { subscribe } = useLive()
  const { settings } = useSettings()
  const cfg = { enabled: false, questions: true, reviews: true, tests: true, done: true, ...(settings.notifications ?? {}) }
  const cfgRef = useRef(cfg)
  cfgRef.current = cfg
  const langRef = useRef(settings.language)
  langRef.current = settings.language
  const goRef = useRef(go)
  goRef.current = go
  const seen = useRef(new Set())

  useEffect(() => subscribe(async (msg) => {
    const c = cfgRef.current
    const en = langRef.current === 'en'
    if (!c.enabled) return
    // Solo lanzar aviso del sistema si la pestaña está oculta (otra pestaña) o la ventana no tiene foco.
    if (document.visibilityState === 'visible' && document.hasFocus()) return
    const p = msg.payload ?? {}
    const once = (key) => { if (seen.current.has(key)) return false; seen.current.add(key); return true }

    let n = null
    if (msg.event === 'notification.created' && once(`n${p.id}`)) {
      if (p.kind === 'task_done' && c.done) {
        n = { title: p.title, body: p.body || '', to: p.task_id ? ['tasks', String(p.task_id)] : ['tasks'] }
      } else if (p.kind === 'task_status' && c.done) {
        n = { title: p.title, body: p.body || '', to: p.task_id ? ['tasks', String(p.task_id)] : ['tasks'] }
      } else if (p.kind === 'handoff' && c.questions) {
        n = { title: p.title, body: p.body || '', to: p.task_id ? ['tasks', String(p.task_id)] : ['agents'] }
      }
    } else if (msg.event === 'message.created' && c.questions && p.recipient === 'Usuario' && p.sender !== 'Usuario' && once(`m${p.id}`)) {
      n = {
        title: en ? `${p.sender} ${p.kind === 'question' ? 'asks you' : 'messaged you'}` : `${p.sender} ${p.kind === 'question' ? 'te pregunta' : 'te escribe'}`,
        body: p.body,
        to: p.task_id ? ['tasks', `${p.task_id}:chat`] : ['agents'],
      }
    } else if (msg.event === 'task.updated' && c.reviews && p.review_state === 'pending_review' && once(`r${p.id}:${p.updated_at}`)) {
      n = {
        title: en ? 'Plan ready for approval' : 'Plan listo para aprobar',
        body: `${p.code || '#' + p.id} · ${p.title}${p.agent ? ` — ${p.agent}` : ''}`,
        to: ['tasks', `${p.id}:plan`],
      }
    } else if (msg.event === 'test.created' && c.tests && (p.status === 'failed' || p.status === 'error') && once(`t${p.id}`)) {
      let title = `#${p.task_id}`
      try { const t = await api.get(`/api/tasks/${p.task_id}`); title = `${t.code || '#' + t.id} · ${t.title}` } catch { /* */ }
      n = {
        title: en ? `${p.failed || ''} tests failed`.trim() : `Fallan ${p.failed || ''} tests`.replace('  ', ' '),
        body: `${title}${p.suite ? ` — ${p.suite}` : ''}`,
        to: ['tasks', `${p.task_id}:tests`],
      }
    }
    if (!n) return

    const bodyText = String(n.body || '').slice(0, 240)
    try {
      await api.post('/api/actions/notify', { title: n.title, message: bodyText, store: false })
    } catch {
      if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
        try {
          const note = new Notification(n.title, { body: bodyText, tag: `orch-${msg.event}-${p.id}` })
          note.onclick = () => { window.focus(); goRef.current(...n.to); note.close() }
        } catch { /* */ }
      }
    }
  }), [subscribe])

  return null
}
