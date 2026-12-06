import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '@/core/api'
import { useData, useLive, useToast } from '@/core/live'
import { useT } from '@/core/i18n'
import Icon from '@/shared/components/Icons'
import { Btn } from '@/shared/components/Form'
import {
  ECOSYSTEM_EDGES,
  EDGE_COLORS,
  NODE_KINDS,
  directionBadge,
  nodeKindLabel,
  nodeKindOf,
} from '@/features/memory-graph/utils/kinds'

const LINK_PARTICLE_COLORS = {
  EXPOSES: '#2FB67C',
  CONSUMES: '#F59E0B',
  IMPLEMENTS: '#7C7CF0',
  GOVERNED_BY: '#F472B6',
  DEPENDS_ON: '#38BDF8',
  cross_project_link: '#38BDF8',
  depends_on: '#64748B',
  triggers: '#A78BFA',
  belongs_to: '#475569',
}

const DEFAULT_KINDS = {
  project: true,
  use_case: true,
  contract: true,
  event: true,
  package: true,
  business_rule: true,
  capability: true,
}

function linkEndId(end) {
  return typeof end === 'object' && end !== null ? end.id : end
}

function hexToRgb(hex) {
  const h = (hex || '#38BDF8').replace('#', '')
  const n = parseInt(h.length === 3 ? h.split('').map((c) => c + c).join('') : h, 16)
  return `${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}`
}

function linkSeed(id) {
  if (typeof id === 'number') return (id * 0.6180339887) % 1
  let h = 0
  const s = String(id || '')
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) | 0
  return (Math.abs(h) * 0.6180339887) % 1
}

function drawRoundedRect(ctx, x, y, w, h, r) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.lineTo(x + w - r, y)
  ctx.quadraticCurveTo(x + w, y, x + w, y + r)
  ctx.lineTo(x + w, y + h - r)
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h)
  ctx.lineTo(x + r, y + h)
  ctx.quadraticCurveTo(x, y + h, x, y + h - r)
  ctx.lineTo(x, y + r)
  ctx.quadraticCurveTo(x, y, x + r, y)
  ctx.closePath()
}

