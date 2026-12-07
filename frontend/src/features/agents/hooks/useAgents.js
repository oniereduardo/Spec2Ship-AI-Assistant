import { useData } from '@/core/live'

export function useAgents(query = '') {
  const path = `/api/agents${query ? `?${query}` : ''}`
  return useData(path, ['agent', 'settings'])
}
