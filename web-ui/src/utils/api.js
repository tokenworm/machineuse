import axios from 'axios'

// Create axios instance with base configuration
const api = axios.create({
  baseURL: '/api',
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json'
  }
})

// Request interceptor
api.interceptors.request.use(
  (config) => {
    // Add any auth headers or request modifications here
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// Response interceptor
api.interceptors.response.use(
  (response) => {
    return response.data
  },
  (error) => {
    // Handle common errors
    if (error.response?.status === 401) {
      // Handle unauthorized
      console.error('Unauthorized access')
    } else if (error.response?.status >= 500) {
      // Handle server errors
      console.error('Server error:', error.response.data)
    }
    return Promise.reject(error)
  }
)

// API endpoints
export const machineUseAPI = {
  // System Health
  health: () => api.get('/health'),

  // Instance Management
  instances: {
    list: () => api.get('/instances'),
    create: (config) => api.post('/instances', config),
    get: (id) => api.get(`/instances/${id}`),
    delete: (id) => api.delete(`/instances/${id}`),
    start: (id) => api.post(`/instances/${id}/start`),
    stop: (id) => api.post(`/instances/${id}/stop`),
    snapshot: (id) => api.post(`/instances/${id}/snapshot`),
    revive: (id, snapshotId) => api.post(`/instances/${id}/revive`, { snapshot_id: snapshotId })
  },

  // Node Management
  nodes: {
    list: () => api.get('/nodes'),
    get: (id) => api.get(`/nodes/${id}`),
    metrics: (id, hours = 24) => api.get(`/nodes/${id}/metrics?hours=${hours}`)
  },

  // Metrics & Analytics
  metrics: {
    cluster: (hours = 24) => api.get(`/metrics/cluster?hours=${hours}`),
    node: (nodeId, hours = 24) => api.get(`/metrics/nodes/${nodeId}?hours=${hours}`),
    instance: (instanceId, hours = 24) => api.get(`/metrics/instances/${instanceId}?hours=${hours}`),
    timeSeries: (params) => api.get('/metrics/time-series', { params }),
    topConsumers: (metric, limit = 10, hours = 24) =>
      api.get(`/metrics/top-consumers?metric=${metric}&limit=${limit}&hours=${hours}`)
  },

  // Snapshot Management
  snapshots: {
    list: (instanceId) => api.get(`/snapshots?instance_id=${instanceId}`),
    get: (id) => api.get(`/snapshots/${id}`),
    delete: (id) => api.delete(`/snapshots/${id}`),
    cleanup: (maxAge) => api.post('/snapshots/cleanup', { max_age_days: maxAge })
  },

  // Configuration
  config: {
    get: () => api.get('/config'),
    update: (config) => api.put('/config', config),
    validate: (config) => api.post('/config/validate', config)
  }
}

export default api