<template>
  <div class="shell" :class="{ collapsed, mobile: isMobile }" :style="{ '--role-accent': accent }">
    <aside class="sidebar" :class="{ 'mobile-open': mobileOpen }">
      <div class="brand">
        <span class="brand-mark">办</span>
        <span class="brand-text">
          <strong>校园办事通</strong>
          <small>ONE · CLICK · CAMPUS</small>
        </span>
      </div>

      <div class="role-card">
        <span class="role-dot"></span>
        <div>
          <strong>{{ role }}</strong>
          <span>{{ user.dept || '校园用户' }}</span>
          <em>{{ access?.modules.length || 0 }} 模块 · {{ access?.permissions.length || 0 }} 权限点</em>
        </div>
      </div>

      <el-menu
        :default-active="activeMenu"
        router
        class="menu"
        background-color="transparent"
        text-color="#8ba0bf"
        active-text-color="#e9f1ff"
      >
        <el-menu-item-group v-for="group in menuGroups" :key="group.label">
          <template #title>
            <span class="menu-group-title">{{ group.label }}</span>
          </template>
          <el-menu-item v-for="item in group.items" :key="item.path" :index="item.path">
            <el-icon><component :is="item.icon" /></el-icon>
            <span>{{ item.title }}</span>
          </el-menu-item>
        </el-menu-item-group>
      </el-menu>

      <div class="sidebar-foot">
        <div class="ai-state">
          <span class="status-dot" :class="{ down: !aiUp }"></span>
          AI 引擎{{ aiUp ? '在线' : '离线' }}
        </div>
        <span class="ver">v2.1 · 2026 ICT 创新赛</span>
      </div>
    </aside>

    <div v-if="mobileOpen" class="mobile-mask" @click="mobileOpen = false"></div>

    <div class="main">
      <header class="topbar">
        <div class="topbar-left">
          <button class="collapse-btn" @click="toggleSidebar">
            <el-icon v-if="isMobile"><Menu /></el-icon>
            <el-icon v-else><Fold v-if="!collapsed" /><Expand v-else /></el-icon>
          </button>
          <div class="title-block">
            <div class="title-row">
              <h1>{{ route.meta.title || '工作台' }}</h1>
              <span class="role-badge">{{ role }}</span>
            </div>
            <p>{{ role }}视角 · {{ user.name }}</p>
          </div>
        </div>

        <div class="topbar-right">
          <div class="clock">{{ today }}</div>
          <el-dropdown trigger="click" @command="onCommand">
            <div class="user-chip">
              <span class="avatar">{{ (user.name || '用').slice(0, 1) }}</span>
              <div class="user-meta">
                <strong>{{ user.name }}</strong>
                <span>{{ role }}</span>
              </div>
              <el-icon><ArrowDown /></el-icon>
            </div>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="password">修改密码</el-dropdown-item>
                <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <main class="content">
        <router-view v-slot="{ Component }">
          <transition name="page" mode="out-in">
            <component :is="Component" :key="route.path" />
          </transition>
        </router-view>
      </main>
    </div>

    <el-dialog v-model="passwordVisible" title="修改密码" width="420px">
      <el-form
        ref="passwordFormRef"
        :model="passwordForm"
        :rules="passwordRules"
        label-position="top"
      >
        <el-form-item label="原密码" prop="oldPassword">
          <el-input v-model="passwordForm.oldPassword" type="password" show-password />
        </el-form-item>
        <el-form-item label="新密码" prop="newPassword">
          <el-input v-model="passwordForm.newPassword" type="password" show-password />
        </el-form-item>
        <el-form-item label="确认新密码" prop="confirm">
          <el-input v-model="passwordForm.confirm" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="passwordVisible = false">取消</el-button>
        <el-button type="primary" :loading="passwordSaving" @click="savePassword">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/store/user'
import { changePassword, health } from '@/api'
import { ROLE_ACCESS } from '@/constants/access'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const user = computed(() => userStore.user || {})
const role = computed(() => userStore.role)
const access = computed(() => ROLE_ACCESS[role.value])
const accent = computed(() => access.value?.accent || '#38bdf8')

const collapsed = ref(false)
const aiUp = ref(false)
const today = ref('')
const isMobile = ref(false)
const mobileOpen = ref(false)

const applicationLabel = computed(() => {
  if (userStore.isCounselor) return '审批中心'
  if (userStore.isStaff) return '受理台'
  if (userStore.isAdmin) return '全部事项'
  return '我的事项'
})

