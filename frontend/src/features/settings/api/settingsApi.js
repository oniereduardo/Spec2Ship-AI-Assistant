import { api } from '@/core/api'

export const settingsApi = {
  list: (query = '') => api.get(`/api/settings${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/settings${path}`),
  post: (path = '', body) => api.post(`/api/settings${path}`, body),
  put: (path = '', body) => api.put(`/api/settings${path}`, body),
  patch: (path = '', body) => api.patch(`/api/settings${path}`, body),
  del: (path = '') => api.del(`/api/settings${path}`),
}
