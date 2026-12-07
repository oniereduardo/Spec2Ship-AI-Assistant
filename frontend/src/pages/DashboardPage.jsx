import { useEffect, useMemo, useState } from 'react'
import { api, qs } from '@/core/api'
import { useData, useLive, useToast } from '@/core/live'
import { COLUMNS, STATUS, ago, tint } from '@/shared/utils/util'
import { statusLabel, useT } from '@/core/i18n'
import Icon from '@/shared/components/Icons'
import { CountUp, ErrorLine, ProjectIcon, StackBadges } from '@/shared/components/Shared'
import InfoNote from '@/shared/components/InfoNote'

const pct = (n, d) => (d ? Math.round((n / d) * 100) : 0)
const ATTN = {
  TEST: { bg: 'rgba(240,82,82,.14)', fg: '#F05252', en: 'TEST' },
  APROBAR: { bg: 'rgba(124,124,240,.14)', fg: '#A5A5F5', en: 'APPROVE' },
  BLOQUEADA: { bg: 'rgba(240,138,60,.14)', fg: '#F08A3C', en: 'BLOCKED' },
  CONECTOR: { bg: 'rgba(139,147,161,.16)', fg: 'var(--muted)', en: 'CONNECTOR' },
  INTEGRACIÓN: { bg: 'rgba(210,153,34,.16)', fg: '#D29922', en: 'INTEGRATION' },
  MENSAJE: { bg: 'rgba(76,141,255,.14)', fg: '#4C8DFF', en: 'MESSAGE' },
}
const SHORT_ES = { planning: 'Plan', implementation: 'Impl.', testing: 'QA', done: 'Hechas' }
const SHORT_EN = { planning: 'Plan', implementation: 'Impl.', testing: 'QA', done: 'Done' }

