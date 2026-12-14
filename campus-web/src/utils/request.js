import axios from 'axios'
import { ElMessage } from 'element-plus'
import router from '@/router'
import { getToken, clearAuth } from './auth'

// 所有请求都走同源 /api（开发时由 Vite 代理到 Java 8094）
const service = axios.create({
  baseURL: '/api',
  timeout: 130000
})

service.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

let handlingUnauthorized = false

service.interceptors.response.use(
  (response) => {
    if (response.config.responseType === 'blob') {
      return response
    }
    const res = response.data
    // AI 代理接口直接返回 Python 的原始 JSON（没有统一 code 字段）
    if (res === null || typeof res !== 'object' || !('code' in res)) {
      return res
    }
    if (res.code === 200) {
      return res.data
    }
    ElMessage.error(res.message || '操作失败')
    return Promise.reject(res)
  },
  (error) => {
    if (axios.isCancel(error)) return Promise.reject(error)
    const status = error.response?.status
    if (status === 401) {
      if (!handlingUnauthorized) {
        handlingUnauthorized = true
        ElMessage.error('登录已失效，请重新登录')
        clearAuth()
        router.push('/login').finally(() => {
          setTimeout(() => {
            handlingUnauthorized = false
          }, 1000)
        })
      }
    } else if (error.config?.silent) {
      return Promise.reject(error)
    } else if (status === 403) {
      ElMessage.error('无权限访问该资源')
    } else {
      const msg = error.response?.data?.message || error.response?.data?.error || error.message
      ElMessage.error(msg || '网络异常')
    }
    return Promise.reject(error)
  }
)

export default service
