import { useData } from '@/core/live'

export function useGraph(query = '') {
  const path = `/api/graph${query ? `?${query}` : ''}`
  return useData(path, ['graph'])
}
