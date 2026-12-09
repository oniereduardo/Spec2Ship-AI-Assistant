// S2S-126: ruta de salida de una conexión de GitLab/GitHub (Sistema, Red concreta o Proxy).
// Funciones puras: el formulario, su validación (la misma que la del backend) y el payload de la API.

export const EGRESS_MODES = ['system', 'interface', 'proxy']
export const PROXY_AUTH = ['none', 'basic', 'digest', 'ntlm'] // ntlm: S2S-127 (NTLMv2)

const HOST_RE = /^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$/
const IPV4_RE = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/
const IPV6_RE = /^\[?[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*\]?$/

/** Estado del formulario a partir de `item.egress` de la API (sin configuración = Sistema). */
export function routeForm(egress) {
  const e = egress && EGRESS_MODES.includes(egress.mode) ? egress : { mode: 'system' }
  const p = e.proxy || {}
  return {
    mode: e.mode,
    interface: e.interface || '',
    host: p.host || '',
    port: p.port ? String(p.port) : '',
    auth: PROXY_AUTH.includes(p.auth) ? p.auth : 'none',
    user: p.user || '',
    viaInterface: p.via_interface || '',
  }
}

/** Ruta para la API (PUT/POST /api/integrations). */
export function routePayload(f) {
  if (f.mode === 'interface') return { mode: 'interface', interface: f.interface }
  if (f.mode === 'proxy') {
    return {
      mode: 'proxy',
      proxy: {
        host: f.host.trim(),
        port: Number(f.port),
        auth: f.auth,
        user: f.auth === 'none' ? '' : f.user.trim(),
        via_interface: f.viaInterface || '',
      },
    }
  }
  return { mode: 'system' }
}

export function validHost(host) {
  const h = host.trim()
  if (!h || /:\/\/|\/|@/.test(h)) return false
  return IPV4_RE.test(h) || (h.includes(':') && IPV6_RE.test(h)) || HOST_RE.test(h)
}

/** Errores por campo (mismas claves que el backend: interface, proxy.host, proxy.port…). `L(es, en)`. */
export function validateRoute(f, { password = '', hasPassword = false } = {}, L = (es) => es) {
  const e = {}
  if (f.mode === 'interface' && !f.interface) e.interface = L('Elige una red del equipo', 'Choose a network on this computer')
  if (f.mode !== 'proxy') return e
  if (!validHost(f.host)) {
    e['proxy.host'] = L('Escribe solo el nombre o la IP del proxy, sin http://, ruta ni usuario',
      'Enter only the proxy name or IP, without http://, path or user')
  }
  const port = Number(f.port)
  if (!/^\d+$/.test(String(f.port).trim()) || port < 1 || port > 65535) {
    e['proxy.port'] = L('El puerto del proxy va de 1 a 65535', 'The proxy port must be between 1 and 65535')
  }
  if (f.auth !== 'none') {
    const u = f.user.trim()
    if (!u || (f.auth === 'basic' && u.includes(':'))) {
      e['proxy.user'] = u ? L('Escribe el usuario del proxy (sin «:»)', 'Enter the proxy username (without “:”)')
        : L('Escribe el usuario del proxy', 'Enter the proxy username')
    } else if (f.auth === 'ntlm' && (u.endsWith('\\') || u.startsWith('@') || u.endsWith('@'))) {
      e['proxy.user'] = L('Escribe el usuario como DOMINIO\\usuario o usuario@dominio', 'Write the username as DOMAIN\\user or user@domain')
    }
    if (!password && !hasPassword) e['proxy.password'] = L('Escribe la contraseña del proxy', 'Enter the proxy password')
  }
  return e
}

/** Estado de una red elegida en este equipo: ok · down · noip · missing. */
export function interfaceStatus(id, interfaces) {
  const i = (interfaces || []).find((x) => x.id === id)
  if (!i) return 'missing'
  if (!i.up) return 'down'
  if (!(i.ipv4?.length || i.ipv6?.length)) return 'noip'
  return 'ok'
}

/** Aviso de política: hay una VPN activa y la ruta sale (o llega al proxy) por otra red. */
export function vpnBypass(f, interfaces) {
  const list = interfaces || []
  const vpnUp = list.some((i) => i.kind === 'vpn' && i.up)
  const chosen = f.mode === 'interface' ? f.interface : f.mode === 'proxy' ? f.viaInterface : ''
  if (!vpnUp || !chosen) return false
  const i = list.find((x) => x.id === chosen)
  return !!i && i.kind !== 'vpn'
}

/** Errores 422 por campo de la API (`detail: [{field, msg}]`) → { campo: mensaje }. */
export function apiFieldErrors(detail) {
  if (!Array.isArray(detail)) return {}
  const out = {}
  for (const d of detail) {
    const field = d?.field || (Array.isArray(d?.loc) && d.loc[1] === 'egress' ? d.loc.slice(2).join('.') : '')
    if (field && d.msg) out[field] = d.msg
  }
  return out
}

/** Texto corto de la ruta guardada, para la lista de conexiones y el resultado de la prueba. */
export function routeSummary(egress, L = (es) => es) {
  const f = routeForm(egress)
  if (f.mode === 'interface') return L(`Red ${f.interface}`, `Network ${f.interface}`)
  if (f.mode === 'proxy') {
    const via = f.viaInterface ? L(` por la red ${f.viaInterface}`, ` through network ${f.viaInterface}`) : ''
    return L(`Proxy ${f.host}:${f.port}${via}`, `Proxy ${f.host}:${f.port}${via}`)
  }
  return L('Sistema', 'System')
}

export const INTERFACE_KIND = {
  wifi: ['Wi-Fi', 'Wi-Fi'],
  ethernet: ['Ethernet', 'Ethernet'],
  vpn: ['VPN', 'VPN'],
  other: ['Otra', 'Other'],
}