export function EnterpriseMemoryGraph({
  project,
  projects,
  initialSelected,
  onSwitchMode,
  onOpenContext,
  onEditNode,
  onConnectNode,
  onGoTask,
}) {
  const { en, L } = useT()
  const toast = useToast()
  const { subscribe } = useLive()

  const topoPath = project && project !== 'all'
    ? `/api/memory-graph/topology?project_id=${encodeURIComponent(project)}`
    : '/api/memory-graph/topology'
  const { data: topo, reload } = useData(topoPath, ['graph'])

  const [ForceGraph2D, setForceGraph2D] = useState(null)
  const d3Ref = useRef(null)
  const fgRef = useRef(null)
  const boxRef = useRef(null)
  const [dims, setDims] = useState({ w: 1200, h: 760 })

  const [kindF, setKindF] = useState(DEFAULT_KINDS)
  const [search, setSearch] = useState('')
  const [hoverId, setHoverId] = useState(null)
  const [selectedId, setSelectedId] = useState(initialSelected || null)
  const [rightOpen, setRightOpen] = useState(true)
  const rightOpenRef = useRef(rightOpen)
  rightOpenRef.current = rightOpen
  const [syncing, setSyncing] = useState(false)
  const [ingesting, setIngesting] = useState(false)
  const [activeTraffic, setActiveTraffic] = useState(() => new Map())

  // Carga perezosa client-only de react-force-graph-2d + d3-force (segura para SSR y bundle < 500 KB).
  useEffect(() => {
    if (typeof window === 'undefined') return undefined
    let alive = true
    Promise.all([import('react-force-graph-2d'), import('d3-force')]).then(([fgMod, d3Mod]) => {
      if (!alive) return
      d3Ref.current = d3Mod
      setForceGraph2D(() => fgMod.default || fgMod)
    }).catch(() => { /* */ })
    return () => { alive = false }
  }, [])

  // ResizeObserver para ajustar el Canvas al contenedor.
  useEffect(() => {
    const el = boxRef.current
    if (!el || typeof ResizeObserver === 'undefined') return undefined
    const measure = () => setDims({ w: Math.max(320, el.clientWidth), h: Math.max(320, el.clientHeight) })
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  useEffect(() => {
    if (initialSelected) setSelectedId(initialSelected)
  }, [initialSelected])

  // Escucha eventos SSE en tiempo real para disparar ráfagas de partículas (`activeTraffic`).
  useEffect(() => {
    const unsub = subscribe((msg) => {
      if (!msg?.event) return
      const ev = msg.event
      if (!ev.startsWith('graph.') && !ev.startsWith('task.')) return
      const payload = msg.payload || {}
      const targetNode = payload.node_id || (payload.project_id ? `project:${payload.project_id}` : null)
      const targetKey = payload.canonical_key
      const links = topo?.links ?? []
      const matched = new Set()
      links.forEach((lk) => {
        const s = linkEndId(lk.source)
        const t = linkEndId(lk.target)
        if (
          (targetNode && (s === targetNode || t === targetNode)) ||
          (targetKey && (s.includes(targetKey) || t.includes(targetKey))) ||
          ev === 'graph.synced' || ev === 'graph.updated'
        ) {
          matched.add(lk.id)
        }
      })
      if (!matched.size) return
      const exp = Date.now() + 4500
      setActiveTraffic((prev) => {
        const next = new Map(prev)
        matched.forEach((id) => next.set(id, exp))
        return next
      })
    })
    return unsub
  }, [subscribe, topo?.links])

  // Limpia ráfagas de tráfico expiradas.
  useEffect(() => {
    if (!activeTraffic.size) return undefined
    const t = setInterval(() => {
      const now = Date.now()
      setActiveTraffic((prev) => {
        let changed = false
        const next = new Map()
        prev.forEach((exp, k) => {
          if (exp > now) next.set(k, exp)
          else changed = true
        })
        return changed ? next : prev
      })
    }, 1000)
    return () => clearInterval(t)
  }, [activeTraffic.size])

  // Filtrado de nodos y enlaces.
  const graphData = useMemo(() => {
    const rawNodes = topo?.nodes ?? []
    const rawLinks = topo?.links ?? []
    const visibleNodes = rawNodes
      .filter((n) => kindF[nodeKindOf(n)] !== false)
      .map((n) => ({ ...n }))
    const idSet = new Set(visibleNodes.map((n) => n.id))
    const visibleLinks = rawLinks
      .filter((lk) => idSet.has(linkEndId(lk.source)) && idSet.has(linkEndId(lk.target)))
      .map((lk) => ({ ...lk, source: linkEndId(lk.source), target: linkEndId(lk.target) }))
    return { nodes: visibleNodes, links: visibleLinks }
  }, [topo, kindF])

  const nodeById = useMemo(
    () => Object.fromEntries(graphData.nodes.map((n) => [n.id, n])),
    [graphData.nodes],
  )

  // Índice de adyacencia (1er y 2do grado) para modo foco y análisis de impacto.
  const adjacency = useMemo(() => {
    const map = new Map()
    graphData.links.forEach((lk) => {
      const s = linkEndId(lk.source)
      const t = linkEndId(lk.target)
      if (!map.has(s)) map.set(s, [])
      if (!map.has(t)) map.set(t, [])
      map.get(s).push({ neighbor: t, link: lk, dir: 'out' })
      map.get(t).push({ neighbor: s, link: lk, dir: 'in' })
    })
    return map
  }, [graphData.links])

  const focusNodeId = hoverId || selectedId
  const focusSets = useMemo(() => {
    if (!focusNodeId || !nodeById[focusNodeId]) return null
    const d1 = new Set([focusNodeId])
    const d2 = new Set()
    const links1 = new Set()
    const links2 = new Set()
    ;(adjacency.get(focusNodeId) || []).forEach(({ neighbor, link }) => {
      d1.add(neighbor)
      links1.add(link.id)
    })
    d1.forEach((nid) => {
      if (nid === focusNodeId) return
      ;(adjacency.get(nid) || []).forEach(({ neighbor, link }) => {
        if (!d1.has(neighbor)) d2.add(neighbor)
        if (!links1.has(link.id)) links2.add(link.id)
      })
    })
    return { d1, d2, links1, links2 }
  }, [focusNodeId, nodeById, adjacency])

  // Configura fuerzas d3-force con movimiento flotante suave y orgánico.
  useEffect(() => {
    const fg = fgRef.current
    const d3 = d3Ref.current
    if (!fg || !d3) return undefined
    try {
      fg.d3Force('charge', d3.forceManyBody().strength((n) => (n.node_kind === 'project' ? -360 : -110)).distanceMax(520))
      const linkForce = fg.d3Force('link')
      if (linkForce) {
        linkForce.distance((lk) => (lk.type === 'belongs_to' ? 56 : lk.type === 'cross_project_link' ? 140 : 88))
      }
      fg.d3Force('collide', d3.forceCollide((n) => (n.node_kind === 'project' ? 28 : 11)))
      fg.d3ReheatSimulation()
    } catch { /* */ }
    // Pulso orgánico suave para mantener flotación viva sin congelar el grafo.
    const floatTimer = setInterval(() => {
      try {
        if (fgRef.current && typeof fgRef.current.d3ReheatSimulation === 'function') {
          const sim = fgRef.current
          if (sim.d3Force('charge')) {
            // Micro-recalentamiento no intrusivo
            sim.d3Force('charge').strength((n) => (n.node_kind === 'project' ? -355 - Math.sin(Date.now() / 3000) * 12 : -110))
          }
        }
      } catch { /* */ }
    }, 6000)
    return () => clearInterval(floatTimer)
  }, [ForceGraph2D, graphData.nodes.length])

  const flyToNode = useCallback((node) => {
    if (!node) return
    const liveNode = nodeById[node.id] || node
    setSelectedId(liveNode.id)
    const fg = fgRef.current
    if (!fg || typeof liveNode.x !== 'number' || typeof liveNode.y !== 'number') return
    const targetZoom = liveNode.node_kind === 'project' ? 2.6 : 4.0
    // Compensa el panel derecho (328px) para centrar el nodo en el área libre visible.
    const offsetX = rightOpenRef.current ? 155 / targetZoom : 0
    fg.centerAt(liveNode.x + offsetX, liveNode.y, 820)
    fg.zoom(targetZoom, 820)
  }, [nodeById])

  const resetCamera = useCallback(() => {
    setSelectedId(null)
    setHoverId(null)
    if (fgRef.current) fgRef.current.zoomToFit(550, 64)
  }, [])

  const searchMatches = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return []
    return graphData.nodes
      .filter((n) => n.label.toLowerCase().includes(q) || (n.canonical_key || '').toLowerCase().includes(q))
      .slice(0, 8)
  }, [search, graphData.nodes])

  const nodeColorOf = useCallback((node) => {
    const kind = nodeKindOf(node)
    if (kind === 'project') return node.project_color || '#7C7CF0'
    if (kind === 'use_case') return node.project_color || '#2FB67C'
    if (kind === 'contract') {
      if (node.direction === 'exposes') return '#2FB67C'
      if (node.direction === 'consumes') return '#F59E0B'
      return '#38BDF8'
    }
    return (NODE_KINDS[kind] || NODE_KINDS.use_case).color
  }, [])

  // Renderizado Canvas HTML5 de nodos con glow neón y etiquetas pill oscuras.
  const drawNode = useCallback((node, ctx, globalScale) => {
    if (typeof node.x !== 'number' || typeof node.y !== 'number') return
    const kind = nodeKindOf(node)
    const isProj = kind === 'project'
    const isSel = selectedId === node.id
    const isHov = hoverId === node.id
    const inD1 = focusSets ? focusSets.d1.has(node.id) : true
    const inD2 = focusSets ? focusSets.d2.has(node.id) : false
    const alpha = !focusSets ? 1 : inD1 ? 1 : inD2 ? 0.58 : 0.14

    const color = nodeColorOf(node)
    const r = isProj ? 13 : kind === 'contract' ? (node.degree >= 2 ? 6.5 : 4.2) : 5.2

    ctx.save()
    ctx.globalAlpha = alpha

    // Halo neón
    ctx.shadowColor = color
    ctx.shadowBlur = isSel || isHov ? 26 : isProj ? 18 : 10

    if (isProj) {
      // Anillo exterior pulsante
      ctx.beginPath()
      ctx.arc(node.x, node.y, r + 4.5, 0, Math.PI * 2)
      ctx.strokeStyle = `${color}66`
      ctx.lineWidth = 1.4 / Math.max(0.6, globalScale * 0.7)
      ctx.stroke()
    }

    if (isSel) {
      // Onda luminosa expandiéndose alrededor del nodo seleccionado
      const pulse = (performance.now() % 1800) / 1800
      ctx.save()
      ctx.shadowBlur = 0
      ctx.beginPath()
      ctx.arc(node.x, node.y, r + 3 + pulse * 14, 0, Math.PI * 2)
      ctx.strokeStyle = `rgba(${hexToRgb(color)}, ${(1 - pulse) * 0.75})`
      ctx.lineWidth = 1.5 / Math.max(0.7, globalScale * 0.6)
      ctx.stroke()
      ctx.restore()
    }

    // Núcleo del nodo
    ctx.beginPath()
    ctx.arc(node.x, node.y, isSel || isHov ? r * 1.2 : r, 0, Math.PI * 2)
    ctx.fillStyle = isProj ? color : '#0d111a'
    ctx.fill()
    ctx.lineWidth = isProj ? 2 : 2.1
    ctx.strokeStyle = isSel ? '#FFFFFF' : color
    ctx.stroke()

    // Indicador de breaking changes (punto rojo)
    if (node.breaking_count > 0) {
      ctx.shadowBlur = 8
      ctx.shadowColor = '#F05252'
      ctx.beginPath()
      ctx.arc(node.x + r, node.y - r, 3, 0, Math.PI * 2)
      ctx.fillStyle = '#F05252'
      ctx.fill()
    }

    // Etiqueta pill oscura legible al hacer zoom o enfocar
    const showLabel = isProj || isSel || isHov || (focusSets && inD1 && globalScale >= 0.9) || globalScale >= 1.65
    if (showLabel) {
      ctx.shadowBlur = 0
      const fontSize = Math.max(9, Math.min(13, (isProj ? 12 : 10) / Math.pow(globalScale, 0.35)))
      ctx.font = `${isProj || isSel ? '600 ' : '500 '}${fontSize}px ui-monospace, SFMono-Regular, Menlo, monospace`
      const text = node.label.length > 34 ? `${node.label.slice(0, 32)}…` : node.label
      const tw = ctx.measureText(text).width
      const padX = 6
      const padY = 3
      const pw = tw + padX * 2
      const ph = fontSize + padY * 2
      const px = node.x - pw / 2
      const py = node.y + r + 5

      drawRoundedRect(ctx, px, py, pw, ph, ph / 2)
      ctx.fillStyle = isSel || isHov ? 'rgba(15, 20, 32, 0.96)' : 'rgba(9, 11, 16, 0.86)'
      ctx.fill()
      ctx.lineWidth = isSel || isHov ? 1.2 : 0.8
      ctx.strokeStyle = isSel || isHov ? color : 'rgba(148, 163, 184, 0.25)'
      ctx.stroke()

      ctx.fillStyle = isSel || isHov ? '#F8FAFC' : '#E2E8F0'
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      ctx.fillText(text, node.x, py + ph / 2)
    }

    ctx.restore()
  }, [selectedId, hoverId, focusSets, nodeColorOf])

  // Renderizado Canvas HTML5 de conexiones con haces de luz viajando a través de la fibra.
  const drawLink = useCallback((link, ctx, globalScale) => {
    const src = link.source
    const tgt = link.target
    if (!src || !tgt || typeof src.x !== 'number' || typeof tgt.x !== 'number') return
    const dx = tgt.x - src.x
    const dy = tgt.y - src.y
    const dist = Math.hypot(dx, dy)
    if (dist < 1) return

    const isBurst = activeTraffic.has(link.id)
    const isD1 = !focusSets || focusSets.links1.has(link.id)
    const isD2 = focusSets ? focusSets.links2.has(link.id) : false
    const isEco = ECOSYSTEM_EDGES.has(link.type)
    const baseHex = isBurst ? '#38BDF8' : (LINK_PARTICLE_COLORS[link.type] || '#64748B')
    const rgb = hexToRgb(baseHex)

    const baseAlpha = isBurst
      ? 0.55
      : !focusSets
        ? (isEco ? 0.24 : 0.14)
        : isD1
          ? 0.45
          : isD2
            ? 0.2
            : 0.045

    const scaleDamp = Math.pow(Math.max(0.5, globalScale), 0.35)
    const baseWidth = (isBurst ? 1.8 : isD1 && focusSets ? 1.35 : isEco ? 1.0 : 0.65) / scaleDamp

    ctx.save()
    // 1. Trazo base de la conexión
    ctx.beginPath()
    ctx.moveTo(src.x, src.y)
    ctx.lineTo(tgt.x, tgt.y)
    ctx.strokeStyle = `rgba(${rgb}, ${baseAlpha})`
    ctx.lineWidth = baseWidth
    ctx.stroke()

    // 2. Haz de luz continuo (estela luminosa) viajando a lo largo de la conexión
    const shouldAnimate = isBurst || (focusSets ? isD1 : isEco)
    if (shouldAnimate) {
      const now = performance.now()
      const seed = linkSeed(link.id)
      const speed = isBurst ? 0.00135 : (focusSets && isD1 ? 0.00062 : 0.00038)
      const tailLen = isBurst ? 0.36 : 0.26
      const waves = isBurst ? 2 : 1
      ctx.lineCap = 'round'

      for (let w = 0; w < waves; w += 1) {
        const cycle = (now * speed + seed + w * 0.5) % (1 + tailLen)
        const t0 = Math.max(0, cycle - tailLen)
        const t1 = Math.min(1, cycle)
        if (t1 - t0 < 0.01) continue

        const sx = src.x + dx * t0
        const sy = src.y + dy * t0
        const ex = src.x + dx * t1
        const ey = src.y + dy * t1

        // Capa exterior (glow difuso de luz sobre la fibra)
        const glowGrad = ctx.createLinearGradient(sx, sy, ex, ey)
        glowGrad.addColorStop(0, `rgba(${rgb}, 0)`)
        glowGrad.addColorStop(0.65, `rgba(${rgb}, ${isBurst ? 0.48 : 0.3})`)
        glowGrad.addColorStop(1, `rgba(255, 255, 255, ${isBurst ? 0.65 : 0.4})`)
        ctx.beginPath()
        ctx.moveTo(sx, sy)
        ctx.lineTo(ex, ey)
        ctx.strokeStyle = glowGrad
        ctx.lineWidth = (isBurst ? 5.6 : 3.8) / scaleDamp
        ctx.stroke()

        // Núcleo brillante del haz de luz
        const coreGrad = ctx.createLinearGradient(sx, sy, ex, ey)
        coreGrad.addColorStop(0, `rgba(${rgb}, 0)`)
        coreGrad.addColorStop(0.55, `rgba(${rgb}, 0.85)`)
        coreGrad.addColorStop(0.9, `rgba(255, 255, 255, 0.95)`)
        coreGrad.addColorStop(1, '#FFFFFF')
        ctx.beginPath()
        ctx.moveTo(sx, sy)
        ctx.lineTo(ex, ey)
        ctx.strokeStyle = coreGrad
        ctx.lineWidth = (isBurst ? 2.2 : 1.5) / scaleDamp
        ctx.stroke()
      }
    }

    ctx.restore()
  }, [activeTraffic, focusSets])

  const selectedNode = selectedId ? nodeById[selectedId] : null

  // Análisis de impacto aguas arriba / aguas abajo para el nodo seleccionado.
  const impactAnalysis = useMemo(() => {
    if (!selectedNode) return { upstream: [], downstream: [], related: [] }
    const neighbors = adjacency.get(selectedNode.id) || []
    const upstream = []
    const downstream = []
    const related = []
    neighbors.forEach(({ neighbor, link, dir }) => {
      const n = nodeById[neighbor]
      if (!n) return
      const item = { node: n, link }
      if (link.type === 'EXPOSES') {
        if (dir === 'in') upstream.push(item) // Proyecto expone este contrato
        else downstream.push(item)            // Este proyecto expone este contrato
      } else if (link.type === 'CONSUMES') {
        if (dir === 'in') downstream.push(item) // Proyecto consumidor impactado si cambia este contrato
        else upstream.push(item)                // Contrato consumido por este proyecto
      } else if (ECOSYSTEM_EDGES.has(link.type)) {
        if (dir === 'in') upstream.push(item)
        else downstream.push(item)
      } else {
        related.push(item)
      }
    })
    return { upstream, downstream, related }
  }, [selectedNode, adjacency, nodeById])

  const doSync = async () => {
    setSyncing(true)
    try {
      const r = await api.post('/api/graph/sync', {})
      const total = Object.values(r.synced).reduce((n, x) => n + x.features, 0)
      toast(L('Grafo sincronizado', 'Graph synced'), `${total} ${L('módulos', 'modules')}`)
      reload()
    } catch (e) { toast(L('Error al sincronizar', 'Sync failed'), e.message, true) } finally { setSyncing(false) }
  }

  const doIngest = async () => {
    setIngesting(true)
    try {
      const targets = project && project !== 'all' ? projects.filter((p) => p.id === project) : projects
      let detected = 0
      let cross = 0
      for (const p of targets) {
        try {
          const r = await api.post('/api/graph/ingest', { project_id: p.id, scan_repo: true })
          detected += r.contracts_detected ?? 0
          cross += r.cross_project_resolved ?? 0
        } catch { /* */ }
      }
      toast(
        L('Ingesta políglota completada', 'Polyglot ingest complete'),
        L(`${detected} contratos · ${cross} enlaces cross-project`, `${detected} contracts · ${cross} cross-project links`),
      )
      reload()
    } catch (e) { toast(L('Error al ingestar', 'Ingest failed'), e.message, true) } finally { setIngesting(false) }
  }

  const metrics = topo?.metrics ?? { total_projects: 0, total_nodes: 0, total_links: 0, density: 0, by_kind: {}, top_clusters: [] }

  return (
    <section
      ref={boxRef}
      className="fill-view"
      style={{
        position: 'relative',
        minHeight: 0,
        overflow: 'hidden',
        background: 'radial-gradient(circle at 50% 45%, #111625 0%, #090b10 72%)',
      }}
    >
      {/* Lienzo Canvas HTML5 de alto rendimiento */}
      {ForceGraph2D ? (
        <ForceGraph2D
          ref={fgRef}
          width={dims.w}
          height={dims.h}
          graphData={graphData}
          backgroundColor="rgba(0,0,0,0)"
          autoPauseRedraw={false}
          d3AlphaDecay={0.008}
          d3VelocityDecay={0.28}
          cooldownTicks={Infinity}
          nodeId="id"
          nodeVal={(n) => n.val || 6}
          nodeCanvasObject={drawNode}
          nodePointerAreaPaint={(node, color, ctx) => {
            const r = node.node_kind === 'project' ? 18 : 9
            ctx.fillStyle = color
            ctx.beginPath()
            ctx.arc(node.x, node.y, r, 0, Math.PI * 2)
            ctx.fill()
          }}
          onNodeHover={(node) => setHoverId(node ? node.id : null)}
          onNodeClick={(node) => flyToNode(node)}
          onBackgroundClick={() => setSelectedId(null)}
          linkCanvasObjectMode={() => 'replace'}
          linkCanvasObject={drawLink}
          linkDirectionalParticles={0}
        />
      ) : (
        <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', color: 'rgba(148,163,184,0.75)', fontSize: 13 }}>
          {L('Inicializando red neuronal del ecosistema…', 'Initializing ecosystem neural graph…')}
        </div>
      )}

      {/* Barra superior flotante: búsqueda, filtros por tipo, cámara y acciones */}
      <div
        data-panel
        style={{
          position: 'absolute',
          left: 14,
          top: 14,
          right: rightOpen ? 356 : 14,
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          gap: 8,
          padding: '8px 10px',
          borderRadius: 11,
          background: 'rgba(13, 17, 26, 0.78)',
          backdropFilter: 'blur(12px)',
          WebkitBackdropFilter: 'blur(12px)',
          border: '1px solid rgba(148, 163, 184, 0.16)',
          boxShadow: '0 10px 30px rgba(0,0,0,0.4)',
          zIndex: 4,
        }}
      >
        {/* Búsqueda rápida */}
        <div style={{ position: 'relative', minWidth: 190, flex: '1 1 200px', maxWidth: 280 }}>
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={L('Buscar nodo o canonical_key…', 'Search node or canonical_key…')}
            aria-label={L('Buscar nodo o URI canónica', 'Search node or canonical URI')}
            style={{
              width: '100%',
              padding: '5px 10px',
              borderRadius: 7,
              border: '1px solid rgba(148, 163, 184, 0.22)',
              background: 'rgba(9, 11, 16, 0.85)',
              color: '#F8FAFC',
              fontSize: 12,
              outline: 'none',
            }}
          />
          {searchMatches.length > 0 && (
            <div style={{
              position: 'absolute', left: 0, right: 0, top: 'calc(100% + 4px)',
              background: 'rgba(13, 17, 26, 0.96)', border: '1px solid rgba(148, 163, 184, 0.24)',
              borderRadius: 8, overflow: 'hidden', boxShadow: '0 12px 32px rgba(0,0,0,0.55)', zIndex: 10,
            }}>
              {searchMatches.map((m) => {
                const km = NODE_KINDS[nodeKindOf(m)] || NODE_KINDS.use_case
                return (
                  <button
                    key={m.id}
                    type="button"
                    className="hv"
                    onClick={() => { flyToNode(m); setSearch('') }}
                    style={{ width: '100%', display: 'flex', alignItems: 'center', gap: 8, padding: '6px 9px', textAlign: 'left', fontSize: 12, color: '#E2E8F0' }}
                  >
                    <span className="mono" style={{ fontSize: 9.5, padding: '1px 4px', borderRadius: 3, background: `${km.color}25`, color: km.color }}>{km.short}</span>
                    <span className="trunc" style={{ flex: 1 }}>{m.label}</span>
                  </button>
                )
              })}
            </div>
          )}
        </div>

        {/* Filtros por node_kind */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexWrap: 'wrap' }}>
          {['project', 'contract', 'event', 'package', 'use_case'].map((k) => {
            const km = NODE_KINDS[k]
            const cnt = metrics.by_kind?.[k] ?? 0
            return (
              <button
                key={k}
                type="button"
                onClick={() => setKindF((s) => ({ ...s, [k]: !s[k] }))}
                aria-pressed={kindF[k]}
                style={{
                  display: 'inline-flex', alignItems: 'center', gap: 5,
                  padding: '3px 8px', borderRadius: 999, fontSize: 11,
                  border: `1px solid ${kindF[k] ? `${km.color}66` : 'rgba(148,163,184,0.18)'}`,
                  background: kindF[k] ? `${km.color}18` : 'rgba(9,11,16,0.5)',
                  color: kindF[k] ? '#F8FAFC' : 'rgba(148,163,184,0.55)',
                }}
              >
                <span style={{ width: 6, height: 6, borderRadius: '50%', background: km.color, boxShadow: kindF[k] ? `0 0 6px ${km.color}` : 'none' }} />
                {nodeKindLabel(k, en, true)}
                <span className="mono" style={{ fontSize: 10, opacity: 0.75 }}>{cnt}</span>
              </button>
            )
          })}
        </div>

        {/* Acciones rápidas */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 5, marginLeft: 'auto' }}>
          <button type="button" className="hv" onClick={resetCamera} title={L('Restablecer cámara', 'Reset camera')} aria-label={L('Restablecer cámara', 'Reset camera')}
            style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '5px 8px', borderRadius: 7, border: '1px solid rgba(148,163,184,0.2)', color: '#E2E8F0', fontSize: 11.5 }}>
            <Icon name="fit" size={13} stroke={2} />{L('Reset', 'Reset')}
          </button>
          <Btn type="button" onClick={doIngest} loading={ingesting} style={{ padding: '5px 9px', fontSize: 11.5, background: 'rgba(56,189,248,0.14)', border: '1px solid rgba(56,189,248,0.35)', color: '#E0F2FE' }}>
            <Icon name="plug" size={12} stroke={2} />{L('Ingestar', 'Ingest')}
          </Btn>
          <Btn type="button" onClick={doSync} loading={syncing} style={{ padding: '5px 9px', fontSize: 11.5, background: 'rgba(124,124,240,0.14)', border: '1px solid rgba(124,124,240,0.35)', color: '#E0E7FF' }}>
            <Icon name="refresh" size={12} stroke={2} />{L('Sync', 'Sync')}
          </Btn>
          <button type="button" className="hv" onClick={() => onOpenContext?.(selectedNode?.project_id || project)}
            style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '5px 9px', borderRadius: 7, border: '1px solid rgba(124,124,240,0.45)', background: 'rgba(124,124,240,0.14)', color: '#C7D2FE', fontSize: 11.5 }}>
            <Icon name="spark" size={12} stroke={2} />{L('Contexto IA', 'AI Context')}
          </button>
          {onSwitchMode && (
            <button type="button" className="hv" onClick={onSwitchMode} title={L('Cambiar a vista estructurada', 'Switch to structured view')}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '5px 8px', borderRadius: 7, border: '1px solid rgba(148,163,184,0.2)', color: '#94A3B8', fontSize: 11.5 }}>
              <Icon name="board" size={12} stroke={2} />{L('Vista radial', 'Radial view')}
            </button>
          )}
          {!rightOpen && (
            <button type="button" className="hv" onClick={() => setRightOpen(true)} aria-label={L('Mostrar panel de analítica', 'Show analytics panel')}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '5px 9px', borderRadius: 7, border: '1px solid rgba(148,163,184,0.25)', color: '#F8FAFC', fontSize: 11.5 }}>
              <Icon name="network" size={12} stroke={2} />{L('Analítica', 'Analytics')}
            </button>
          )}
        </div>
      </div>

      {/* Leyenda inferior izquierda */}
      <div style={{
        position: 'absolute', left: 14, bottom: 14, display: 'flex', alignItems: 'center', gap: 12,
        padding: '6px 11px', borderRadius: 9, background: 'rgba(13, 17, 26, 0.75)', backdropFilter: 'blur(10px)',
        border: '1px solid rgba(148, 163, 184, 0.14)', fontSize: 11, color: '#94A3B8', pointerEvents: 'none',
      }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}><span style={{ width: 8, height: 8, borderRadius: '50%', background: '#2FB67C', boxShadow: '0 0 6px #2FB67C' }} />EXPOSES</span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}><span style={{ width: 8, height: 8, borderRadius: '50%', background: '#F59E0B', boxShadow: '0 0 6px #F59E0B' }} />CONSUMES</span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}><span style={{ width: 8, height: 8, borderRadius: '50%', background: '#38BDF8', boxShadow: '0 0 6px #38BDF8' }} />{L('Flujo en vivo', 'Live traffic')}</span>
      </div>

      {/* Panel flotante derecho translúcido: Analítica e Impacto */}
      {rightOpen && (
        <aside
          data-panel
          style={{
            position: 'absolute',
            top: 14,
            right: 14,
            bottom: 14,
            width: 328,
            display: 'flex',
            flexDirection: 'column',
            borderRadius: 12,
            background: 'rgba(13, 17, 26, 0.78)',
            backdropFilter: 'blur(14px)',
            WebkitBackdropFilter: 'blur(14px)',
            border: '1px solid rgba(148, 163, 184, 0.18)',
            boxShadow: '0 14px 40px rgba(0,0,0,0.48)',
            color: '#F8FAFC',
            overflow: 'hidden',
            zIndex: 5,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px 14px', borderBottom: '1px solid rgba(148,163,184,0.14)' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
              <span className="mono" style={{ fontSize: 10, letterSpacing: '.08em', textTransform: 'uppercase', color: '#38BDF8' }}>
                {selectedNode ? L('Análisis de impacto', 'Impact analysis') : L('Red neuronal del ecosistema', 'Ecosystem neural graph')}
              </span>
              <span style={{ fontSize: 14, fontWeight: 600 }}>
                {selectedNode ? selectedNode.label : L('Métricas globales', 'Global metrics')}
              </span>
            </div>
            <div style={{ display: 'flex', gap: 4 }}>
              {selectedNode && (
                <button type="button" className="hv" onClick={() => setSelectedId(null)} title={L('Volver a métricas globales', 'Back to global metrics')}
                  style={{ width: 26, height: 26, borderRadius: 6, display: 'grid', placeItems: 'center', color: '#94A3B8' }}>
                  <Icon name="fit" size={13} stroke={2} />
                </button>
              )}
              <button type="button" className="hv" onClick={() => setRightOpen(false)} aria-label={L('Ocultar panel de analítica', 'Hide analytics panel')}
                style={{ width: 26, height: 26, borderRadius: 6, display: 'grid', placeItems: 'center', color: '#94A3B8' }}>
                <Icon name="close" size={13} stroke={2} />
              </button>
            </div>
          </div>

          <div style={{ flex: 1, overflowY: 'auto', padding: 14, display: 'flex', flexDirection: 'column', gap: 14 }}>
            {!selectedNode ? (
              <>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 8 }}>
                  {[
                    [metrics.total_projects, L('Proyectos', 'Projects'), '#7C7CF0'],
                    [metrics.total_nodes, L('Nodos totales', 'Total nodes'), '#38BDF8'],
                    [metrics.total_links, L('Conexiones', 'Connections'), '#2FB67C'],
                    [`${(metrics.density * 100).toFixed(2)}%`, L('Densidad', 'Density'), '#F59E0B'],
                  ].map(([val, lbl, col]) => (
                    <div key={lbl} style={{ padding: '9px 10px', borderRadius: 9, background: 'rgba(9,11,16,0.65)', border: '1px solid rgba(148,163,184,0.14)' }}>
                      <div className="mono" style={{ fontSize: 18, fontWeight: 700, color: col }}>{val}</div>
                      <div style={{ fontSize: 11, color: '#94A3B8', marginTop: 2 }}>{lbl}</div>
                    </div>
                  ))}
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <span className="mono" style={{ fontSize: 10, letterSpacing: '.06em', textTransform: 'uppercase', color: '#94A3B8' }}>
                    {L('Clústeres principales', 'Top clusters')}
                  </span>
                  {(metrics.top_clusters ?? []).map((cl) => (
                    <button
                      key={cl.project_id}
                      type="button"
                      className="hv"
                      onClick={() => {
                        const pNode = nodeById[`project:${cl.project_id}`]
                        if (pNode) flyToNode(pNode)
                      }}
                      style={{
                        display: 'flex', alignItems: 'center', gap: 9, padding: '8px 10px', borderRadius: 8,
                        background: 'rgba(9,11,16,0.55)', border: '1px solid rgba(148,163,184,0.12)', textAlign: 'left', color: '#E2E8F0',
                      }}
                    >
                      <span style={{ width: 9, height: 9, borderRadius: '50%', background: cl.color, boxShadow: `0 0 8px ${cl.color}`, flex: 'none' }} />
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div className="trunc" style={{ fontSize: 12.5, fontWeight: 500 }}>{cl.name}</div>
                        <div className="mono" style={{ fontSize: 10.5, color: '#94A3B8' }}>
                          {cl.nodes} {L('nodos', 'nodes')} · {cl.contracts} API/pkg
                        </div>
                      </div>
                      <span className="mono" style={{ fontSize: 11, color: '#38BDF8' }}>{cl.connections}</span>
                    </button>
                  ))}
                </div>

                <div style={{ fontSize: 11.5, color: '#94A3B8', lineHeight: 1.5, padding: '9px 10px', borderRadius: 8, background: 'rgba(56,189,248,0.06)', border: '1px solid rgba(56,189,248,0.16)' }}>
                  {L(
                    'Haz clic en cualquier nodo para inspeccionar su URI canónica, dependencias aguas arriba (EXPOSES) y proyectos impactados aguas abajo (CONSUMES).',
                    'Click any node to inspect its canonical URI, upstream dependencies (EXPOSES), and downstream impacted projects (CONSUMES).',
                  )}
                </div>
              </>
            ) : (
              <>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  <span className="mono" style={{ fontSize: 10.5, padding: '2px 8px', borderRadius: 999, background: `${nodeColorOf(selectedNode)}22`, color: nodeColorOf(selectedNode), border: `1px solid ${nodeColorOf(selectedNode)}55` }}>
                    {nodeKindLabel(nodeKindOf(selectedNode), en)}
                  </span>
                  {directionBadge(selectedNode.direction, en) && (
                    <span className="mono" style={{ fontSize: 10.5, padding: '2px 8px', borderRadius: 999, background: 'rgba(9,11,16,0.7)', border: `1px solid ${directionBadge(selectedNode.direction, en).color}66`, color: directionBadge(selectedNode.direction, en).color }}>
                      {directionBadge(selectedNode.direction, en).label}
                    </span>
                  )}
                  {selectedNode.project_name && (
                    <span className="mono" style={{ fontSize: 10.5, padding: '2px 8px', borderRadius: 999, background: 'rgba(9,11,16,0.7)', border: '1px solid rgba(148,163,184,0.2)', color: '#CBD5E1' }}>
                      {selectedNode.project_name}
                    </span>
                  )}
                </div>

                {selectedNode.canonical_key && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    <span className="mono" style={{ fontSize: 10, color: '#94A3B8', textTransform: 'uppercase' }}>canonical_key</span>
                    <span className="mono" style={{ fontSize: 11.5, padding: '6px 9px', borderRadius: 7, background: 'rgba(9,11,16,0.8)', border: '1px solid rgba(148,163,184,0.18)', overflowWrap: 'anywhere', color: '#E0F2FE' }}>
                      {selectedNode.canonical_key}
                    </span>
                  </div>
                )}

                {selectedNode.description && (
                  <p style={{ margin: 0, fontSize: 12, color: '#94A3B8', lineHeight: 1.5 }}>{selectedNode.description}</p>
                )}

                {selectedNode.breaking_count > 0 && (
                  <div style={{ padding: '8px 10px', borderRadius: 8, background: 'rgba(240,82,82,0.12)', border: '1px solid rgba(240,82,82,0.4)', color: '#FCA5A5', fontSize: 12 }}>
                    {L(`${selectedNode.breaking_count} breaking change(s) detectados`, `${selectedNode.breaking_count} breaking change(s) detected`)}
                  </div>
                )}

                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  <button type="button" className="hv" onClick={() => onOpenContext?.(selectedNode.project_id)}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '5px 9px', borderRadius: 7, border: '1px solid rgba(124,124,240,0.45)', background: 'rgba(124,124,240,0.14)', color: '#C7D2FE', fontSize: 11.5 }}>
                    <Icon name="spark" size={12} />{L('Contexto IA', 'AI Context')}
                  </button>
                  {onConnectNode && (
                    <button type="button" className="hv" onClick={() => onConnectNode(selectedNode.id)}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '5px 9px', borderRadius: 7, border: '1px solid rgba(148,163,184,0.22)', color: '#E2E8F0', fontSize: 11.5 }}>
                      <Icon name="network" size={12} />{L('Conectar', 'Connect')}
                    </button>
                  )}
                  {onEditNode && (
                    <button type="button" className="hv" onClick={() => onEditNode(selectedNode)}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '5px 9px', borderRadius: 7, border: '1px solid rgba(148,163,184,0.22)', color: '#E2E8F0', fontSize: 11.5 }}>
                      <Icon name="edit" size={12} />{L('Editar', 'Edit')}
                    </button>
                  )}
                </div>

                {/* Aguas arriba (EXPOSES / Proveedores) */}
                <ImpactSection
                  title={L('Aguas arriba (EXPOSES / Proveedores)', 'Upstream (EXPOSES / Providers)')}
                  items={impactAnalysis.upstream}
                  empty={L('Sin dependencias aguas arriba', 'No upstream dependencies')}
                  onPick={flyToNode}
                />

                {/* Aguas abajo (CONSUMES / Impactados) */}
                <ImpactSection
                  title={L('Aguas abajo (CONSUMES / Impactados)', 'Downstream (CONSUMES / Impacted)')}
                  items={impactAnalysis.downstream}
                  empty={L('Sin consumidores impactados', 'No impacted consumers')}
                  onPick={flyToNode}
                />

                {impactAnalysis.related.length > 0 && (
                  <ImpactSection
                    title={L('Relaciones internas', 'Internal relations')}
                    items={impactAnalysis.related.slice(0, 20)}
                    empty=""
                    onPick={flyToNode}
                  />
                )}
              </>
            )}
          </div>
        </aside>
      )}
    </section>
  )
}

