import axios from 'axios'
import { ElMessage } from 'element-plus'

const FIELD_LABEL_MAP = {
  user_id: '使用者帳號',
  password: '密碼',
  email: '信箱',
  role: '身分',
  product_name: '飲品名稱',
  sell_price: '價格',
  categories: '分類',
  score: '評分',
  comment: '評論內容'
}

const extractErrorMessage = (error) => {
  const data = error?.response?.data
  const detail = data?.detail

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (!item || typeof item !== 'object') return String(item || '')
        const loc = Array.isArray(item.loc) ? item.loc : []
        const rawField = loc[loc.length - 1]
        const fieldLabel = FIELD_LABEL_MAP[rawField] || rawField || '欄位'

        if (item.type === 'string_too_short' && item.ctx?.min_length) {
          return `${fieldLabel}至少需要 ${item.ctx.min_length} 個字元`
        }
        if (item.type === 'string_too_long' && item.ctx?.max_length) {
          return `${fieldLabel}不可超過 ${item.ctx.max_length} 個字元`
        }
        if (item.type === 'missing') {
          return `請填寫${fieldLabel}`
        }
        return item.msg || `${fieldLabel}格式不正確`
      })
      .filter(Boolean)

    if (messages.length) {
      return messages.join('；')
    }
  }

  if (typeof detail === 'string' && detail.trim()) {
    return detail.trim()
  }

  if (typeof data?.message === 'string' && data.message.trim()) {
    return data.message.trim()
  }

  if (typeof error?.message === 'string' && error.message.trim()) {
    return error.message.trim()
  }

  return '伺服器連線異常'
}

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
      ElMessage.error(extractErrorMessage(error))
    }
    return Promise.reject(error)
  }
)

export default request