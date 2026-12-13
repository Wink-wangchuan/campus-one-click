import { createRouter, createWebHistory } from 'vue-router'
import { getToken, getUser } from '@/utils/auth'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/login/index.vue'),
    meta: { title: '登录' }
  },
  {
    path: '/register',
    name: 'Register',
    component: () => import('@/views/register/index.vue'),
    meta: { title: '注册账号' }
  },
  {
    path: '/forgot',
    name: 'Forgot',
    component: () => import('@/views/forgot/index.vue'),
    meta: { title: '找回密码' }
  },
  {
    path: '/',
    component: () => import('@/layout/index.vue'),
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('@/views/dashboard/index.vue'),
        meta: { title: '工作台' }
      },
      {
        path: 'profile',
        name: 'Profile',
        component: () => import('@/views/profile/index.vue'),
        meta: { title: '个人中心' }
      },
      {
        path: 'assistant',
        name: 'Assistant',
        component: () => import('@/views/assistant/index.vue'),
        meta: { title: '智能办事', roles: ['学生'] }
      },
      {
        path: 'services',
        name: 'Services',
        component: () => import('@/views/services/index.vue'),
        meta: { title: '办事大厅' }
      },
      {
        path: 'applications',
        name: 'Applications',
        component: () => import('@/views/applications/index.vue'),
        meta: { title: '事项中心' }
      },
      {
        path: 'chat',
        name: 'Chat',
        component: () => import('@/views/chat/index.vue'),
        meta: { title: '校园问答' }
      },
      {
        path: 'repair',
        name: 'Repair',
        component: () => import('@/views/repair/index.vue'),
        meta: { title: '拍照报修', roles: ['学生'] }
      },
      {
        path: 'tickets',
        name: 'Tickets',
        component: () => import('@/views/tickets/index.vue'),
        meta: { title: '我的工单' }
      },
      {
        path: 'decision',
        name: 'Decision',
        component: () => import('@/views/decision/index.vue'),
        meta: { title: '资格判定', roles: ['学生'] }
      },
      {
        path: 'knowledge',
        name: 'Knowledge',
        component: () => import('@/views/knowledge/index.vue'),
        meta: { title: '办事指南' }
      },
      {
        path: 'admin/users',
        name: 'AdminUsers',
        component: () => import('@/views/admin/users.vue'),
        meta: { title: '账号审批', roles: ['管理员'] }
      },
      {
        path: 'admin/roles',
        name: 'AdminRoles',
        component: () => import('@/views/admin/roles.vue'),
        meta: { title: '角色与权限', roles: ['管理员'] }
      },
      {
        path: 'admin/ops',
        name: 'AdminOps',
        component: () => import('@/views/admin/ops.vue'),
        meta: { title: '观测与评估', roles: ['管理员'] }
      }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' }
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 })
})

router.beforeEach((to) => {
  const token = getToken()
  document.title = `${to.meta.title || '工作台'} · 校园办事通`

  const guestPages = ['/login', '/register', '/forgot']
  if (!token && !guestPages.includes(to.path)) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (token && guestPages.includes(to.path)) {
    return { path: '/dashboard' }
  }
  // 角色页在前端先挡一层，服务端仍会再次校验
  const roles = to.meta.roles
  if (roles && roles.length) {
    const user = getUser()
    if (!user || !roles.includes(user.role)) {
      return { path: '/dashboard' }
    }
  }
  return true
})

export default router
