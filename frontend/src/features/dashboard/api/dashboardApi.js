import { api } from '@/core/api'

export const dashboardApi = {
  list: (query = '') => api.get(`/api/dashboard${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/dashboard${path}`),
  post: (path = '', body) => api.post(`/api/dashboard${path}`, body),
  put: (path = '', body) => api.put(`/api/dashboard${path}`, body),
  patch: (path = '', body) => api.patch(`/api/dashboard${path}`, body),
  del: (path = '') => api.del(`/api/dashboard${path}`),
}
