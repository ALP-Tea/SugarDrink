import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

const checkTokenExpired = (jwt) => {
  if (!jwt) return true
  try {
    const base64Url = jwt.split('.')[1]
    if (!base64Url) return false
    const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/')
    const payload = JSON.parse(window.atob(base64))
    if (!payload.exp) return false
    return Date.now() >= payload.exp * 1000
  } catch {
    return true
  }
}

export const useUserStore = defineStore('user', () => {
  const savedToken = localStorage.getItem('token') || ''
  if (savedToken && checkTokenExpired(savedToken)) {
    localStorage.removeItem('token')
    localStorage.removeItem('userInfo')
  }

  const token = ref(localStorage.getItem('token') || '')
  const userInfo = ref(JSON.parse(localStorage.getItem('userInfo') || 'null'))

  const isLoggedIn = computed(() => !!token.value)
  const role = computed(() => userInfo.value?.role || 'guest')

  function setAuth(newToken, user) {
    token.value = newToken
    userInfo.value = user
    localStorage.setItem('token', newToken)
    localStorage.setItem('userInfo', JSON.stringify(user))
  }

  function logout() {
    token.value = ''
    userInfo.value = null
    localStorage.removeItem('token')
    localStorage.removeItem('userInfo')
  }

  return { token, userInfo, isLoggedIn, role, setAuth, logout }
})