export default function Dashboard({ project, projects, byId, go, setCrumb }) {
  const { lang, en, L } = useT()
  const live = useLive()
  const toast = useToast()
  const ids = project === 'all' ? projects.map((p) => p.id) : [project]
  const { data, error } = useData(projects.length ? `/api/dashboard${qs({ projects: ids.join(',') })}` : null, ['task', 'log', 'test', 'graph', 'artifact', 'mcp', 'handoff', 'message'])
  const { data: ints, reload: reloadInts } = useData('/api/integrations', ['integration'])
  const [retrying, setRetrying] = useState('')
  useEffect(() => {
    setCrumb(L(`resumen / ${project === 'all' ? 'todos los proyectos' : project}`, `overview / ${project === 'all' ? 'all projects' : project}`))
  }, [project, setCrumb, en]) // eslint-disable-line react-hooks/exhaustive-deps

  const brokenInts = useMemo(() => (ints?.integrations ?? []).filter((i) => i.status === 'error'), [ints])
  const retryInt = async (item) => {
    setRetrying(item.id)
    try {
      const r = await api.post(`/api/integrations/${item.id}/test`, {})
      toast(
        r.last_test?.ok ? L(`${item.name} reconectada`, `${item.name} reconnected`) : L(`${item.name} sigue sin responder`, `${item.name} still unreachable`),
        r.last_test?.detail,
        !r.last_test?.ok
      )
      reloadInts()
    } catch (e) { toast(L('No se pudo probar', 'Test failed'), e.message, true) } finally { setRetrying('') }
  }
  const attention = useMemo(() => {
    const base = data?.attention ?? []
    const extra = brokenInts.map((b) => ({
      kind: 'INTEGRACIÓN',
      integration_id: b.id,
      title: L(`No se pudo conectar con ${b.name}`, `Could not connect to ${b.name}`),
      sub: b.last_test?.detail || L('revisa la dirección o tu conexión', 'check the URL or your network connection'),
    }))
    return [...extra, ...base]
  }, [data, brokenInts, en]) // eslint-disable-line react-hooks/exhaustive-deps

  const k = data?.kpis
  const segsOf = (cols, total) => COLUMNS.map((c) => ({ w: pct(cols?.[c.id] ?? 0, total), c: c.color }))
  const kpis = useMemo(() => !k?.columns ? [] : [
    {
      label: L('Tareas activas', 'Active tasks'),
      value: k.active,
      color: '#4C8DFF',
      segs: segsOf(k.columns, k.total),
      sub: `${k.columns.planning} plan · ${k.columns.implementation} impl · ${k.columns.testing} QA`,
      go: () => go('tasks'),
    },
    {
      label: L('Completadas', 'Completed'),
      value: k.columns.done,
      color: '#2FB67C',
      segs: [{ w: pct(k.columns.done, k.total), c: '#2FB67C' }],
      sub: L(`${pct(k.columns.done, k.total)}% del total de ${k.total} tareas`, `${pct(k.columns.done, k.total)}% of ${k.total} total tasks`),
      go: () => go('tasks'),
    },
    {
      label: L('Tests fallidos', 'Failed tests'),
      value: k.failing.length,
      color: '#F05252',
      valueColor: k.failing.length ? '#F05252' : undefined,
      segs: [{ w: pct(k.failing.length, Math.max(1, k.columns.testing + k.failing.length)), c: '#F05252' }],
      sub: k.failing.length ? k.failing.map((t) => t.code || `#${t.id}`).join(', ') : L('todo en verde', 'all green'),
      go: () => (k.failing[0] ? go('tasks', String(k.failing[0].id)) : go('tasks')),
    },
    {
      label: L('Casos de uso implementados', 'Implemented use cases'),
      value: k.uc_done,
      total: k.uc_total,
      color: '#7C7CF0',
      segs: [{ w: pct(k.uc_done, k.uc_total), c: '#2FB67C' }],
      sub: `${pct(k.uc_done, k.uc_total)}% · ${k.oldest_open
        ? L(`más antigua ${ago(k.oldest_open, Date.now(), lang).replace('hace ', '')}`, `oldest ${ago(k.oldest_open, Date.now(), lang).replace(' ago', '')}`)
        : L('sin tareas abiertas', 'no open tasks')}`,
      go: () => go('network'),
    },
  ], [k, go, en, lang]) // eslint-disable-line react-hooks/exhaustive-deps

  const shortCols = en ? SHORT_EN : SHORT_ES
  const card = { background: 'var(--card)', border: '1px solid var(--line)', borderRadius: 12 }
  return (
    <section style={{ padding: '18px 20px 40px', display: 'flex', flexDirection: 'column', gap: 18, minWidth: 0 }}>
      {brokenInts.map((b) => (
        <div key={b.id} role="alert" style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '10px 14px', borderRadius: 10, border: '1px solid rgba(210,153,34,.45)', background: 'rgba(210,153,34,.09)', flexWrap: 'wrap' }}>
          <span style={{ width: 8, height: 8, borderRadius: '50%', background: '#D29922', flex: 'none' }} />
          <span style={{ flex: 1, fontSize: 12.5 }}>{b.last_test?.detail || L(`No se pudo conectar con ${b.name}. Revisa la dirección o tu conexión.`, `Could not connect to ${b.name}. Check the URL or your connection.`)}</span>
          <button type="button" className="btnp" disabled={retrying === b.id} onClick={() => retryInt(b)} style={{ padding: '5px 11px', borderRadius: 7, background: '#D29922', color: '#0B0D11', fontWeight: 500, fontSize: 12 }}>
            {retrying === b.id ? L('Probando…', 'Testing…') : L('Reintentar', 'Retry')}
          </button>
          <button type="button" className="hv" onClick={() => go('settings', 'integrations')} style={{ padding: '5px 10px', borderRadius: 7, border: '1px solid var(--line)', fontSize: 12 }}>
            {L('Ver integraciones', 'View integrations')}
          </button>
        </div>
      ))}
      {error && <ErrorLine text={error} />}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 12 }}>
        {!data && Array.from({ length: 4 }).map((_, i) => <div key={i} className="skel" style={{ height: 112 }} />)}
        {kpis.map((x) => (
          <button key={x.label} className="card dash-card hv" onClick={x.go} style={{ textAlign: 'left', ...card, borderRadius: 12, padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 6 }}>
            <span style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, color: 'var(--muted)' }}><span style={{ width: 7, height: 7, borderRadius: '50%', background: x.color }} />{x.label}</span>
            <span className="tnum" style={{ fontSize: 28, fontWeight: 600, letterSpacing: '-.02em', lineHeight: 1.1, color: x.valueColor ?? 'var(--fg)' }}>
              <CountUp value={x.value} animateOnMount />{x.total != null ? <>/<CountUp value={x.total} animateOnMount /></> : null}
            </span>
            <span className="pbar-track" style={{ display: 'flex', height: 5, marginTop: 2 }}>{x.segs.map((sg, i) => <span key={i} className="pbar-seg" style={{ width: `${sg.w}%`, background: sg.c, animationDelay: `${i * 35}ms` }} />)}</span>
            <span className="mono trunc" style={{ fontSize: 11, color: 'var(--muted)' }} title={x.sub}>{x.sub}</span>
          </button>
        ))}
      </div>

      <div style={{ display: 'flex', alignItems: 'baseline', gap: 10 }}>
        <h2 style={{ margin: 0, fontSize: 13, fontWeight: 600, letterSpacing: '.05em', textTransform: 'uppercase', color: 'var(--muted)' }}>{L('Por proyecto', 'By project')}</h2>
        {data && <span className="mono" style={{ fontSize: 11, color: 'var(--muted)' }}>{L(`${data.projects.length} proyecto${data.projects.length === 1 ? '' : 's'} · ${k?.active ?? 0} tareas activas`, `${data.projects.length} project${data.projects.length === 1 ? '' : 's'} · ${k?.active ?? 0} active tasks`)}</span>}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(330px, 1fr))', gap: 12 }}>
        {!data && Array.from({ length: 3 }).map((_, i) => <div key={i} className="skel" style={{ height: 300 }} />)}
        {(data?.projects ?? []).map((p, idx) => {
          const meta = byId[p.id] ?? { color: '#8B93A1', short: p.name }
          const flags = []
          if (p.failing) flags.push({ t: L(`${p.failing} test fallido${p.failing === 1 ? '' : 's'}`, `${p.failing} failed test${p.failing === 1 ? '' : 's'}`), bg: 'rgba(240,82,82,.14)', fg: '#F05252' })
          if (p.urgent) flags.push({ t: L(`${p.urgent} urgente${p.urgent === 1 ? '' : 's'}`, `${p.urgent} urgent`), bg: 'rgba(240,138,60,.14)', fg: '#F08A3C' })
          if (p.blocked) flags.push({ t: L(`${p.blocked} bloqueada${p.blocked === 1 ? '' : 's'}`, `${p.blocked} blocked`), bg: 'rgba(210,153,34,.14)', fg: '#D29922' })
          flags.push({ t: L(`${p.integrations} integraci${p.integrations === 1 ? 'ón' : 'ones'}`, `${p.integrations} integration${p.integrations === 1 ? '' : 's'}`), bg: 'var(--elev)', fg: 'var(--muted)' })
          return (
            <div key={p.id} className={`card dash-card ${(data?.projects?.length ?? 0) <= 60 ? 'stagger-item' : ''}`} style={{ '--i': idx, ...card, padding: 16, display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <ProjectIcon project={{ ...p, ...meta }} size={30} />
                <span style={{ display: 'flex', flexDirection: 'column', gap: 3, flex: 1, minWidth: 0 }}>
                  <span style={{ fontWeight: 600, fontSize: 14 }}>{p.name}</span>
                  <StackBadges stack={p.stack} size={15} />
                </span>
                <button className="hv" onClick={() => go('tasks', null, p.id)} style={{ padding: '5px 9px', borderRadius: 6, border: '1px solid var(--line)', fontSize: 12, whiteSpace: 'nowrap' }}>{L('Ver tablero', 'Open board')}</button>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <span className="pbar-track" style={{ display: 'flex', height: 8, borderRadius: 4, gap: 2 }}>
                  {(p.total ? segsOf(p.columns, p.total) : []).map((sg, i) => sg.w > 0 && <span key={i} className="pbar-seg" style={{ width: `${sg.w}%`, background: sg.c, animationDelay: `${i * 35}ms` }} />)}
                </span>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 6 }}>
                  {COLUMNS.map((c) => (
                    <span key={c.id} style={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
                      <span style={{ fontSize: 16, fontWeight: 600 }}><CountUp value={p.columns[c.id]} animateOnMount /></span>
                      <span style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: 'var(--muted)' }}><span style={{ width: 6, height: 6, borderRadius: '50%', background: c.color }} />{shortCols[c.id]}</span>
                    </span>
                  ))}
                </div>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <span style={{ display: 'flex', alignItems: 'center', fontSize: 12 }}><span style={{ flex: 1, color: 'var(--muted)' }}>{L('Casos de uso implementados', 'Implemented use cases')}</span><span className="mono tnum"><CountUp value={p.uc_done} />/<CountUp value={p.uc_total} /></span></span>
                <span className="pbar-track" style={{ height: 4 }}><span className="pbar-fill" style={{ background: '#2FB67C', transform: `scaleX(${pct(p.uc_done, p.uc_total) / 100})` }} /></span>
              </div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {flags.map((f) => <span key={f.t} className="mono" style={{ fontSize: 10.5, padding: '2px 7px', borderRadius: 4, background: f.bg, color: f.fg }}>{f.t}</span>)}
              </div>
              <div style={{ borderTop: '1px solid var(--line)', paddingTop: 10, display: 'flex', flexDirection: 'column', gap: 4 }}>
                <span style={{ fontSize: 11, color: 'var(--muted)', letterSpacing: '.05em', textTransform: 'uppercase' }}>{L('En curso', 'In progress')}</span>
                {p.current ? (
                  <button className="hv" onClick={() => go('tasks', String(p.current.id))} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 8px', margin: '0 -8px', borderRadius: 6, textAlign: 'left' }}>
                    <span style={{ width: 7, height: 7, borderRadius: '50%', background: STATUS[p.current.status].color, flex: 'none' }} />
                    <span className="trunc" style={{ flex: 1 }}>{p.current.title}</span>
                    <span className="mono" style={{ fontSize: 10.5, color: 'var(--muted)' }}>{p.current.code || `#${p.current.id}`}</span>
                  </button>
                ) : <span style={{ fontSize: 12, color: 'var(--muted)' }}>{L('Sin tareas en curso', 'No tasks in progress')}</span>}
              </div>
              <div className="mono" style={{ display: 'flex', gap: 12, fontSize: 10.5, color: 'var(--muted)', flexWrap: 'wrap' }}>
                <span>{p.last_activity ? L(`actividad ${ago(p.last_activity, Date.now(), lang)}`, `activity ${ago(p.last_activity, Date.now(), lang)}`) : L('sin actividad', 'no activity')}</span>
                <button onClick={() => go('docs')} style={{ color: 'inherit' }}>{p.docs} {L(p.docs === 1 ? 'regla' : 'reglas', p.docs === 1 ? 'rule' : 'rules')}</button>
                <button onClick={() => go('artifacts', null, p.id)} style={{ color: 'inherit' }}>{p.artifacts} {L(p.artifacts === 1 ? 'artefacto' : 'artefactos', p.artifacts === 1 ? 'artifact' : 'artifacts')}</button>
              </div>
            </div>
          )
        })}
      </div>

      <HistoryCharts history={data?.history} card={card} />

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: 12 }}>
        <div className="dash-card" style={{ ...card, overflow: 'hidden' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '12px 16px', borderBottom: '1px solid var(--line)' }}>
            <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#F05252' }} />
            <h2 style={{ margin: 0, fontSize: 13.5, fontWeight: 600, flex: 1 }}>{L('Requiere tu atención', 'Needs your attention')}</h2>
            <span className="mono" style={{ fontSize: 11, color: 'var(--muted)' }}>{data ? attention.length : '–'}</span>
          </div>
          {attention.map((a, i) => (
            <button key={i} className="hv" onClick={() => (a.kind === 'INTEGRACIÓN' ? go('settings', 'integrations') : a.kind === 'MENSAJE' ? (a.task_id ? go('tasks', `${a.task_id}:chat`) : go('agents')) : a.kind === 'APROBAR' ? go('tasks', `${a.task_id}:plan`) : a.task_id ? go('tasks', String(a.task_id)) : go('mcp', a.mcp_id))} style={{ width: '100%', display: 'flex', alignItems: 'center', gap: 10, padding: '10px 16px', borderBottom: '1px solid var(--line)', textAlign: 'left' }}>
              <span className="mono" style={{ fontSize: 10, padding: '2px 6px', borderRadius: 4, background: ATTN[a.kind].bg, color: ATTN[a.kind].fg, minWidth: 82, textAlign: 'center' }}>{en ? ATTN[a.kind].en : a.kind}</span>
              <span style={{ display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0 }}><span className="trunc" style={{ fontWeight: 500 }}>{a.title}</span><span className="mono trunc" style={{ fontSize: 11, color: 'var(--muted)' }}>{a.sub}</span></span>
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: a.kind === 'INTEGRACIÓN' ? '#D29922' : (byId[a.project_id]?.color ?? '#8B93A1'), flex: 'none' }} />
            </button>
          ))}
          {data && !attention.length && <div style={{ padding: 24, textAlign: 'center', color: 'var(--muted)' }}>{L('Nada pendiente', 'All caught up')}</div>}
        </div>
        <div className="dash-card" style={{ ...card, overflow: 'hidden' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '12px 16px', borderBottom: '1px solid var(--line)' }}>
            <span className={live.connected && !live.paused ? 'pulse' : ''} style={{ width: 7, height: 7, borderRadius: '50%', background: live.offline ? '#F05252' : live.paused ? '#8B93A1' : '#2FB67C' }} />
            <h2 style={{ margin: 0, fontSize: 13.5, fontWeight: 600, flex: 1 }}>{L('Actividad del agente', 'Agent activity')}</h2>
            <span className="mono" style={{ fontSize: 11, color: 'var(--muted)' }}>{live.paused ? L('en pausa', 'paused') : L('en vivo', 'live')}</span>
          </div>
          <div style={{ padding: '6px 16px 10px' }}>
            {(data?.events ?? []).map((e, i) => (
              <button key={i} onClick={() => e.task_id && go('tasks', String(e.task_id))} style={{ width: '100%', display: 'flex', alignItems: 'center', gap: 10, padding: '7px 0', borderBottom: '1px solid var(--line)', textAlign: 'left', cursor: e.task_id ? 'pointer' : 'default' }}>
                <span style={{ width: 7, height: 7, borderRadius: '50%', background: byId[e.project_id]?.color ?? '#8B93A1', flex: 'none' }} />
                <span className="mono trunc" style={{ flex: 1, fontSize: 12 }} title={e.message}>{e.code ? `${e.code} · ` : ''}{e.message}</span>
                <span className="mono" style={{ fontSize: 10.5, color: 'var(--muted)', whiteSpace: 'nowrap' }}>{ago(e.created_at, Date.now(), lang)}</span>
              </button>
            ))}
            {data && !data.events.length && <div style={{ padding: 18, textAlign: 'center', color: 'var(--muted)' }}>{L('Sin actividad todavía', 'No activity yet')}</div>}
          </div>
        </div>
      </div>
      <InfoNote title={L('De dónde salen estos datos', 'Where this data comes from')}
        items={[{ text: L('Las cifras y los históricos se calculan con las tareas, los cambios de fase y los resultados de tests registrados en el orquestador.', 'Figures and history are calculated from the tasks, phase changes and test results recorded in the orchestrator.') }]} />
    </section>
  )
}

