import { api } from '@/core/api'

export const agentsApi = {
  list: (query = '') => api.get(`/api/agents${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/agents${path}`),
  post: (path = '', body) => api.post(`/api/agents${path}`, body),
  put: (path = '', body) => api.put(`/api/agents${path}`, body),
  patch: (path = '', body) => api.patch(`/api/agents${path}`, body),
  del: (path = '') => api.del(`/api/agents${path}`),
}
