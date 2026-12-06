import { useData } from '@/core/live'

export function useRulesSkills(query = '') {
  const path = `/api/docs${query ? `?${query}` : ''}`
  return useData(path, ['doc', 'skill'])
}
