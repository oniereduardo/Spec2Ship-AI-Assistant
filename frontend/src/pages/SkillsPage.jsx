import { useEffect, useMemo, useState } from 'react'
import { qs } from '@/core/api'
import { useData, useToast } from '@/core/live'
import { useT } from '@/core/i18n'
import Icon from '@/shared/components/Icons'
import Markdown from '@/shared/components/Markdown'
import ImportSkillsModal from '@/features/rules-skills/components/ImportSkillsModal'
import { useScrollLock } from '@/shared/utils/scroll'
import { ErrorLine, humanSkillName } from '@/shared/components/Shared'

const CATS = [
  ['all', 'Todas', 'All', null],
  ['global', 'Globales', 'Global', 'global'],
  ['project', 'Proyecto', 'Project', 'project'],
  ['system', 'Sistema', 'System', 'system'],
]

export default function Skills({ projects = [], arg, go, setCrumb }) {
  const { en, L } = useT()
  const { data, error, reload } = useData('/api/skills', ['skill'])
  const [q, setQ] = useState('')
  const [cat, setCat] = useState('all')
  const [importOpen, setImportOpen] = useState(false)
  useEffect(() => { setCrumb(L('habilidades / catálogo', 'skills / catalog')) }, [setCrumb, en]) // eslint-disable-line react-hooks/exhaustive-deps

  const list = useMemo(() => {
    const src = CATS.find((c) => c[0] === cat)?.[3]
    const s = q.trim().toLowerCase()
    return (data ?? []).filter((k) => (!src || k.source.startsWith(src)) && (!s || `${k.name} ${humanSkillName(k.name)} ${k.description} ${k.triggers.join(' ')}`.toLowerCase().includes(s)))
  }, [data, q, cat])

  return (
    <section style={{ padding: '16px 20px 32px', display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
        <label style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '0 10px', height: 34, borderRadius: 8, border: '1px solid var(--line)', background: 'var(--card)', flex: '1 1 260px', maxWidth: 380 }}>
          <Icon name="search" size={14} stroke={2} style={{ color: 'var(--muted)' }} />
          <span className="sr-only">{L('Buscar skills', 'Search skills')}</span>
          <input className="bare-input" value={q} onChange={(e) => setQ(e.target.value)} placeholder={L('Buscar por nombre o trigger…', 'Search by name or trigger…')} style={{ flex: 1, border: 0, outline: 'none', background: 'transparent', height: '100%' }} />
        </label>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {CATS.map(([id, esL, enL]) => <button key={id} className={`pill ${cat === id ? 'on' : ''}`} onClick={() => setCat(id)} style={{ padding: '5px 11px', borderRadius: 999, border: '1px solid var(--line)', color: 'var(--muted)', fontSize: 12 }}>{en ? enL : esL}</button>)}
        </div>
        <span className="mono" style={{ marginLeft: 'auto', fontSize: 11.5, color: 'var(--muted)' }}>{L(`${list.length} de ${data?.length ?? '–'}`, `${list.length} of ${data?.length ?? '–'}`)}</span>
        <button
          type="button"
          className="btnp"
          onClick={() => setImportOpen(true)}
          style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '6px 12px', borderRadius: 7, background: 'var(--acc)', color: 'var(--accfg)', fontWeight: 500, fontSize: 12.5 }}
        >
          <Icon name="plus" size={13} stroke={2.2} />{L('Importar habilidades', 'Import skills')}
        </button>
      </div>
      {error && <ErrorLine text={error} />}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(270px, 1fr))', gap: 12 }}>
        {!data && Array.from({ length: 9 }).map((_, i) => <div key={i} className="skel" style={{ height: 190 }} />)}
        {list.map((s, idx) => (
          <div key={s.id} className={`card ${list.length <= 60 ? 'stagger-item' : ''}`} style={{ '--i': idx, background: 'var(--card)', border: '1px solid var(--line)', borderRadius: 10, padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ width: 28, height: 28, borderRadius: 7, display: 'grid', placeItems: 'center', background: 'var(--elev)', color: 'var(--acc)', flex: 'none' }}><Icon name="sparkOne" size={15} stroke={2} /></span>
              <span className="trunc" style={{ fontWeight: 600, fontSize: 13.5, flex: 1 }} title={humanSkillName(s.name)}>{humanSkillName(s.name)}</span>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <span className="mono" style={{ fontSize: 11, color: 'var(--muted)' }}>trigger</span>
              <span className="mono trunc" title={s.triggers[0]} style={{ fontSize: 11.5, padding: '4px 8px', borderRadius: 5, background: 'var(--elev)', border: '1px solid var(--line)', color: s.triggers.length ? 'var(--fg)' : 'var(--muted)' }}>{s.triggers[0] || L('sin trigger explícito', 'no explicit trigger')}</span>
            </div>
            <p className="clamp3" style={{ margin: 0, color: 'var(--muted)', fontSize: 12.5, lineHeight: 1.55 }}>{s.description || L('Sin descripción.', 'No description.')}</p>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 'auto', paddingTop: 8, borderTop: '1px solid var(--line)' }}>
              <span className="mono trunc" style={{ fontSize: 11, color: 'var(--muted)', flex: 1 }}>{s.source === 'global' ? L('Global', 'Global') : s.source === 'project' ? L(`Proyecto · ${s.project_id}`, `Project · ${s.project_id}`) : L('Sistema', 'System')}</span>
              <button className="hv" onClick={() => go('skills', s.id)} style={{ padding: '5px 10px', borderRadius: 6, border: '1px solid var(--line)', fontSize: 12, whiteSpace: 'nowrap' }}>{L('Ver instrucciones', 'View instructions')}</button>
            </div>
          </div>
        ))}
      </div>
      {data && !list.length && <div style={{ padding: 48, textAlign: 'center', color: 'var(--muted)', border: '1px dashed var(--line)', borderRadius: 10 }}>{L(`Ninguna skill coincide con “${q}”.`, `No skill matches “${q}”.`)}</div>}
      {arg && <SkillModal id={arg} onClose={() => go('skills')} />}
      {importOpen && <ImportSkillsModal projects={projects} onClose={() => setImportOpen(false)} onImported={reload} />}
    </section>
  )
}

