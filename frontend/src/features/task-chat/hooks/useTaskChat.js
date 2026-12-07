import { useData } from '@/core/live'

export function useTaskChat(query = '') {
  const path = `/api/messages${query ? `?${query}` : ''}`
  return useData(path, ['message'])
}
