import axios from 'axios'
import { useAuthStore } from '../store/authStore'

const api = axios.create({ baseURL: '/api' })

api.interceptors.request.use(cfg => {
  const token = useAuthStore.getState().token
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

api.interceptors.response.use(
  r => r,
  err => {
    if (err.response?.status === 401) useAuthStore.getState().logout()
    return Promise.reject(err)
  }
)

export const login = (email, password, company) =>
  api.post('/auth/login', { email, password, company }).then(r => r.data)

export const fetchTrend = (query, company, metric, yearFrom, yearTo) =>
  api.post('/intelligence/trend', {
    query, company, metric,
    year_from: yearFrom,
    year_to:   yearTo,
  }).then(r => r.data)

export const fetchPeer = (query, companies, metric) =>
  api.post('/intelligence/peer', { query, companies, metric }).then(r => r.data)

export const fetchPivot = (query, company) =>
  api.post('/intelligence/pivot', { query, company }).then(r => r.data)

export const sendChat = (messages, company) =>
  api.post('/chat', { messages, company }).then(r => r.data)

export const fetchGraph = (company) =>
  api.get(`/graph/${company}`).then(r => r.data)

export const fetchStats = (company) =>
  api.get(`/stats/${company}`).then(r => r.data)

export default api
