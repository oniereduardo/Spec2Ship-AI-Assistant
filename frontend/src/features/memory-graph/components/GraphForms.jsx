import { useMemo, useState } from 'react'
import { api } from '@/core/api'
import { useToast } from '@/core/live'
import { UCST } from '@/shared/utils/util'
import { ucStatusLabel, useT } from '@/core/i18n'
import { Btn, Field, Modal, Seg, inputStyle, tagsToList } from '@/shared/components/Form'

/** Alta o edición de un nodo. Los nodos de proyecto solo admiten descripción. */
export function NodeForm({ node, projects, defaultProject, onClose, onSaved }) {
  const { lang, L } = useT()
  const editing = !!node
  const isProject = node?.type === 'project'
  const toast = useToast()
  const [f, setF] = useState({ project_id: node?.project_id ?? defaultProject ?? projects[0]?.id, label: node?.label ?? '', description: node?.description ?? '', status: node?.status || 'planned', tags: (node?.tags ?? []).join(', ') })
  const [busy, setBusy] = useState(false)
  const set = (k) => (v) => setF((o) => ({ ...o, [k]: v?.target ? v.target.value : v }))
  const save = async (e) => {
    e?.preventDefault()
    if (!isProject && !f.label.trim()) { toast(L('Escribe un nombre', 'Enter a name'), '', true); return }
    setBusy(true)
    try {
      const n = editing
        ? await api.patch(`/api/graph/nodes/${encodeURIComponent(node.id)}`, isProject ? { description: f.description } : { label: f.label.trim(), description: f.description, status: f.status, tags: tagsToList(f.tags) })
        : await api.post('/api/graph/nodes', { type: 'use_case', project_id: f.project_id, label: f.label.trim(), description: f.description, status: f.status, tags: tagsToList(f.tags) })
      toast(editing ? L('Nodo guardado', 'Node saved') : L('Caso de uso añadido', 'Use case added'), n.label)
      onSaved?.(n); onClose()
    } catch (e2) { toast(L('No se pudo guardar', 'Could not save'), e2.message, true) } finally { setBusy(false) }
  }
  return (
    <Modal title={editing ? L(`Editar ${node.label}`, `Edit ${node.label}`) : L('Nuevo caso de uso', 'New use case')} kicker={L('Red de casos de uso', 'Use-case network')} onClose={onClose} width={560}
      footer={<><span className="mono" style={{ fontSize: 10.5, color: 'var(--muted)' }}>{L('queda marcado como manual: la sincronización no lo pisa', 'marked as manual: sync will not overwrite it')}</span><span style={{ marginLeft: 'auto' }} /><Btn type="button" onClick={onClose}>{L('Cancelar', 'Cancel')}</Btn><Btn primary type="submit" form="node-form" loading={busy}>{L('Guardar', 'Save')}</Btn></>}>
      <form id="node-form" onSubmit={save} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        {!editing && (
          <Field label={L('Proyecto', 'Project')}>
            <select value={f.project_id} onChange={set('project_id')} style={inputStyle}>{projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
          </Field>
        )}
        {!isProject && <Field label={L('Nombre', 'Name')}><input value={f.label} onChange={set('label')} placeholder={L('Pago con QR', 'QR payment')} style={inputStyle} /></Field>}
        <Field label={L('Descripción', 'Description')}><textarea rows={3} value={f.description} onChange={set('description')} style={{ ...inputStyle, resize: 'vertical' }} /></Field>
        {!isProject && <Field group label={L('Estado', 'Status')}><Seg label={L('Estado', 'Status')} value={f.status} onChange={set('status')} options={Object.entries(UCST).map(([k, v]) => [k, ucStatusLabel(k, lang), v.color])} /></Field>}
        {!isProject && <Field label={L('Etiquetas', 'Tags')} hint={L('separadas por comas', 'comma-separated')}><input value={f.tags} onChange={set('tags')} style={inputStyle} /></Field>}
      </form>
    </Modal>
  )
}

/** Conexión desde `source` (nueva) o edición de `edge` (mismo origen, destino y tipo). */
export function EdgeForm({ source, edge, nodes, pOf, onClose, onSaved }) {
  const { L } = useT()
  const toast = useToast()
  const types = {
    depends_on: L('Depende de', 'Depends on'),
    triggers: L('Dispara', 'Triggers'),
    cross_project_link: L('Integración entre proyectos', 'Cross-project integration'),
  }
  const src = nodes.find((n) => n.id === (edge?.source ?? source))
  const [target, setTarget] = useState(edge?.target ?? '')
  const tgt = nodes.find((n) => n.id === target)
  const cross = tgt && tgt.project_id !== src?.project_id
  const [type, setType] = useState(edge?.type ?? 'depends_on')
  const effType = cross ? 'cross_project_link' : type === 'cross_project_link' ? 'depends_on' : type
  const [label, setLabel] = useState(edge?.relation_label ?? '')
  const [desc, setDesc] = useState(edge?.description ?? '')
  const [busy, setBusy] = useState(false)
  const options = useMemo(() => nodes.filter((n) => n.id !== src?.id).sort((a, b) => (pOf(a).short + a.label).localeCompare(pOf(b).short + b.label)), [nodes, src, pOf])
  const save = async (e) => {
    e?.preventDefault()
    if (!tgt) { toast(L('Elige el destino', 'Select a target'), '', true); return }
    setBusy(true)
    try {
      const r = await api.post('/api/graph/edges', { source: src.id, target: tgt.id, type: effType, relation_label: label.trim(), description: desc })
      toast(edge ? L('Conexión guardada', 'Connection saved') : L('Conexión añadida', 'Connection added'), `${src.label} → ${tgt.label}`)
      onSaved?.(r); onClose()
    } catch (e2) { toast(L('No se pudo guardar', 'Could not save'), e2.message, true) } finally { setBusy(false) }
  }
  return (
    <Modal title={edge ? L('Editar conexión', 'Edit connection') : L(`Conectar «${src?.label}»`, `Connect “${src?.label}”`)} kicker={L('Red de casos de uso', 'Use-case network')} onClose={onClose} width={560}
      footer={<><span style={{ marginLeft: 'auto' }} /><Btn type="button" onClick={onClose}>{L('Cancelar', 'Cancel')}</Btn><Btn primary type="submit" form="edge-form" loading={busy}>{L('Guardar', 'Save')}</Btn></>}>
      <form id="edge-form" onSubmit={save} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <Field label={L('Destino', 'Target')}>
          <select value={target} onChange={(e) => setTarget(e.target.value)} disabled={!!edge} style={inputStyle}>
            <option value="">{L('elige un nodo…', 'select a node…')}</option>
            {options.map((n) => <option key={n.id} value={n.id}>{pOf(n).short} · {n.type === 'project' ? `[${L('proyecto', 'project')}] ${n.label}` : n.label}</option>)}
          </select>
        </Field>
        <Field group label={L('Tipo', 'Type')} hint={cross ? L('Los nodos son de proyectos distintos: es una integración.', 'Nodes belong to different projects: this is a cross-project integration.') : L('Relación dentro del mismo proyecto.', 'Relationship within the same project.')}>
          {cross || edge ? <span className="mono" style={{ ...inputStyle, color: 'var(--muted)' }}>{types[edge?.type ?? effType]}</span>
            : <Seg label={L('Tipo', 'Type')} value={effType} onChange={setType} options={[['depends_on', types.depends_on], ['triggers', types.triggers]]} />}
        </Field>
        <Field label={L('Etiqueta', 'Label')} hint={L('p. ej. REST /payments, BLE, evento de pago', 'e.g. REST /payments, BLE, payment event')}><input className="mono" value={label} onChange={(e) => setLabel(e.target.value)} style={inputStyle} /></Field>
        <Field label={L('Descripción', 'Description')}><textarea rows={2} value={desc} onChange={(e) => setDesc(e.target.value)} style={{ ...inputStyle, resize: 'vertical' }} /></Field>
      </form>
    </Modal>
  )
}
