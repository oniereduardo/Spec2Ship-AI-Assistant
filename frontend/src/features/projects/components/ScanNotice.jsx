// S2S-110: el escaneo de carpetas avisa cuando la carpeta elegida ya es (o parece) un proyecto y marca las subcarpetas
// que son partes de un proyecto registrado, para no registrarlas por error como proyectos independientes.
import { useT } from '@/core/i18n'

/** Selección inicial de una carpeta escaneada: con manifiesto, sin registrar y que no sea parte de otro proyecto. */
export const preselect = (f) => !f.registered && !f.inside && (f.markers?.length ?? 0) > 0

export function InsideLabel({ inside }) {
  const { L } = useT()
  if (!inside) return null
  return (
    <span className="mono" style={{ fontSize: 11, color: '#F0B429' }} title={L(
      `Esta carpeta está dentro del proyecto ${inside.name}, ya registrado. Márcala solo si quieres gestionarla como proyecto aparte.`,
      `This folder is inside the ${inside.name} project, already registered. Select it only to manage it as a separate project.`,
    )}>
      {L(`⚠ parte de ${inside.name}`, `⚠ part of ${inside.name}`)}
    </span>
  )
}

export function ScanRootNotice({ scan, onScanParent, disabled }) {
  const { L } = useT()
  if (!scan) return null
  const proj = scan.root_project
  const looks = !proj && (scan.root_markers ?? []).length > 0
  if (!proj && !looks) return null
  const why = proj
    ? L(`Esta carpeta ya forma parte del proyecto ${proj.name}: sus subcarpetas son partes de él, no proyectos nuevos.`,
      `This folder already belongs to the ${proj.name} project: its subfolders are parts of it, not new projects.`)
    : L(`Esta carpeta parece un proyecto (${scan.root_markers.join(', ')}): sus subcarpetas serían partes de él.`,
      `This folder looks like a project (${scan.root_markers.join(', ')}): its subfolders would be parts of it.`)
  return (
    <div role="status" style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', padding: '9px 12px', borderRadius: 8, border: '1px solid rgba(240,180,41,.45)', background: 'rgba(240,180,41,.08)', fontSize: 12 }}>
      <span style={{ flex: '1 1 260px' }}>{why} {L('Para añadir proyectos, escanea la carpeta que los contiene.', 'To add projects, scan the folder that contains them.')}</span>
      {scan.parent && (
        <button type="button" className="hv" disabled={disabled} onClick={() => onScanParent(scan.parent)}
          style={{ padding: '4px 10px', borderRadius: 6, border: '1px solid var(--line)', fontSize: 11.5, whiteSpace: 'nowrap' }}>
          {L('Escanear la carpeta superior', 'Scan the parent folder')}
        </button>
      )}
    </div>
  )
}
