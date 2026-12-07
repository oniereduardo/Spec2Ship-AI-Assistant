import { api } from '@/core/api'

export const tasksApi = {
  list: (query = '') => api.get(`/api/tasks${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/tasks${path}`),
  post: (path = '', body) => api.post(`/api/tasks${path}`, body),
  put: (path = '', body) => api.put(`/api/tasks${path}`, body),
  patch: (path = '', body) => api.patch(`/api/tasks${path}`, body),
  del: (path = '') => api.del(`/api/tasks${path}`),
}