function ImpactSection({ title, items, empty, onPick }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
      <span className="mono" style={{ fontSize: 10, letterSpacing: '.06em', textTransform: 'uppercase', color: '#94A3B8' }}>
        {title} <span style={{ color: '#38BDF8' }}>{items.length || ''}</span>
      </span>
      {items.slice(0, 25).map(({ node, link }) => {
        const col = EDGE_COLORS[link.type] || '#38BDF8'
        return (
          <button
            key={`${link.id}-${node.id}`}
            type="button"
            className="hv"
            onClick={() => onPick(node)}
            style={{
              display: 'flex', alignItems: 'center', gap: 8, padding: '6px 8px', borderRadius: 7,
              background: 'rgba(9,11,16,0.55)', border: '1px solid rgba(148,163,184,0.12)', textAlign: 'left', color: '#E2E8F0', width: '100%',
            }}
          >
            <span style={{ width: 7, height: 7, borderRadius: '50%', background: col, boxShadow: `0 0 6px ${col}`, flex: 'none' }} />
            <span className="trunc" style={{ flex: 1, fontSize: 12 }}>{node.label}</span>
            <span className="mono" style={{ fontSize: 10, color: '#94A3B8' }}>{link.type}</span>
          </button>
        )
      })}
      {!items.length && empty && <span style={{ fontSize: 11.5, color: '#64748B', padding: '0 4px' }}>{empty}</span>}
    </div>
  )
}
