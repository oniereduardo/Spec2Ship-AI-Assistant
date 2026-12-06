import { useData } from '@/core/live'

export function useSettingsPage(query = '') {
  const path = `/api/settings${query ? `?${query}` : ''}`
  return useData(path, ['settings'])
}
