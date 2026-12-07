import { useState } from 'react'
import { api } from '@/core/api'
import { useToast } from '@/core/live'
import { useT } from '@/core/i18n'
import { Btn, Modal } from '@/shared/components/Form'
import { ProjectIcon } from '@/shared/components/Shared'

export default function DeleteProjectModal({ project, onClose, onDeleted }) {
  const { L } = useT()
  const toast = useToast()
  const [purgeFiles, setPurgeFiles] = useState(false)
  const [busy, setBusy] = useState(false)

  const handleDelete = async () => {
    setBusy(true)
    try {
      const res = await api.del(
        `/api/projects/${encodeURIComponent(project.id)}?purge_files=${purgeFiles ? 'true' : 'false'}`,
      )
      const shared = res?.preserved_shared_nodes ?? 0
      toast(
        L(`Proyecto «${project.name}» eliminado`, `Project “${project.name}” deleted`),
        shared > 0
          ? L(
              `${shared} contrato(s) compartido(s) preservados en el grafo`,
              `${shared} shared contract(s) preserved in the graph`,
            )
          : L('Conocimiento privado limpiado de la base de datos', 'Private knowledge cleaned from database'),
      )
      onDeleted?.(project.id)
      onClose()
    } catch (e) {
      toast(L('No se pudo eliminar el proyecto', 'Could not delete project'), e.message, true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      title={L(`¿Eliminar «${project.name}»?`, `Delete “${project.name}”?`)}
      kicker={L('Desvincular proyecto del orquestador', 'Remove project from orchestrator')}
      onClose={onClose}
      width={520}
      footer={
        <>
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--muted)' }}>
            {L('Tu código fuente en disco no se toca', 'Your source code on disk is never touched')}
          </span>
          <span style={{ marginLeft: 'auto' }} />
          <Btn type="button" onClick={onClose} disabled={busy}>
            {L('Cancelar', 'Cancel')}
          </Btn>
          <Btn
            type="button"
            onClick={handleDelete}
            loading={busy}
            style={{
              background: 'rgba(240, 82, 82, 0.16)',
              border: '1px solid rgba(240, 82, 82, 0.55)',
              color: '#F05252',
              fontWeight: 600,
            }}
          >
            {L('Eliminar proyecto', 'Delete project')}
          </Btn>
        </>
      }
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            padding: '10px 12px',
            borderRadius: 9,
            background: 'var(--bg)',
            border: '1px solid var(--line)',
          }}
        >
          <ProjectIcon project={project} size={28} />
          <div style={{ minWidth: 0, flex: 1 }}>
            <div style={{ fontWeight: 600, fontSize: 13.5 }}>{project.name}</div>
            <div className="mono trunc" style={{ fontSize: 11, color: 'var(--muted)' }}>
              {project.path || project.id}
            </div>
          </div>
        </div>

        <ul style={{ margin: 0, paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 6, fontSize: 12.5, color: 'var(--muted)', lineHeight: 1.5 }}>
          <li>
            {L(
              'Se borrarán de PostgreSQL las tareas, registros y nodos privados del grafo de memoria de este proyecto.',
              'Tasks, logs, and private memory graph nodes for this project will be removed from PostgreSQL.',
            )}
          </li>
          <li>
            {L(
              'Los contratos compartidos (canonical_key) vinculados a otros proyectos activos se preservarán para alertar posibles roturas.',
              'Shared contracts (canonical_key) linked to other active projects will be preserved to warn about potential breaking changes.',
            )}
          </li>
          <li>
            {L(
              'Tu repositorio de código en disco permanece intacto.',
              'Your source repository on disk remains untouched.',
            )}
          </li>
        </ul>

        <label
          style={{
            display: 'flex',
            alignItems: 'flex-start',
            gap: 9,
            padding: '10px 12px',
            borderRadius: 9,
            border: `1px solid ${purgeFiles ? 'rgba(240,82,82,.45)' : 'var(--line)'}`,
            background: purgeFiles ? 'rgba(240,82,82,.06)' : 'var(--bg)',
            cursor: 'pointer',
            fontSize: 12.5,
          }}
        >
          <input
            type="checkbox"
            checked={purgeFiles}
            onChange={(e) => setPurgeFiles(e.target.checked)}
            style={{ marginTop: 2, accentColor: '#F05252', width: 14, height: 14 }}
          />
          <span style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <span style={{ fontWeight: 500, color: purgeFiles ? '#F05252' : 'var(--fg)' }}>
              {L(
                'Eliminar también artefactos y reglas locales del orquestador',
                'Also delete local orchestrator artifacts and rules',
              )}
            </span>
            <span className="mono" style={{ fontSize: 11, color: 'var(--muted)' }}>
              {L(
                `~/.ai-orchestrator/projects/${project.id}/ (si no se marca, tus Markdown quedan respaldados en disco)`,
                `~/.ai-orchestrator/projects/${project.id}/ (if unchecked, your Markdown files stay backed up on disk)`,
              )}
            </span>
          </span>
        </label>
      </div>
    </Modal>
  )
}
