import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { STATUS, tint } from '@/shared/utils/util'
import { statusLabel, useT } from '@/core/i18n'
import { Seg } from '@/shared/components/Form'
import { ProjectIcon } from '@/shared/components/Shared'

const DAY_MS = 86_400_000
const BASE_ROW_H = 42
const BASE_LEFT_W = 290
const MIN_ZOOM = 0.45
const MAX_ZOOM = 1.6
const ZOOM_STEP = 0.15

const SCALES = {
  day: { pxPerDay: 48, padBefore: 2, padAfter: 4 },
  week: { pxPerDay: 20, padBefore: 4, padAfter: 7 },
  month: { pxPerDay: 8, padBefore: 7, padAfter: 14 },
}

const clampZoom = (z) => Math.round(Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, z)) * 100) / 100

function startOfDay(ms) {
  const d = new Date(ms)
  d.setHours(0, 0, 0, 0)
  return d.getTime()
}

function parseMs(iso, fallback) {
  if (!iso) return fallback
  const t = Date.parse(iso)
  return Number.isFinite(t) ? t : fallback
}

function fmtShortDate(ms, lang) {
  try {
    return new Date(ms).toLocaleDateString(lang === 'en' ? 'en-US' : 'es-ES', {
      day: '2-digit',
      month: 'short',
    })
  } catch {
    return new Date(ms).toISOString().slice(0, 10)
  }
}

function fmtMonthYear(ms, lang) {
  try {
    return new Date(ms).toLocaleDateString(lang === 'en' ? 'en-US' : 'es-ES', {
      month: 'short',
      year: 'numeric',
    })
  } catch {
    return new Date(ms).toISOString().slice(0, 7)
  }
}

