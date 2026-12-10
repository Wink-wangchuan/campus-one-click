<template>
  <div class="shell" :class="{ collapsed }">
    <aside class="sidebar">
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
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.title }}</span>
        </el-menu-item>
      </el-menu>

      <div class="sidebar-foot">
        <div class="ai-state">
          <span class="status-dot" :class="{ down: !aiUp }"></span>
          AI 引擎{{ aiUp ? '在线' : '离线' }}
        </div>
        <span class="ver">v2.0 · 2026 ICT 创新赛</span>
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <div class="topbar-left">
          <button class="collapse-btn" @click="collapsed = !collapsed">
            <el-icon><Fold v-if="!collapsed" /><Expand v-else /></el-icon>
          </button>
          <div class="title-block">
            <h1>{{ route.meta.title || '工作台' }}</h1>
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
        <router-view />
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
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/store/user'
import { changePassword, health } from '@/api'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const user = computed(() => userStore.user || {})
const role = computed(() => userStore.role)

const collapsed = ref(false)
const aiUp = ref(false)
const today = ref('')

const applicationLabel = computed(() => {
  if (userStore.isCounselor) return '审批中心'
  if (userStore.isStaff) return '受理台'
  if (userStore.isAdmin) return '全部事项'
  return '我的事项'
})

const allMenus = computed(() => [
  { path: '/dashboard', title: '工作台', icon: 'DataBoard' },
  { path: '/assistant', title: '智能办事', icon: 'MagicStick', roles: ['学生'] },
  { path: '/services', title: '办事大厅', icon: 'Grid' },
  { path: '/applications', title: applicationLabel.value, icon: 'Tickets' },
  { path: '/chat', title: '校园问答', icon: 'ChatDotRound' },
  { path: '/knowledge', title: '办事指南', icon: 'Reading' },
  { path: '/admin/users', title: '账号审批', icon: 'UserFilled', roles: ['管理员'] },
  { path: '/admin/ops', title: '观测与评估', icon: 'Monitor', roles: ['管理员'] }
])

const menus = computed(() =>
  allMenus.value.filter((m) => !m.roles || m.roles.includes(role.value))
)

const activeMenu = computed(() => {
  // 办事大厅里也是发起事项，保持菜单高亮在“办事大厅”
  return route.path
})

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

onMounted(async () => {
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
</script>

<style scoped>
.shell {
  display: flex;
  min-height: 100dvh;
}

.sidebar {
  width: 238px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  background: linear-gradient(180deg, rgba(9, 16, 29, 0.96), rgba(6, 11, 21, 0.96));
  border-right: 1px solid var(--line);
  backdrop-filter: blur(22px);
  transition: width 0.2s ease;
  overflow: hidden;
}

.collapsed .sidebar {
  width: 76px;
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
  background: linear-gradient(140deg, #38bdf8, #22d3ee 55%, #8b5cf6);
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
  background: rgba(56, 189, 248, 0.06);
}

.role-card .role-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--accent-2);
  box-shadow: 0 0 10px rgba(34, 211, 238, 0.9);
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

.role-card span:last-child {
  font-size: 11px;
  color: var(--ink-4);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.collapsed .role-card {
  display: none;
}

.menu {
  border-right: none;
  padding: 4px 12px;
  flex: 1;
}

.menu :deep(.el-menu-item) {
  height: 44px;
  line-height: 44px;
  border-radius: 11px;
  margin-bottom: 4px;
  font-size: 13.5px;
  transition: background 0.16s ease, color 0.16s ease;
}

.menu :deep(.el-menu-item:hover) {
  background: rgba(255, 255, 255, 0.05);
}

.menu :deep(.el-menu-item.is-active) {
  background: linear-gradient(90deg, rgba(56, 189, 248, 0.2), rgba(139, 92, 246, 0.12));
  box-shadow: inset 2px 0 0 var(--accent);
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
  color: var(--accent);
  border-color: rgba(56, 189, 248, 0.4);
}

.title-block h1 {
  margin: 0;
  font-size: 16.5px;
  font-weight: 600;
  letter-spacing: 0.01em;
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
  background: linear-gradient(140deg, #38bdf8, #22d3ee);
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

@media (max-width: 760px) {
  .sidebar {
    width: 76px;
  }

  .brand-text,
  .role-card,
  .sidebar-foot,
  .menu :deep(.el-menu-item span) {
    display: none;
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
