import { api } from '@/core/api'

export const integrationsApi = {
  list: (query = '') => api.get(`/api/integrations${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/integrations${path}`),
  post: (path = '', body) => api.post(`/api/integrations${path}`, body),
  put: (path = '', body) => api.put(`/api/integrations${path}`, body),
  patch: (path = '', body) => api.patch(`/api/integrations${path}`, body),
  del: (path = '') => api.del(`/api/integrations${path}`),
}
