import { useData } from '@/core/live'

export function useTasks(query = '') {
  const path = `/api/tasks${query ? `?${query}` : ''}`
  return useData(path, ['task'])
}
