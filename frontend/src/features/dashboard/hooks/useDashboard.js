import { useData } from '@/core/live'

export function useDashboard(query = '') {
  const path = `/api/dashboard${query ? `?${query}` : ''}`
  return useData(path, ['task', 'project', 'agent'])
}
