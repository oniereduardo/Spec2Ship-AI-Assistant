import { useEffect, useRef, useState } from 'react'

/** Curva cúbica suave de frenado para interpolaciones con requestAnimationFrame. */
export function easeOutCubic(t) {
  const x = Math.max(0, Math.min(1, t))
  return 1 - (1 - x) ** 3
}

/** Detecta prefers-reduced-motion: reduce y escucha cambios en vivo (seguro en SSR/Node). */
export function getReducedMotion() {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

export function useReducedMotion() {
  const [reduced, setReduced] = useState(getReducedMotion)
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return undefined
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const update = () => setReduced(mq.matches)
    update()
    if (mq.addEventListener) mq.addEventListener('change', update)
    else if (mq.addListener) mq.addListener(update)
    return () => {
      if (mq.removeEventListener) mq.removeEventListener('change', update)
      else if (mq.removeListener) mq.removeListener(update)
    }
  }, [])
  return reduced
}

/**
 * Mantiene montado un elemento durante su transición de salida.
 * Devuelve { mounted, state } con state ∈ 'entering' | 'open' | 'exiting' | 'exited'.
 * Con movimiento reducido o ms <= 0 no retrasa el desmontaje.
 */
export function usePresence(open, ms = 200) {
  const reduced = useReducedMotion()
  const [mounted, setMounted] = useState(!!open)
  const [state, setState] = useState(open ? (reduced ? 'open' : 'entering') : 'exited')

  useEffect(() => {
    if (open) {
      setMounted(true)
      if (reduced || ms <= 0) {
        setState('open')
        return undefined
      }
      setState('entering')
      let raf2 = 0
      const raf1 = requestAnimationFrame(() => {
        raf2 = requestAnimationFrame(() => setState('open'))
      })
      return () => {
        cancelAnimationFrame(raf1)
        cancelAnimationFrame(raf2)
      }
    }
    if (!mounted) {
      setState('exited')
      return undefined
    }
    if (reduced || ms <= 0) {
      setState('exited')
      setMounted(false)
      return undefined
    }
    setState('exiting')
    const id = setTimeout(() => {
      setState('exited')
      setMounted(false)
    }, ms)
    return () => clearTimeout(id)
  }, [open, ms, reduced, mounted])

  return { mounted, state }
}

/**
 * Anima la diferencia entre el valor numérico anterior y el nuevo con requestAnimationFrame.
 * Conserva enteros o decimales según `decimals`. Con movimiento reducido devuelve el valor directo.
 */
export function useCountUp(value, { duration = 420, decimals = 0, animateOnMount = false } = {}) {
  const reduced = useReducedMotion()
  const isNum = typeof value === 'number' && Number.isFinite(value)
  const [display, setDisplay] = useState(isNum ? value : 0)
  const prevRef = useRef(isNum ? (animateOnMount ? 0 : value) : 0)
  const mountedRef = useRef(false)

  useEffect(() => {
    if (!isNum) return undefined
    const target = value
    const startVal = !mountedRef.current && animateOnMount ? 0 : prevRef.current
    mountedRef.current = true
    if (reduced || duration <= 0 || startVal === target || typeof requestAnimationFrame !== 'function') {
      prevRef.current = target
      setDisplay(target)
      return undefined
    }
    let raf = 0
    const t0 = performance.now()
    const factor = 10 ** decimals
    const step = (now) => {
      const p = Math.min(1, (now - t0) / duration)
      const cur = startVal + (target - startVal) * easeOutCubic(p)
      const rounded = decimals > 0 ? Math.round(cur * factor) / factor : Math.round(cur)
      prevRef.current = rounded
      setDisplay(rounded)
      if (p < 1) {
        raf = requestAnimationFrame(step)
      } else {
        prevRef.current = target
        setDisplay(target)
      }
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [value, isNum, duration, decimals, reduced, animateOnMount])

  if (!isNum) return value
  return reduced ? value : display
}

/**
 * Alterna entre 'shake-a' y 'shake-b' cada vez que `active` cambia o se incrementa `nonce`,
 * garantizando que la animación CSS de temblor se reinicie incluso con el mismo mensaje de error.
 */
export function useShake(active, nonce = 0) {
  const reduced = useReducedMotion()
  const [seq, setSeq] = useState(0)
  const prevRef = useRef({ active: null, nonce })
  useEffect(() => {
    const prev = prevRef.current
    if (active && (active !== prev.active || nonce !== prev.nonce)) {
      setSeq((s) => s + 1)
    }
    prevRef.current = { active, nonce }
  }, [active, nonce])
  if (reduced || !active || seq === 0) return ''
  return seq % 2 === 1 ? 'shake-a' : 'shake-b'
}

/** Estado transitorio de éxito (p. ej. morph de spinner a check al guardar). */
export function useFlashSuccess(ms = 900) {
  const reduced = useReducedMotion()
  const [ok, setOk] = useState(false)
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])
  const trigger = () => {
    clearTimeout(timer.current)
    setOk(true)
    timer.current = setTimeout(() => setOk(false), reduced ? 400 : ms)
  }
  return [ok, trigger]
}

/**
 * Ejecuta un cambio de tema con efecto ola circular + desvanecimiento suave desde `origin` ({ x, y } o evento).
 * Usa View Transitions API con máscara radial difuminada cuando existe, un velo radial de respaldo en navegadores
 * sin soporte, y cambio instantáneo cuando `prefers-reduced-motion: reduce` está activo o fuera del navegador.
 */
export function runThemeWave(applyFn, origin) {
  if (typeof document === 'undefined' || typeof window === 'undefined' || getReducedMotion()) {
    applyFn()
    return
  }
  const w = window.innerWidth || 1280
  const h = window.innerHeight || 800
  let x = w - 36
  let y = 28
  if (origin && typeof origin === 'object') {
    if (typeof origin.x === 'number' && typeof origin.y === 'number') {
      x = origin.x
      y = origin.y
    } else if (origin.currentTarget?.getBoundingClientRect) {
      const r = origin.currentTarget.getBoundingClientRect()
      x = origin.clientX || (r.left + r.width / 2)
      y = origin.clientY || (r.top + r.height / 2)
    } else if (typeof origin.clientX === 'number' && typeof origin.clientY === 'number' && (origin.clientX || origin.clientY)) {
      x = origin.clientX
      y = origin.clientY
    }
  }
  const endRadius = Math.hypot(Math.max(x, w - x), Math.max(y, h - y))
  const root = document.documentElement
  root.style.setProperty('--wave-x', `${Math.round(x)}px`)
  root.style.setProperty('--wave-y', `${Math.round(y)}px`)
  root.style.setProperty('--wave-end', `${Math.ceil(endRadius + 180)}px`)

  if (typeof document.startViewTransition === 'function') {
    root.classList.add('theme-wave')
    let vt
    try {
      vt = document.startViewTransition(() => { applyFn() })
    } catch {
      root.classList.remove('theme-wave')
      applyFn()
      return
    }
    Promise.resolve(vt.finished).finally(() => {
      root.classList.remove('theme-wave')
    })
    return
  }

  const veil = document.createElement('div')
  veil.className = 'theme-wave-fallback'
  veil.setAttribute('aria-hidden', 'true')
  document.body.appendChild(veil)
  applyFn()
  setTimeout(() => veil.remove(), 520)
}
