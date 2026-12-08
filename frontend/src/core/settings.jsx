import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, setToken } from '@/core/api'
import { setCurrentLang } from '@/core/i18n'
import { setMachineOffset } from '@/shared/utils/util'

// Ajustes persistidos en ~/.ai-orchestrator/config.json (con copia local para arrancar sin backend).
const SettingsContext = createContext(null)
const CACHE = 'orchSettings'

function cached() {
  try { return JSON.parse(localStorage.getItem(CACHE) || 'null') } catch { return null }
}

export function SettingsProvider({ children, initialSettings }) {
  const [settings, setSettings] = useState(() => {
    const c = initialSettings ?? cached()
    if (c?.token) setToken(c.token)
    if (c && 'utc_offset_min' in c) setMachineOffset(c.utc_offset_min)
    if (c?.language) setCurrentLang(c.language)
    return c
  })
  const [loaded, setLoaded] = useState(!!initialSettings)

  const store = useCallback((s) => {
    setSettings(s)
    setToken(s.token)
    setMachineOffset(s.utc_offset_min)
    setCurrentLang(s.language)
    try { localStorage.setItem(CACHE, JSON.stringify({ ...s, agents_seen: undefined })) } catch { /* sin storage */ }
  }, [])

  const reload = useCallback(async () => {
    if (initialSettings) return
    try { store(await api.get('/api/settings')) } catch { /* offline: se queda la copia local */ } finally { setLoaded(true) }
  }, [store, initialSettings])
  useEffect(() => { reload() }, [reload])

  const update = useCallback(async (patch) => {
    if (patch.language) setCurrentLang(patch.language)
    setSettings((s) => ({ ...(s ?? {}), ...patch }))
    const s = await api.patch('/api/settings', patch)
    store(s)
    return s
  }, [store])

  const regenToken = useCallback(async () => {
    const { token } = await api.post('/api/settings/token', {})
    setToken(token)
    await reload()
    return token
  }, [reload])

  const value = { settings: settings ?? {}, loaded, update, reload, regenToken }
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>
}

export const useSettings = () => useContext(SettingsContext)
