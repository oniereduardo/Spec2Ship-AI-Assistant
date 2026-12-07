import { useCallback, useEffect, useRef, useState } from 'react'
import { useT } from '@/core/i18n'

/**
 * Ancho redimensionable de un panel lateral, recordado por panel en este navegador.
 * `max` puede ser una función (se evalúa en cada cambio: depende del tamaño de la ventana).
 */
export function usePanelWidth(id, { initial, min, max }) {
  const key = `panelWidth:${id}`
  const maxOf = useCallback(() => {
    try {
      const m = typeof max === 'function' ? max() : max
      return Math.max(min, Number.isFinite(m) ? m : initial)
    } catch {
      return Math.max(min, initial)
    }
  }, [min, max, initial])
  const clamp = useCallback((v) => Math.round(Math.min(Math.max(v, min), maxOf())), [min, maxOf])
  const [width, setWidth] = useState(() => {
    try { const v = Number(localStorage.getItem(key)); return v > 0 ? v : initial } catch { return initial }
  })
  const set = useCallback((v) => {
    const c = clamp(v)
    setWidth(c)
    try { localStorage.setItem(key, String(c)) } catch { /* sin storage: solo esta sesión */ }
  }, [clamp, key])
  const reset = useCallback(() => {
    setWidth(clamp(initial))
    try { localStorage.removeItem(key) } catch { /* sin storage */ }
  }, [clamp, initial, key])
  // Si la ventana encoge, el panel se ajusta a los nuevos límites.
  useEffect(() => {
    const on = () => setWidth((w) => clamp(w))
    on()
    window.addEventListener('resize', on)
    return () => window.removeEventListener('resize', on)
  }, [clamp])
  return { width, set, reset, min, maxOf }
}

/**
 * Tirador vertical para el borde de un panel. `side="left"`: el panel crece al arrastrar hacia la izquierda
 * (paneles anclados a la derecha). Ratón/táctil con captura de puntero; teclado con flechas, Inicio y Fin;
 * doble clic restablece el ancho por defecto.
 */
export function ResizeHandle({ panel, side = 'left', label, offset = -5 }) {
  const { L } = useT()
  const ariaLabel = label ?? L('Cambiar el ancho del panel', 'Resize panel')
  const drag = useRef(null)
  const [active, setActive] = useState(false)
  const dir = side === 'left' ? -1 : 1

  const end = () => {
    drag.current = null
    setActive(false)
    document.documentElement.classList.remove('resizing')
  }
  const onPointerDown = (e) => {
    if (e.button !== 0) return
    e.preventDefault()
    e.stopPropagation()
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = { x: e.clientX, w: panel.width }
    setActive(true)
    document.documentElement.classList.add('resizing')
  }
  const onPointerMove = (e) => {
    const d = drag.current
    if (!d) return
    panel.set(d.w + dir * (e.clientX - d.x))
  }
  const onKeyDown = (e) => {
    const step = e.shiftKey ? 96 : 24
    const grow = side === 'left' ? 'ArrowLeft' : 'ArrowRight'
    const shrink = side === 'left' ? 'ArrowRight' : 'ArrowLeft'
    if (e.key === grow) panel.set(panel.width + step)
    else if (e.key === shrink) panel.set(panel.width - step)
    else if (e.key === 'Home') panel.set(panel.min)
    else if (e.key === 'End') panel.set(panel.maxOf())
    else return
    e.preventDefault()
    e.stopPropagation()
  }

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={ariaLabel}
      aria-valuenow={panel.width}
      aria-valuemin={panel.min}
      aria-valuemax={panel.maxOf()}
      tabIndex={0}
      title={L('Arrastra para cambiar el ancho · doble clic para restablecer', 'Drag to resize · double-click to reset')}
      className={`resize-handle ${active ? 'on' : ''}`}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={end}
      onPointerCancel={end}
      onLostPointerCapture={end}
      onDoubleClick={panel.reset}
      onKeyDown={onKeyDown}
      onClick={(e) => e.stopPropagation()}
      style={{ position: 'absolute', top: 0, bottom: 0, [side]: offset, width: 10, cursor: 'col-resize', zIndex: 6, touchAction: 'none' }}
    />
  )
}
