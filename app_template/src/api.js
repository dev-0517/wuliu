import axios from 'axios'

const api = axios.create({ baseURL: '/api', timeout: 20000 })

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('app_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (res) => res.data,
  (err) => {
    const status = err.response?.status
    const detail = err.response?.data?.detail
    const banned = status === 403 && /停用|黑名单/.test(detail || '')
    if (status === 401 || banned) {
      // 401 未登录 / 账号被停用或加入黑名单：清除登录态并退出
      localStorage.removeItem('app_token')
      localStorage.removeItem('app_user')
      location.hash = '#/login'
      if (banned) alert(detail)
    }
    return Promise.reject(new Error(detail || err.message || '请求失败'))
  }
)

export default api
