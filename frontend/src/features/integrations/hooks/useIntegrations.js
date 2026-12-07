import { useData } from '@/core/live'

export function useIntegrations(query = '') {
  const path = `/api/integrations${query ? `?${query}` : ''}`
  return useData(path, ['integration', 'mcp'])
}
