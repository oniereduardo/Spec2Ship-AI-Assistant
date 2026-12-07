import { api } from '@/core/api'

export const projectsApi = {
  list: (query = '') => api.get(`/api/projects${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/projects${path}`),
  post: (path = '', body) => api.post(`/api/projects${path}`, body),
  put: (path = '', body) => api.put(`/api/projects${path}`, body),
  patch: (path = '', body) => api.patch(`/api/projects${path}`, body),
  del: (path = '') => api.del(`/api/projects${path}`),
}
