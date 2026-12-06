import { useData } from '@/core/live'

export function useProjects(query = '') {
  const path = `/api/projects${query ? `?${query}` : ''}`
  return useData(path, ['project'])
}
