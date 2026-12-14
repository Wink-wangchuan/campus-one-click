import { defineStore } from 'pinia'
import { login as loginApi, logout as logoutApi, me as meApi } from '@/api'
import {
  getToken,
  getUser,
  setToken,
  setUser,
  clearAuth
} from '@/utils/auth'

// 角色 → 权限点（与后端 Roles.java 保持一致，仅用于菜单显示；
// 真正的拦截永远在服务端）
const PERMISSIONS = {
  学生: [],
  辅导员: ['application:viewall', 'application:approve'],
  办事员: ['application:viewall', 'application:handle'],
  管理员: [
    'application:viewall',
    'application:approve',
    'application:handle',
    'user:manage',
    'ops:view'
  ]
}

export const useUserStore = defineStore('user', {
  state: () => ({
    recommendations: null,
    token: getToken(),
    user: getUser()
  }),
  getters: {
    role: (state) => state.user?.role || '',
    name: (state) => state.user?.name || '',
    permissions: (state) => PERMISSIONS[state.user?.role] || [],
    isStudent: (state) => state.user?.role === '学生',
    isCounselor: (state) => state.user?.role === '辅导员',
    isStaff: (state) => state.user?.role === '办事员',
    isAdmin: (state) => state.user?.role === '管理员',
    canViewAll: (state) => (PERMISSIONS[state.user?.role] || []).includes('application:viewall'),
    canApprove: (state) => (PERMISSIONS[state.user?.role] || []).includes('application:approve'),
    canHandle: (state) => (PERMISSIONS[state.user?.role] || []).includes('application:handle')
  },
  actions: {
    async doLogin(username, password) {
      const data = await loginApi({ username, password })
      this.recommendations = null
      this.token = data.token
      this.user = data.user
      setToken(data.token)
      setUser(data.user)
      return data
    },
    async refreshMe() {
      try {
        const data = await meApi()
        this.user = data.user
        setUser(data.user)
      } catch {
        // 401 由拦截器统一处理
      }
    },
    async doLogout() {
      try {
        await logoutApi()
      } catch {
        // 忽略：无状态令牌，本地清理才是关键
      }
      this.recommendations = null
      this.token = ''
      this.user = null
      clearAuth()
    },
    can(permission) {
      return this.permissions.includes(permission)
    }
  }
})
