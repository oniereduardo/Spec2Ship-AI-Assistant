import { api } from '@/core/api'

export const actionsApi = {
  list: (query = '') => api.get(`/api/custom-actions${query ? `?${query}` : ''}`),
  get: (path = '') => api.get(`/api/custom-actions${path}`),
  post: (path = '', body) => api.post(`/api/custom-actions${path}`, body),
  put: (path = '', body) => api.put(`/api/custom-actions${path}`, body),
  patch: (path = '', body) => api.patch(`/api/custom-actions${path}`, body),
  del: (path = '') => api.del(`/api/custom-actions${path}`),
}
