import { useData } from '@/core/live'

export function useActions(query = '') {
  const path = `/api/custom-actions${query ? `?${query}` : ''}`
  return useData(path, ['action'])
}