const allMenus = computed(() => [
  { group: '概览', path: '/dashboard', title: '工作台', icon: 'DataBoard' },
  { group: '办事', path: '/assistant', title: '智能办事', icon: 'MagicStick', roles: ['学生'] },
  { group: '办事', path: '/services', title: '办事大厅', icon: 'Grid' },
  { group: '办事', path: '/applications', title: applicationLabel.value, icon: 'Tickets' },
  { group: '智能', path: '/chat', title: '校园问答', icon: 'ChatDotRound' },
  { group: '智能', path: '/knowledge', title: '办事指南', icon: 'Reading' },
  { group: '治理', path: '/admin/users', title: '账号审批', icon: 'UserFilled', roles: ['管理员'] },
  { group: '治理', path: '/admin/roles', title: '角色与权限', icon: 'Key', roles: ['管理员'] },
  { group: '治理', path: '/admin/ops', title: '观测与评估', icon: 'Monitor', roles: ['管理员'] }
])

const menuGroups = computed(() => {
  const order = ['概览', '办事', '智能', '治理']
  const visible = allMenus.value.filter((m) => !m.roles || m.roles.includes(role.value))
  return order
    .map((label) => ({ label, items: visible.filter((m) => m.group === label) }))
    .filter((g) => g.items.length)
})

const activeMenu = computed(() => route.path)

const passwordVisible = ref(false)
const passwordSaving = ref(false)
const passwordFormRef = ref()
const passwordForm = ref({ oldPassword: '', newPassword: '', confirm: '' })

const passwordRules = {
  oldPassword: [{ required: true, message: '请输入原密码', trigger: 'blur' }],
  newPassword: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 6, max: 64, message: '新密码需为 6-64 位', trigger: 'blur' }
  ],
  confirm: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    {
      validator: (rule, value, callback) =>
        value === passwordForm.value.newPassword
          ? callback()
          : callback(new Error('两次输入的密码不一致')),
      trigger: 'blur'
    }
  ]
}

function toggleSidebar() {
  if (isMobile.value) {
    mobileOpen.value = !mobileOpen.value
  } else {
    collapsed.value = !collapsed.value
  }
}

function syncViewport() {
  const mobile = window.matchMedia('(max-width: 760px)').matches
  isMobile.value = mobile
  if (!mobile) mobileOpen.value = false
}

function onCommand(command) {
  if (command === 'logout') {
    userStore.doLogout().then(() => {
      ElMessage.success('已退出登录')
      router.push('/login')
    })
  } else if (command === 'password') {
    passwordForm.value = { oldPassword: '', newPassword: '', confirm: '' }
    passwordVisible.value = true
  }
}

function savePassword() {
  passwordFormRef.value.validate(async (valid) => {
    if (!valid) return
    passwordSaving.value = true
    try {
      await changePassword({
        oldPassword: passwordForm.value.oldPassword,
        newPassword: passwordForm.value.newPassword
      })
      ElMessage.success('密码已修改，请重新登录')
      passwordVisible.value = false
      await userStore.doLogout()
      router.push('/login')
    } catch {
      // 拦截器已提示
    } finally {
      passwordSaving.value = false
    }
  })
}

watch(
  () => route.path,
  () => {
    mobileOpen.value = false
  }
)

onMounted(async () => {
  syncViewport()
  window.addEventListener('resize', syncViewport)
  const now = new Date()
  today.value = `${now.getFullYear()}.${String(now.getMonth() + 1).padStart(2, '0')}.${String(
    now.getDate()
  ).padStart(2, '0')}`
  try {
    const data = await health()
    aiUp.value = !!data?.ai?.up
  } catch {
    aiUp.value = false
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', syncViewport)
})
</script>

<style scoped>
.shell {
  display: flex;
  min-height: 100dvh;
}

.sidebar {
  width: 244px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, rgba(9, 16, 29, 0.97), rgba(6, 11, 21, 0.97));
  border-right: 1px solid var(--line);
  backdrop-filter: blur(22px);
  transition: width 0.2s ease;
  overflow: hidden;
}

.collapsed .sidebar {
  width: 78px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 22px 18px 18px;
}

.brand-mark {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  border-radius: 11px;
  display: grid;
  place-items: center;
  font-size: 17px;
  font-weight: 700;
  color: #04121f;
  background: linear-gradient(140deg, #38bdf8, #22d3ee 55%, var(--role-accent));
  box-shadow: 0 8px 22px rgba(34, 211, 238, 0.3);
}

.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.25;
  white-space: nowrap;
}

.brand-text strong {
  font-size: 15.5px;
  color: var(--ink-1);
  letter-spacing: 0.02em;
}

.brand-text small {
  font-size: 8.5px;
  letter-spacing: 0.16em;
  color: var(--ink-4);
}

.collapsed .brand-text {
  display: none;
}

.role-card {
  margin: 0 14px 12px;
  padding: 10px 12px;
  display: flex;
  align-items: center;
  gap: 10px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: color-mix(in srgb, var(--role-accent) 8%, transparent);
}

.role-card .role-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--role-accent);
  box-shadow: 0 0 10px var(--role-accent);
  flex-shrink: 0;
}

