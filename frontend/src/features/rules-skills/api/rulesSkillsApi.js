import { api } from '@/core/api'

export const rulesSkillsApi = {
  list: (query = '') => api.get(`/api/docs${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/docs${path}`),
  post: (path = '', body) => api.post(`/api/docs${path}`, body),
  put: (path = '', body) => api.put(`/api/docs${path}`, body),
  patch: (path = '', body) => api.patch(`/api/docs${path}`, body),
  del: (path = '') => api.del(`/api/docs${path}`),
}
