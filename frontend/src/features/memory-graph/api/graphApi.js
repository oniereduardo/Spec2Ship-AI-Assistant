import { api } from '@/core/api'

export const graphApi = {
  list: (query = '') => api.get(`/api/graph${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/graph${path}`),
  post: (path = '', body) => api.post(`/api/graph${path}`, body),
  put: (path = '', body) => api.put(`/api/graph${path}`, body),
  patch: (path = '', body) => api.patch(`/api/graph${path}`, body),
  del: (path = '') => api.del(`/api/graph${path}`),
}