/** Diagrama de Gantt interactivo con animación en cascada y zoom autoajustable. */
export default function TaskGantt({ tasks, arg, selecting, selected, onOpen }) {
  const { lang, L } = useT()
  const [scale, setScale] = useState('day')
  const [zoom, setZoom] = useState(1)
  const [animKey, setAnimKey] = useState(0)
  const scrollRef = useRef(null)

  const todayMs = useMemo(() => startOfDay(Date.now()), [])

  // Métricas escaladas dinámicamente según el zoom actual
  const rowH = Math.max(24, Math.round(BASE_ROW_H * zoom))
  const leftW = Math.max(155, Math.round(BASE_LEFT_W * zoom))
  const headerMonthH = Math.max(16, Math.round(22 * zoom))
  const headerTickH = Math.max(18, Math.round(24 * zoom))
  const iconSize = Math.max(13, Math.round(18 * zoom))
  const titleFont = Math.max(10, Math.round(12 * zoom * 10) / 10)
  const metaFont = Math.max(8.5, Math.round(10 * zoom * 10) / 10)
  const barPadV = Math.max(3, Math.round(7 * zoom))
  const barH = Math.max(14, rowH - barPadV * 2)
  const barFont = Math.max(9.5, Math.round(11 * zoom * 10) / 10)
  const showMeta = zoom >= 0.68

  const { items, minMs, totalDays, basePxPerDay, pxPerDay, timelineW, ticks, months } = useMemo(() => {
    const cfg = SCALES[scale] ?? SCALES.day
    const computed = tasks.map((t) => {
      const created = parseMs(t.created_at, parseMs(t.updated_at, todayMs))
      const updated = parseMs(t.updated_at, created)
      const start = startOfDay(created)
      let end
      if (t.status === 'done' && t.completed_at) {
        const comp = parseMs(t.completed_at, updated)
        end = Math.max(start + DAY_MS, startOfDay(comp) + DAY_MS)
      } else if (t.estimated_hours && Number(t.estimated_hours) > 0) {
        const estDays = Math.max(1, Math.ceil(Number(t.estimated_hours) / 8))
        end = Math.max(start + estDays * DAY_MS, startOfDay(updated) + DAY_MS)
      } else {
        end = Math.max(start + DAY_MS, startOfDay(updated) + DAY_MS)
      }
      return { t, start, end }
    })

    computed.sort((a, b) => (a.start !== b.start ? a.start - b.start : a.end - b.end || a.t.id - b.t.id))

    const rawMin = computed.length ? Math.min(...computed.map((x) => x.start), todayMs) : todayMs
    const rawMax = computed.length ? Math.max(...computed.map((x) => x.end), todayMs + DAY_MS) : todayMs + 7 * DAY_MS

    const min = startOfDay(rawMin - cfg.padBefore * DAY_MS)
    const max = startOfDay(rawMax + cfg.padAfter * DAY_MS)
    const days = Math.max(10, Math.ceil((max - min) / DAY_MS))
    const scaledPx = Math.max(3.5, cfg.pxPerDay * zoom)
    const width = Math.max(320, Math.round(days * scaledPx))

    const tickList = []
    const step = scale === 'day' ? 1 : scale === 'week' ? 7 : 30
    for (let i = 0; i < days; i += step) {
      const ms = min + i * DAY_MS
      const d = new Date(ms)
      const isWeekend = d.getDay() === 0 || d.getDay() === 6
      tickList.push({
        ms,
        x: i * scaledPx,
        w: step * scaledPx,
        isWeekend: scale === 'day' && isWeekend,
        label:
          scale === 'day'
            ? String(d.getDate()).padStart(2, '0')
            : scale === 'week'
              ? fmtShortDate(ms, lang)
              : fmtMonthYear(ms, lang),
      })
    }

    const monthSpans = []
    if (scale !== 'month') {
      let curKey = ''
      for (let i = 0; i < days; i++) {
        const ms = min + i * DAY_MS
        const d = new Date(ms)
        const key = `${d.getFullYear()}-${d.getMonth()}`
        if (key !== curKey) {
          monthSpans.push({ key, label: fmtMonthYear(ms, lang), x: i * scaledPx, days: 1 })
          curKey = key
        } else {
          monthSpans[monthSpans.length - 1].days += 1
        }
      }
    }

    return {
      items: computed,
      minMs: min,
      totalDays: days,
      basePxPerDay: cfg.pxPerDay,
      pxPerDay: scaledPx,
      timelineW: width,
      ticks: tickList,
      months: monthSpans,
    }
  }, [tasks, scale, zoom, todayMs, lang])

  const todayX = ((todayMs - minMs) / DAY_MS) * pxPerDay

  const scrollToToday = useCallback(() => {
    const el = scrollRef.current
    if (!el) return
    const target = Math.max(0, todayX - (el.clientWidth - leftW) * 0.45)
    el.scrollTo({ left: target, behavior: 'smooth' })
  }, [todayX, leftW])

  const fitAll = useCallback(() => {
    const el = scrollRef.current
    if (!el) return
    const availW = Math.max(360, el.clientWidth - 4)
    const baseTotalW = BASE_LEFT_W + totalDays * basePxPerDay
    const idealZoom = availW / baseTotalW
    setZoom(clampZoom(idealZoom))
    el.scrollTo({ left: 0, behavior: 'smooth' })
  }, [totalDays, basePxPerDay])

  const zoomIn = () => setZoom((z) => clampZoom(z + ZOOM_STEP))
  const zoomOut = () => setZoom((z) => clampZoom(z - ZOOM_STEP))
  const resetZoom = () => setZoom(1)

  const handleScaleChange = (next) => {
    setScale(next)
    setAnimKey((k) => k + 1)
  }

  // Zoom suave con pinch-to-zoom / Ctrl+rueda usando listener NO pasivo para bloquear el zoom nativo de la página
  useEffect(() => {
    const el = scrollRef.current
    if (!el) return undefined
    const onWheel = (e) => {
      if (!e.ctrlKey && !e.metaKey) return
      e.preventDefault()
      e.stopPropagation()
      const delta = -e.deltaY * 0.004
      setZoom((z) => clampZoom(z + delta))
    }
    const blockGesture = (e) => e.preventDefault()
    el.addEventListener('wheel', onWheel, { passive: false })
    el.addEventListener('gesturestart', blockGesture, { passive: false })
    el.addEventListener('gesturechange', blockGesture, { passive: false })
    return () => {
      el.removeEventListener('wheel', onWheel)
      el.removeEventListener('gesturestart', blockGesture)
      el.removeEventListener('gesturechange', blockGesture)
    }
  }, [])

  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const target = Math.max(0, todayX - (el.clientWidth - leftW) * 0.5)
    el.scrollLeft = target
  }, [scale]) // eslint-disable-line react-hooks/exhaustive-deps

  const posById = useMemo(() => {
    const map = {}
    items.forEach((it, idx) => {
      const left = ((it.start - minMs) / DAY_MS) * pxPerDay
      const width = Math.max(18, ((it.end - it.start) / DAY_MS) * pxPerDay)
      map[it.t.id] = { idx, left, right: left + width, y: idx * rowH + rowH / 2 }
    })
    return map
  }, [items, minMs, pxPerDay, rowH])

  const depLines = useMemo(() => {
    const lines = []
    items.forEach((it) => {
      const to = posById[it.t.id]
      if (!to || !it.t.blocked_by?.length) return
      it.t.blocked_by.forEach((dep) => {
        const from = posById[dep.id]
        if (!from) return
        const midX = Math.max(from.right + 8, (from.right + to.left) / 2)
        const d = `M ${from.right} ${from.y} L ${midX} ${from.y} L ${midX} ${to.y} L ${to.left} ${to.y}`
        lines.push({ key: `${dep.id}-${it.t.id}`, d })
      })
    })
    return lines
  }, [items, posById])

  const selectedArgId = parseInt(arg, 10)
  const zoomPct = Math.round(zoom * 100)

  return (
    <div style={{ border: '1px solid var(--line)', borderRadius: 10, background: 'var(--card)', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {/* Barra superior del Gantt: escala, zoom, Ajustar, Hoy y leyenda */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', padding: '9px 14px', borderBottom: '1px solid var(--line)', background: 'var(--bg)' }}>
        <Seg
          label={L('Escala del diagrama de Gantt', 'Gantt chart scale')}
          value={scale}
          options={[
            ['day', L('Días', 'Days')],
            ['week', L('Semanas', 'Weeks')],
            ['month', L('Meses', 'Months')],
          ]}
          onChange={handleScaleChange}
        />

        {/* Controles de zoom con límites seguros */}
        <div
          role="group"
          aria-label={L('Zoom del diagrama de Gantt', 'Gantt chart zoom')}
          style={{ display: 'inline-flex', alignItems: 'center', border: '1px solid var(--line)', borderRadius: 7, overflow: 'hidden', background: 'var(--card)' }}
        >
          <button
            type="button"
            className="hv"
            onClick={zoomOut}
            disabled={zoom <= MIN_ZOOM}
            title={L('Alejar', 'Zoom out')}
            aria-label={L('Alejar', 'Zoom out')}
            style={{ width: 26, height: 26, display: 'grid', placeItems: 'center', fontSize: 14, opacity: zoom <= MIN_ZOOM ? 0.35 : 1 }}
          >
            −
          </button>
          <button
            type="button"
            className="hv mono"
            onClick={resetZoom}
            title={L('Restablecer al 100%', 'Reset to 100%')}
            style={{ padding: '0 7px', height: 26, fontSize: 11, color: 'var(--muted)', borderLeft: '1px solid var(--line)', borderRight: '1px solid var(--line)' }}
          >
            {zoomPct}%
          </button>
          <button
            type="button"
            className="hv"
            onClick={zoomIn}
            disabled={zoom >= MAX_ZOOM}
            title={L('Acercar', 'Zoom in')}
            aria-label={L('Acercar', 'Zoom in')}
            style={{ width: 26, height: 26, display: 'grid', placeItems: 'center', fontSize: 14, opacity: zoom >= MAX_ZOOM ? 0.35 : 1 }}
          >
            +
          </button>
        </div>

        <button
          type="button"
          className="hv"
          onClick={fitAll}
          title={L('Ajustar todo el diagrama en pantalla', 'Fit entire diagram to view')}
          style={{ padding: '4px 10px', borderRadius: 6, border: '1px solid var(--line)', fontSize: 12 }}
        >
          {L('Ajustar', 'Fit')}
        </button>

        <button
          type="button"
          className="hv"
          onClick={scrollToToday}
          style={{ padding: '4px 10px', borderRadius: 6, border: '1px solid var(--line)', fontSize: 12 }}
        >
          {L('Hoy', 'Today')}
        </button>

        <span style={{ marginLeft: 'auto', display: 'inline-flex', alignItems: 'center', gap: 12, flexWrap: 'wrap', fontSize: 11, color: 'var(--muted)' }}>
          {['planning', 'in_progress', 'testing', 'done'].map((st) => (
            <span key={st} style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <span style={{ width: 8, height: 8, borderRadius: 3, background: STATUS[st].color }} />
              {statusLabel(st, lang)}
            </span>
          ))}
        </span>
      </div>

      {/* Contenedor desplazable (soporta pinch-to-zoom / Ctrl+rueda sin escalar la página) */}
      <div ref={scrollRef} style={{ overflow: 'auto', maxHeight: 'calc(100vh - 210px)', overscrollBehavior: 'contain', touchAction: 'pan-x pan-y' }}>
        <div style={{ minWidth: leftW + timelineW }}>
          {/* Cabecera fija de fechas */}
          <div style={{ display: 'flex', borderBottom: '1px solid var(--line)', background: 'var(--card)', position: 'sticky', top: 0, zIndex: 4 }}>
            <div
              className="mono"
              style={{
                width: leftW,
                flex: 'none',
                padding: `0 ${Math.max(8, Math.round(14 * zoom))}px`,
                borderRight: '1px solid var(--line)',
                fontSize: Math.max(9, Math.round(10.5 * zoom * 10) / 10),
                letterSpacing: '.05em',
                textTransform: 'uppercase',
                color: 'var(--muted)',
                display: 'flex',
                alignItems: 'center',
                position: 'sticky',
                left: 0,
                zIndex: 5,
                background: 'var(--card)',
              }}
            >
              {L('Tarea', 'Task')} ({items.length})
            </div>
            <div style={{ position: 'relative', width: timelineW, flex: 'none' }}>
              {months.length > 0 && (
                <div style={{ position: 'relative', height: headerMonthH, borderBottom: '1px solid var(--line)' }}>
                  {months.map((m) => (
                    <span
                      key={m.key}
                      className="mono trunc"
                      style={{
                        position: 'absolute',
                        left: m.x,
                        width: m.days * pxPerDay,
                        height: headerMonthH,
                        padding: '0 6px',
                        fontSize: Math.max(8.5, Math.round(10 * zoom * 10) / 10),
                        textTransform: 'capitalize',
                        color: 'var(--muted)',
                        display: 'flex',
                        alignItems: 'center',
                        borderRight: '1px solid var(--line)',
                      }}
                    >
                      {m.label}
                    </span>
                  ))}
                </div>
              )}
              <div style={{ position: 'relative', height: headerTickH }}>
                {ticks.map((tk) => (
                  <span
                    key={tk.ms}
                    className="mono trunc"
                    style={{
                      position: 'absolute',
                      left: tk.x,
                      width: tk.w,
                      height: headerTickH,
                      fontSize: Math.max(8.5, Math.round(10 * zoom * 10) / 10),
                      color: tk.isWeekend ? 'var(--subtle)' : 'var(--muted)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: scale === 'day' ? 'center' : 'flex-start',
                      paddingLeft: scale === 'day' ? 0 : 4,
                      borderRight: '1px solid var(--line)',
                      background: tk.isWeekend ? 'rgba(255,255,255,.02)' : 'transparent',
                    }}
                  >
                    {tk.w >= 16 ? tk.label : ''}
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* Cuerpo del Gantt */}
          <div style={{ display: 'flex', position: 'relative' }}>
            {/* Columna izquierda sticky con tareas (autoajustada al zoom) */}
            <div style={{ width: leftW, flex: 'none', position: 'sticky', left: 0, zIndex: 3, background: 'var(--card)', borderRight: '1px solid var(--line)' }}>
              {items.map(({ t }, idx) => {
                const isSel = selectedArgId === t.id || (selecting && selected.has(t.id))
                return (
                  <button
                    key={t.id}
                    type="button"
                    className="hv"
                    onClick={() => onOpen(t)}
                    title={t.title}
                    style={{
                      width: '100%',
                      height: rowH,
                      padding: `0 ${Math.max(7, Math.round(12 * zoom))}px`,
                      display: 'flex',
                      alignItems: 'center',
                      gap: Math.max(5, Math.round(8 * zoom)),
                      textAlign: 'left',
                      borderBottom: idx === items.length - 1 ? 0 : '1px solid var(--line)',
                      background: isSel ? 'var(--acc-soft)' : 'transparent',
                    }}
                  >
                    {selecting && (
                      <input
                        type="checkbox"
                        checked={selected.has(t.id)}
                        onChange={() => {}}
                        aria-label={L(`Seleccionar ${t.ref}`, `Select ${t.ref}`)}
                        style={{ accentColor: 'var(--acc)', pointerEvents: 'none', flex: 'none' }}
                      />
                    )}
                    <ProjectIcon project={t.p} size={iconSize} />
                    <span style={{ display: 'flex', flexDirection: 'column', minWidth: 0, flex: 1 }}>
                      <span className="trunc" style={{ fontSize: titleFont, fontWeight: 500, lineHeight: 1.25 }}>{t.title}</span>
                      {showMeta && (
                        <span className="mono trunc" style={{ fontSize: metaFont, color: 'var(--muted)', lineHeight: 1.2 }}>
                          {t.ref}{t.estimated_hours != null ? ` · ${t.estimated_hours} h` : ''}{t.agent ? ` · ${t.agent}` : ''}
                        </span>
                      )}
                    </span>
                  </button>
                )
              })}
            </div>

            {/* Área de barras y líneas */}
            <div style={{ position: 'relative', width: timelineW, height: items.length * rowH, flex: 'none' }}>
              {/* Rejilla de columnas */}
              {ticks.map((tk) => (
                <div
                  key={tk.ms}
                  style={{
                    position: 'absolute',
                    top: 0,
                    bottom: 0,
                    left: tk.x,
                    width: tk.w,
                    borderRight: '1px solid var(--line)',
                    background: tk.isWeekend ? 'rgba(255,255,255,.02)' : 'transparent',
                    opacity: 0.5,
                    pointerEvents: 'none',
                  }}
                />
              ))}

              {/* Filas horizontales */}
              {items.map(({ t }, idx) => (
                <div
                  key={t.id}
                  style={{
                    position: 'absolute',
                    left: 0,
                    right: 0,
                    top: idx * rowH,
                    height: rowH,
                    borderBottom: idx === items.length - 1 ? 0 : '1px solid var(--line)',
                    pointerEvents: 'none',
                  }}
                />
              ))}

              {/* Línea vertical de Hoy */}
              {todayX >= 0 && todayX <= timelineW && (
                <div
                  title={L('Hoy', 'Today')}
                  style={{
                    position: 'absolute',
                    top: 0,
                    bottom: 0,
                    left: todayX,
                    width: 1.5,
                    background: 'var(--acc)',
                    opacity: 0.75,
                    zIndex: 2,
                    pointerEvents: 'none',
                  }}
                />
              )}

              {/* Conectores SVG de dependencias */}
              {depLines.length > 0 && (
                <svg
                  width={timelineW}
                  height={items.length * rowH}
                  style={{ position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 1 }}
                  aria-hidden="true"
                >
                  {depLines.map((ln) => (
                    <path
                      key={ln.key}
                      d={ln.d}
                      fill="none"
                      stroke="var(--muted)"
                      strokeWidth="1.25"
                      strokeDasharray="3 3"
                      opacity="0.55"
                    />
                  ))}
                </svg>
              )}

              {/* Barras animadas en cascada con estiramiento y rebote horizontal */}
              {items.map(({ t, start, end }, idx) => {
                const st = STATUS[t.status] ?? STATUS.pending
                const left = ((start - minMs) / DAY_MS) * pxPerDay
                const width = Math.max(18, ((end - start) / DAY_MS) * pxPerDay)
                const tip = `${t.title}\n${statusLabel(t.status, lang)} · ${fmtShortDate(start, lang)} → ${fmtShortDate(end - DAY_MS, lang)}${t.estimated_hours != null ? ` · ${t.estimated_hours} h` : ''}${t.agent ? ` · ${t.agent}` : ''}`
                return (
                  <button
                    key={`${animKey}-${t.id}`}
                    type="button"
                    className="gantt-bar"
                    title={tip}
                    onClick={() => onOpen(t)}
                    style={{
                      position: 'absolute',
                      top: idx * rowH + barPadV,
                      left,
                      width,
                      height: barH,
                      borderRadius: Math.max(4, Math.round(6 * zoom)),
                      background: tint(st.color, 0.2),
                      border: `1px solid ${tint(st.color, 0.55)}`,
                      overflow: 'hidden',
                      display: 'flex',
                      alignItems: 'center',
                      padding: `0 ${Math.max(4, Math.round(7 * zoom))}px`,
                      gap: 6,
                      zIndex: 2,
                      cursor: 'pointer',
                      animationDelay: `${Math.min(idx, 35) * 45}ms`,
                    }}
                  >
                    <span
                      style={{
                        position: 'absolute',
                        inset: 0,
                        width: `${t.pct}%`,
                        background: tint(st.color, 0.32),
                        pointerEvents: 'none',
                      }}
                    />
                    {width >= 32 && (
                      <span
                        className="trunc"
                        style={{
                          position: 'relative',
                          fontSize: barFont,
                          fontWeight: 500,
                          color: 'var(--fg)',
                        }}
                      >
                        {width >= 84 ? t.title : t.ref}
                      </span>
                    )}
                    {width >= 130 && t.pct > 0 && (
                      <span className="mono" style={{ position: 'relative', marginLeft: 'auto', fontSize: Math.max(8.5, barFont - 1), color: 'var(--muted)', flex: 'none' }}>
                        {t.pct}%
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