function SkillModal({ id, onClose }) {
  const { L } = useT()
  const toast = useToast()
  const { data: sk, error } = useData(`/api/skills/detail${qs({ id })}`, [])
  useScrollLock()
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fade" onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(5,6,9,.55)', zIndex: 50, display: 'grid', placeItems: 'center', padding: 24 }}>
      <div className="pop" role="dialog" aria-label={L('Instrucciones de la skill', 'Skill instructions')} onClick={(e) => e.stopPropagation()} style={{ width: 'min(760px, 100%)', maxHeight: '84vh', background: 'var(--card)', border: '1px solid var(--line)', borderRadius: 14, display: 'flex', flexDirection: 'column', overflow: 'hidden', boxShadow: '0 30px 80px rgba(0,0,0,.45)' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12, padding: '16px 18px', borderBottom: '1px solid var(--line)' }}>
          <span style={{ width: 32, height: 32, borderRadius: 8, display: 'grid', placeItems: 'center', background: 'var(--elev)', color: 'var(--acc)', flex: 'none' }}><Icon name="sparkOne" size={16} stroke={2} /></span>
          <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 4 }}>
            <span style={{ fontSize: 16, fontWeight: 600 }}>{sk?.name ? humanSkillName(sk.name) : '…'}</span>
            <span className="mono" style={{ fontSize: 11.5, color: 'var(--muted)' }}>trigger: <span style={{ color: 'var(--fg)' }}>{sk?.triggers?.[0] || '—'}</span></span>
          </div>
          <button className="hv" onClick={onClose} aria-label={L('Cerrar', 'Close')} style={{ width: 30, height: 30, borderRadius: 7, display: 'grid', placeItems: 'center' }}><Icon name="close" size={15} stroke={2} /></button>
        </div>
        <div style={{ overflowY: 'auto', padding: '22px 26px 32px' }}>
          {error && <ErrorLine text={error} />}
          {sk ? <>
            {sk.description && <p style={{ margin: '0 0 16px', color: 'var(--muted)', lineHeight: 1.55 }}>{sk.description}</p>}
            <Markdown source={sk.content} onCopy={() => toast(L('Bloque copiado', 'Snippet copied'), L('portapapeles', 'clipboard'))} />
          </> : Array.from({ length: 8 }).map((_, i) => <div key={i} className="skel" style={{ height: 16, marginBottom: 12 }} />)}
        </div>
      </div>
    </div>
  )
}
