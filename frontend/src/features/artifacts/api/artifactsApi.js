import { api } from '@/core/api'

export const artifactsApi = {
  list: (query = '') => api.get(`/api/artifacts${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/artifacts${path}`),
  post: (path = '', body) => api.post(`/api/artifacts${path}`, body),
  put: (path = '', body) => api.put(`/api/artifacts${path}`, body),
  patch: (path = '', body) => api.patch(`/api/artifacts${path}`, body),
  del: (path = '') => api.del(`/api/artifacts${path}`),
}