.role-card div {
  display: flex;
  flex-direction: column;
  line-height: 1.35;
  min-width: 0;
}

.role-card strong {
  font-size: 12.5px;
  color: var(--ink-1);
}

.role-card span {
  font-size: 11px;
  color: var(--ink-4);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.role-card em {
  margin-top: 2px;
  font-style: normal;
  font-size: 10px;
  color: var(--role-accent);
  opacity: 0.9;
}

.collapsed .role-card {
  display: none;
}

.menu {
  border-right: none;
  padding: 0 12px;
  flex: 1;
  overflow-y: auto;
}

.menu :deep(.el-menu-item-group__title) {
  padding: 12px 10px 6px;
}

.menu-group-title {
  font-size: 10px;
  letter-spacing: 0.14em;
  color: var(--ink-4);
  text-transform: uppercase;
}

.collapsed .menu :deep(.el-menu-item-group__title) {
  display: none;
}

.menu :deep(.el-menu-item) {
  height: 42px;
  line-height: 42px;
  border-radius: 10px;
  margin-bottom: 3px;
  font-size: 13.5px;
  transition: background 0.16s ease, color 0.16s ease;
}

.menu :deep(.el-menu-item:hover) {
  background: rgba(255, 255, 255, 0.05);
}

.menu :deep(.el-menu-item.is-active) {
  background: color-mix(in srgb, var(--role-accent) 16%, transparent);
  box-shadow: inset 2px 0 0 var(--role-accent);
  color: var(--ink-1);
}

.collapsed .menu :deep(.el-menu-item span) {
  display: none;
}

.sidebar-foot {
  padding: 14px 20px 20px;
  font-size: 11.5px;
  color: var(--ink-4);
  white-space: nowrap;
}

.ai-state {
  display: flex;
  align-items: center;
}

.sidebar-foot .ver {
  display: block;
  margin-top: 7px;
  font-size: 10px;
  color: #4c5f7c;
}

.collapsed .sidebar-foot {
  display: none;
}

.main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.topbar {
  height: 66px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  background: rgba(8, 14, 25, 0.68);
  border-bottom: 1px solid var(--line);
  backdrop-filter: blur(18px);
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.collapse-btn {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: 9px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.03);
  color: var(--ink-3);
  cursor: pointer;
  transition: color 0.15s ease, border-color 0.15s ease;
}

.collapse-btn:hover {
  color: var(--role-accent);
  border-color: var(--role-accent);
}

.title-row {
  display: flex;
  align-items: center;
  gap: 9px;
}

.title-block h1 {
  margin: 0;
  font-size: 16.5px;
  font-weight: 600;
  letter-spacing: 0.01em;
}

.role-badge {
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 10.5px;
  color: var(--role-accent);
  border: 1px solid color-mix(in srgb, var(--role-accent) 40%, transparent);
  background: color-mix(in srgb, var(--role-accent) 10%, transparent);
}

.title-block p {
  margin: 3px 0 0;
  font-size: 11.5px;
  color: var(--ink-4);
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.clock {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
  color: var(--ink-4);
  letter-spacing: 0.06em;
}

.user-chip {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  padding: 5px 8px;
  border-radius: 11px;
  transition: background 0.15s ease;
}

.user-chip:hover {
  background: rgba(255, 255, 255, 0.05);
}

.avatar {
  width: 33px;
  height: 33px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-weight: 600;
  font-size: 14px;
  color: #04121f;
  background: linear-gradient(140deg, var(--role-accent), #22d3ee);
}

.user-meta {
  display: flex;
  flex-direction: column;
  line-height: 1.25;
}

.user-meta strong {
  font-size: 13px;
  color: var(--ink-1);
}

.user-meta span {
  font-size: 11px;
  color: var(--ink-4);
}

.content {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.mobile-mask {
  display: none;
}

@media (max-width: 760px) {
  .sidebar {
    position: fixed;
    left: 0;
    top: 0;
    bottom: 0;
    z-index: 60;
    width: 250px;
    transform: translateX(-100%);
    transition: transform 0.24s ease;
    box-shadow: 0 0 60px rgba(0, 0, 0, 0.6);
  }

  .sidebar.mobile-open {
    transform: none;
  }

  .collapsed .sidebar {
    width: 250px;
  }

  .collapsed .brand-text,
  .collapsed .role-card,
  .collapsed .sidebar-foot,
  .collapsed .menu :deep(.el-menu-item span) {
    display: flex;
  }

  .collapsed .brand-text {
    display: flex;
  }

  .collapsed .menu :deep(.el-menu-item span) {
    display: inline;
  }

  .mobile-mask {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 50;
    background: rgba(2, 5, 10, 0.6);
    backdrop-filter: blur(2px);
  }

  .topbar {
    padding: 0 14px;
  }

  .clock,
  .user-meta {
    display: none;
  }
}
</style>
