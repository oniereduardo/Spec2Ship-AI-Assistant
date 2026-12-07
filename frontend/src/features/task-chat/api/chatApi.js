import { api } from '@/core/api'

export const chatApi = {
  list: (query = '') => api.get(`/api/messages${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/messages${path}`),
  post: (path = '', body) => api.post(`/api/messages${path}`, body),
  put: (path = '', body) => api.put(`/api/messages${path}`, body),
  patch: (path = '', body) => api.patch(`/api/messages${path}`, body),
  del: (path = '') => api.del(`/api/messages${path}`),
}