function fmtHours(h) {
  if (h == null) return '—'
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min`
  if (h < 48) return `${h.toFixed(1).replace(/\.0$/, '')} h`
  return `${(h / 24).toFixed(1).replace(/\.0$/, '')} d`
}

function WeeklyBars({ title, sub, items, field, color, emptyText, card }) {
  const [hov, setHov] = useState(null)
  const vals = items.map((w) => w[field] ?? 0)
  const total = vals.reduce((a, b) => a + b, 0)
  const max = Math.max(1, ...vals)
  const W = 380
  const H = 128
  const padL = 10
  const padR = 10
  const padT = 20
  const padB = 22
  const innerW = W - padL - padR
  const innerH = H - padT - padB
  const step = innerW / Math.max(1, items.length)
  const barW = Math.min(26, step * 0.54)

  return (
    <div className="dash-card" style={{ ...card, padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 8, minWidth: 0 }}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
        <h3 style={{ margin: 0, fontSize: 13, fontWeight: 600, flex: 1 }}>{title}</h3>
        <span className="mono" style={{ fontSize: 11.5, color: total ? color : 'var(--muted)', fontWeight: 600 }}>{sub(total)}</span>
      </div>
      {total === 0 ? (
        <div style={{ height: H, display: 'grid', placeItems: 'center', fontSize: 12, color: 'var(--muted)' }}>{emptyText}</div>
      ) : (
        <div style={{ position: 'relative' }} onMouseLeave={() => setHov(null)}>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label={title} style={{ display: 'block', overflow: 'visible' }}>
            <line x1={padL} y1={padT + innerH} x2={W - padR} y2={padT + innerH} stroke="var(--line)" strokeWidth="1" />
            <line x1={padL} y1={padT + innerH / 2} x2={W - padR} y2={padT + innerH / 2} stroke="var(--line)" strokeDasharray="2 3" strokeWidth="1" opacity="0.5" />
            {items.map((w, i) => {
              const v = w[field] ?? 0
              const bh = v ? Math.max(4, (v / max) * innerH) : 2
              const x = padL + i * step + (step - barW) / 2
              const y = padT + innerH - bh
              const hot = hov?.i === i
              return (
                <g key={w.week} onMouseEnter={() => setHov({ i, xPct: ((x + barW / 2) / W) * 100, yPct: (y / H) * 100, text: `${w.label} (${w.week}): ${v}` })} style={{ cursor: 'default' }}>
                  <title>{`${w.label} (${w.week}): ${v}`}</title>
                  <rect x={padL + i * step} y={padT} width={step} height={innerH} fill="transparent" />
                  <rect className="chart-bar-y" x={x} y={y} width={barW} height={bh} rx="3" fill={v ? color : 'var(--elev)'} opacity={hov ? (hot ? 1 : 0.45) : (v ? 0.9 : 1)} style={{ animationDelay: `${i * 35}ms` }} />
                  {v > 0 && (
                    <text x={x + barW / 2} y={y - 5} textAnchor="middle" fill="var(--fg)" fontSize="10" className="mono">{v}</text>
                  )}
                  <text x={x + barW / 2} y={H - 6} textAnchor="middle" fill={hot ? 'var(--fg)' : 'var(--muted)'} fontSize="9.5" className="mono">{w.label}</text>
                </g>
              )
            })}
          </svg>
          {hov && (
            <div className="chart-tip glass mono" style={{ left: `${Math.max(18, Math.min(82, hov.xPct))}%`, top: `${Math.max(12, hov.yPct - 4)}%` }}>
              {hov.text}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function PhaseBars({ items, card }) {
  const { lang, L } = useT()
  const [hov, setHov] = useState(null)
  const active = items.filter((p) => p.avg_hours != null)
  const max = Math.max(0.1, ...active.map((p) => p.avg_hours))
  const W = 320
  const rowH = 30
  const H = Math.max(128, items.length * rowH + 8)
  const labelW = 104
  const valW = 54
  const trackW = W - labelW - valW - 10

  return (
    <div className="dash-card" style={{ ...card, padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 8, minWidth: 0 }}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
        <h3 style={{ margin: 0, fontSize: 13, fontWeight: 600, flex: 1 }}>{L('Tiempo medio por fase', 'Average time per phase')}</h3>
        <span className="mono" style={{ fontSize: 11, color: 'var(--muted)' }}>{active.length ? L(`${active.reduce((n, x) => n + x.samples, 0)} cambios`, `${active.reduce((n, x) => n + x.samples, 0)} transitions`) : L('sin datos', 'no data')}</span>
      </div>
      {!active.length ? (
        <div style={{ height: 128, display: 'grid', placeItems: 'center', fontSize: 12, color: 'var(--muted)' }}>{L('Aún no hay cambios de fase registrados', 'No phase transitions recorded yet')}</div>
      ) : (
        <div style={{ position: 'relative' }} onMouseLeave={() => setHov(null)}>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label={L('Tiempo medio por fase', 'Average time per phase')} style={{ display: 'block' }}>
            {items.map((p, i) => {
              const y = 8 + i * rowH
              const c = STATUS[p.phase]?.color ?? '#8B93A1'
              const w = p.avg_hours != null ? Math.max(6, (p.avg_hours / max) * trackW) : 0
              const lbl = statusLabel(p.phase, lang)
              const tip = `${lbl}: ${fmtHours(p.avg_hours)} (${p.samples} ${L(p.samples === 1 ? 'registro' : 'registros', p.samples === 1 ? 'sample' : 'samples')})`
              const hot = hov?.i === i
              return (
                <g key={p.phase} onMouseEnter={() => setHov({ i, yPct: ((y + 4) / H) * 100, text: tip })} style={{ cursor: 'default' }}>
                  <title>{tip}</title>
                  <rect x={0} y={y} width={W} height={rowH - 4} fill="transparent" />
                  <text x={0} y={y + 13} fill={hot ? 'var(--fg)' : 'var(--muted)'} fontSize="11">{lbl}</text>
                  <rect x={labelW} y={y + 4} width={trackW} height={11} rx="4" fill="var(--elev)" />
                  {w > 0 && <rect className="chart-bar-x" x={labelW} y={y + 4} width={w} height={11} rx="4" fill={c} opacity={hov ? (hot ? 1 : 0.45) : 0.9} style={{ animationDelay: `${i * 40}ms` }} />}
                  <text x={W - 2} y={y + 13} textAnchor="end" fill={p.avg_hours != null ? 'var(--fg)' : 'var(--muted)'} fontSize="10.5" className="mono">{fmtHours(p.avg_hours)}</text>
                </g>
              )
            })}
          </svg>
          {hov && (
            <div className="chart-tip glass mono" style={{ left: '52%', top: `${Math.max(12, hov.yPct)}%` }}>
              {hov.text}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function HistoryCharts({ history, card }) {
  const { L } = useT()
  if (!history) {
    return (
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 12 }}>
        {Array.from({ length: 3 }).map((_, i) => <div key={i} className="skel" style={{ height: 176 }} />)}
      </div>
    )
  }
  const weeks = history.weeks ?? []
  const phases = history.phase_avg ?? []
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 10 }}>
        <h2 style={{ margin: 0, fontSize: 13, fontWeight: 600, letterSpacing: '.05em', textTransform: 'uppercase', color: 'var(--muted)' }}>{L('Históricos', 'History')}</h2>
        <span className="mono" style={{ fontSize: 11, color: 'var(--muted)' }}>{L(`últimas ${weeks.length} semanas`, `last ${weeks.length} weeks`)}</span>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 12 }}>
        <WeeklyBars
          title={L('Tareas cerradas por semana', 'Tasks closed per week')}
          items={weeks}
          field="closed"
          color="#2FB67C"
          sub={(n) => L(`${n} cerrada${n === 1 ? '' : 's'}`, `${n} closed`)}
          emptyText={L('Sin tareas cerradas en estas semanas', 'No tasks closed in these weeks')}
          card={card}
        />
        <PhaseBars items={phases} card={card} />
        <WeeklyBars
          title={L('Tests fallidos por semana', 'Failed tests per week')}
          items={weeks}
          field="failed_tests"
          color="#F05252"
          sub={(n) => (n ? L(`${n} fallo${n === 1 ? '' : 's'}`, `${n} failure${n === 1 ? '' : 's'}`) : L('todo en verde', 'all green'))}
          emptyText={L('Sin tests fallidos en estas semanas', 'No failed tests in these weeks')}
          card={card}
        />
      </div>
    </div>
  )
}
