import { useEffect, useState } from 'react'
import { api } from '@/core/api'
import { useToast } from '@/core/live'
import { useT } from '@/core/i18n'
import { EnterpriseOnly } from '@/core/edition'
import { Btn, inputStyle } from '@/shared/components/Form'
import Icon from '@/shared/components/Icons'

const ROLE_OPTIONS = [
  ['architect', 'Arquitecto', 'Architect'],
  ['pm', 'Product / PM', 'Product / PM'],
  ['backend_dev', 'Backend Dev', 'Backend Dev'],
  ['frontend_dev', 'Frontend Dev', 'Frontend Dev'],
  ['mobile_dev', 'Mobile Dev', 'Mobile Dev'],
  ['qa_engineer', 'QA Engineer', 'QA Engineer'],
  ['devops', 'DevOps', 'DevOps'],
]

export default function TeamRolesPanel({ projects }) {
  const { en, L } = useT()
  const toast = useToast()
  const [users, setUsers] = useState([])
  const [selectedProj, setSelectedProj] = useState(projects[0]?.id ?? '')
  const [members, setMembers] = useState([])
  const [newUser, setNewUser] = useState({ name: '', email: '', role: 'architect' })
  const [adding, setAdding] = useState(false)
  const [assignUser, setAssignUser] = useState('')
  const [assignRole, setAssignRole] = useState('backend_dev')
  const [savingMember, setSavingMember] = useState(false)

  const loadUsers = async () => {
    try {
      const list = await api.get('/api/projects/users')
      setUsers(Array.isArray(list) ? list : [])
    } catch { /* */ }
  }

  const loadMembers = async (pid) => {
    if (!pid) return
    try {
      const list = await api.get(`/api/projects/${encodeURIComponent(pid)}/members`)
      setMembers(Array.isArray(list) ? list : [])
    } catch {
      setMembers([])
    }
  }

  useEffect(() => {
    loadUsers()
  }, [])

  useEffect(() => {
    if (!selectedProj && projects.length) setSelectedProj(projects[0].id)
  }, [projects, selectedProj])

  useEffect(() => {
    if (selectedProj) loadMembers(selectedProj)
  }, [selectedProj])

  const createUser = async (e) => {
    e.preventDefault()
    if (!newUser.name.trim()) return
    setAdding(true)
    try {
      const created = await api.post('/api/projects/users', {
        name: newUser.name.trim(),
        email: newUser.email.trim(),
        role: newUser.role,
      })
      setNewUser({ name: '', email: '', role: 'architect' })
      toast(L('Usuario creado', 'User created'), created.name)
      await loadUsers()
      setAssignUser(created.id)
    } catch (err) {
      toast(L('No se pudo crear el usuario', 'Could not create user'), err.message, true)
    } finally {
      setAdding(false)
    }
  }

  const saveMember = async (e) => {
    e.preventDefault()
    if (!selectedProj || !assignUser) return
    setSavingMember(true)
    try {
      await api.put(`/api/projects/${encodeURIComponent(selectedProj)}/members`, {
        user_id: assignUser,
        role: assignRole,
      })
      toast(L('Rol asignado', 'Role assigned'), `${assignUser} → ${assignRole}`)
      await loadMembers(selectedProj)
    } catch (err) {
      toast(L('No se pudo asignar el rol', 'Could not assign role'), err.message, true)
    } finally {
      setSavingMember(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, padding: '14px 18px' }}>
      {/* Alta rápida de usuario */}
      <form onSubmit={createUser} style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
        <input
          value={newUser.name}
          onChange={(e) => setNewUser((o) => ({ ...o, name: e.target.value }))}
          placeholder={L('Nombre del miembro…', 'Member name…')}
          style={{ ...inputStyle, flex: '1 1 150px', fontSize: 12 }}
        />
        <input
          value={newUser.email}
          onChange={(e) => setNewUser((o) => ({ ...o, email: e.target.value }))}
          placeholder={L('Correo (opcional)', 'Email (optional)')}
          style={{ ...inputStyle, flex: '1 1 170px', fontSize: 12 }}
        />
        <select
          value={newUser.role}
          onChange={(e) => setNewUser((o) => ({ ...o, role: e.target.value }))}
          style={{ ...inputStyle, width: 140, fontSize: 12 }}
        >
          {ROLE_OPTIONS.map(([val, esLbl, enLbl]) => (
            <option key={val} value={val}>{en ? enLbl : esLbl}</option>
          ))}
        </select>
        <Btn type="submit" loading={adding} style={{ padding: '6px 11px', fontSize: 12 }}>
          <Icon name="plus" size={12} stroke={2} />{L('Añadir usuario', 'Add user')}
        </Btn>
      </form>

      {/* Asignación de rol por proyecto */}
      {projects.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8, paddingTop: 8, borderTop: '1px solid var(--line)' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
            <span style={{ fontSize: 11.5, color: 'var(--muted)' }}>{L('Proyecto:', 'Project:')}</span>
            <select
              value={selectedProj}
              onChange={(e) => setSelectedProj(e.target.value)}
              style={{ ...inputStyle, width: 190, fontSize: 12 }}
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <select
              value={assignUser}
              onChange={(e) => setAssignUser(e.target.value)}
              style={{ ...inputStyle, flex: '1 1 150px', fontSize: 12 }}
            >
              <option value="">{L('Elegir usuario…', 'Select user…')}</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>{u.name} ({u.id})</option>
              ))}
            </select>
            <select
              value={assignRole}
              onChange={(e) => setAssignRole(e.target.value)}
              style={{ ...inputStyle, width: 140, fontSize: 12 }}
            >
              {ROLE_OPTIONS.map(([val, esLbl, enLbl]) => (
                <option key={val} value={val}>{en ? enLbl : esLbl}</option>
              ))}
            </select>
            <Btn type="button" onClick={saveMember} loading={savingMember} disabled={!assignUser} style={{ padding: '6px 11px', fontSize: 12 }}>
              {L('Asignar rol', 'Assign role')}
            </Btn>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {members.map((m) => (
              <span
                key={`${m.project_id}-${m.user_id}`}
                className="mono"
                style={{ fontSize: 11, padding: '3px 9px', borderRadius: 999, background: 'var(--bg)', border: '1px solid var(--line)' }}
              >
                {m.user_name || m.user_id} · <strong style={{ color: 'var(--acc)' }}>{m.role}</strong>
              </span>
            ))}
            {!members.length && (
              <span style={{ fontSize: 11.5, color: 'var(--muted)' }}>
                {L('Sin roles explícitos aún (usa perfil por defecto).', 'No explicit roles yet (using default profile).')}
              </span>
            )}
          </div>
        </div>
      )}

      <EnterpriseOnly>
        <div style={{ padding: '8px 10px', borderRadius: 8, background: 'rgba(124,124,240,.08)', border: '1px solid rgba(124,124,240,.3)', fontSize: 11.5, color: 'var(--muted)' }}>
          {L(
            'Modo Enterprise activo: SSO/OIDC (/api/enterprise/auth/sso), retención avanzada y exportación multi-tenant habilitados.',
            'Enterprise mode active: SSO/OIDC (/api/enterprise/auth/sso), advanced retention, and multi-tenant export enabled.',
          )}
        </div>
      </EnterpriseOnly>
    </div>
  )
}
