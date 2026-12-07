# Marca · Spec2Ship Project Assistant

Marca v2. Los agentes de IA son los que llevan cada *spec* hasta dejarla lista, así que el isotipo es un agente: un robot en el centro de una red neuronal. Sus conexiones salen como sinapsis hacia otros nodos, igual que en la vista de red de la app. El «2» del nombre lleva el color de acento porque marca el paso de la spec al envío.

| Archivo | Uso |
| --- | --- |
| `spec2ship-isotipo.svg` | Isotipo completo (desde 24 px) |
| `spec2ship-isotipo-small.svg` | Versión simple, solo cabeza y antena (20 px o menos; es el favicon del panel) |
| `spec2ship-isotipo-mono.svg` | Una tinta (`currentColor`): grabados, sellos o fondos donde el degradado no se ve bien (los ojos se recortan, no se pintan) |
| `spec2ship-logo-dark.svg` | Logotipo sobre fondo oscuro |
| `spec2ship-logo-light.svg` | Logotipo sobre fondo claro |
| `spec2ship-isotipo-512.png` | Icono de aplicación |
| `favicon-32.png` | Pestaña del navegador (versión simple) |

En los SVG del logotipo el texto está convertido a trazos (Inter), así que no dependen de fuentes instaladas.

## Reglas
- **Tipografía:** «Spec2Ship» en Inter SemiBold, −1,5 %; «Project Assistant» en Inter Medium, +2 %.
- **Isotipo:** esquinas r = 8/32. Desde 24 px se usa el completo; por debajo de 20 px las sinapsis se funden, así que el favicon y los iconos diminutos usan la versión simple. Logotipo: mínimo 120 px de ancho.
- **Espacio libre:** alrededor del logotipo, al menos un tercio de la altura del isotipo. Sin sombras, sin contornos y sin cambiar los colores del degradado.
- **En la interfaz** el «2» usa el acento del tema (`--acc`), así cambia solo entre oscuro y claro (`frontend/src/components/Brand.jsx`).

## Color
| | Hex |
| --- | --- |
| Degradado · inicio | `#9393F8` |
| Degradado · fin | `#5656D3` |
| «2» sobre oscuro | `#8F8FF6` |
| «2» sobre claro | `#5B5BD6` |
| Texto sobre oscuro | `#E6E8EC` |
| Texto sobre claro | `#14171C` |
