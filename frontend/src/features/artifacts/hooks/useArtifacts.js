import { useData } from '@/core/live'

export function useArtifacts(query = '') {
  const path = `/api/artifacts${query ? `?${query}` : ''}`
  return useData(path, ['artifact'])
}
