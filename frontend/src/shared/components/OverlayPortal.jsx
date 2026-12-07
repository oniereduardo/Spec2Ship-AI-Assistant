import { useLayoutEffect, useState } from 'react'
import { createPortal } from 'react-dom'

/**
 * Portal para paneles laterales superpuestos (chat, artefactos, inspector, tareas).
 *
 * Los overlays usan `position: fixed`, pero al renderizarse dentro de <main>
 * (que tiene `backdrop-filter` + `overflow: hidden`) su bloque contenedor pasa a
 * ser <main> y no el viewport. Resultado: el fondo solo cubría el área de
 * contenido y dejaba fuera la barra lateral de navegación.
 *
 * Montándolos como hijos directos del shell (.orch) se posicionan contra el
 * viewport y se pintan por encima de <aside class="side">, cubriendo toda la
 * pantalla. Los estilos y las variables CSS del tema siguen disponibles porque
 * el portal vive dentro de .orch.
 */
export default function OverlayPortal({ children }) {
  const [host, setHost] = useState(null)

  useLayoutEffect(() => {
    setHost(document.querySelector('.orch') || document.body)
  }, [])

  if (!host) return null
  return createPortal(children, host)
}
