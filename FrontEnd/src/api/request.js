import axios from 'axios'
import { ElMessage } from 'element-plus'

const request = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1',
  timeout: 8000
})

request.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => Promise.reject(error)
)

request.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const skipToast = Boolean(error.config?.silentError)
    if (!skipToast) {
      const msg = error.response?.data?.detail || '伺服器連線異常'
      ElMessage.error(msg)
    }
    return Promise.reject(error)
  }
)

export default request