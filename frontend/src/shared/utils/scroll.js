import { useEffect } from 'react'

// Bloqueo de scroll del contenido de fondo mientras haya un panel lateral o un modal abierto:
// así solo se desplaza el panel y no se pierde de vista el elemento seleccionado.
let locks = 0
export function useScrollLock(active = true) {
  useEffect(() => {
    if (!active) return undefined
    locks += 1
    document.documentElement.classList.add('scroll-lock')
    return () => {
      locks = Math.max(0, locks - 1)
      if (!locks) document.documentElement.classList.remove('scroll-lock')
    }
  }, [active])
}
