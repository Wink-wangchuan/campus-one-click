<template>
  <div class="shell" :class="{ collapsed, mobile: isMobile }" :style="{ '--role-accent': accent }">
    <aside class="sidebar" :class="{ 'mobile-open': mobileOpen }">
      <div class="brand">
        <img class="brand-mark" src="/logo.png" alt="校园办事通" />
        <span class="brand-text">
          <strong>校园办事通</strong>
          <small>ONE · CLICK · CAMPUS</small>
        </span>
      </div>

      <div class="role-card">
        <div class="role-card-head">
          <span class="role-avatar">
            <img v-if="user.avatar" :src="user.avatar" alt="" />
            <template v-else>{{ (user.name || '用').slice(0, 1) }}</template>
          </span>
          <div class="role-card-title">
            <strong>{{ user.name || '校园用户' }}</strong>
          </div>
        </div>
        <div v-if="!userStore.presenting" class="role-card-info">
          <div><span>性别</span><strong>{{ user.gender || '—' }}</strong></div>
          <div><span>{{ deptLabel }}</span><strong>{{ user.dept || '—' }}</strong></div>
          <div><span>{{ idLabel }}</span><strong>{{ user.studentNo || user.username || '—' }}</strong></div>
          <div><span>{{ classLabel }}</span><strong>{{ classValue }}</strong></div>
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
            <h1>{{ route.meta.title || '工作台' }}</h1>
          </div>
        </div>

        <div class="topbar-right">
          <Inbox v-if="isStudentRole" />
          <LocalWeather />
          <div class="clock">{{ clockText }}</div>
          <el-dropdown trigger="click" @command="onCommand">
            <div class="user-chip">
              <span class="avatar">
                <img v-if="user.avatar" :src="user.avatar" class="avatar-img" alt="" />
                <template v-else>{{ (user.name || '用').slice(0, 1) }}</template>
              </span>
              <div class="user-meta">
                <strong>{{ user.name }}</strong>
              </div>
              <el-icon><ArrowDown /></el-icon>
            </div>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="present">{{ userStore.presenting ? '退出匿名演示' : '开启匿名演示' }}</el-dropdown-item>
                <el-dropdown-item command="profile">个人中心</el-dropdown-item>
                <el-dropdown-item command="password">修改密码</el-dropdown-item>
                <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <main ref="content" class="content">
        <div v-if="userStore.presenting && route.path === '/admin/users'" class="page">匿名演示期间隐藏账号列表。可通过右上角菜单退出演示。</div>
        <router-view v-else v-slot="{ Component }">
          <transition name="page" mode="out-in">
            <component :is="Component" :key="route.path" />
          </transition>
        </router-view>
      </main>
      <nav v-if="isMobile && isStudentRole" class="dock" aria-label="快速导航">
        <router-link v-for="[path, title, icon] in dock" :key="path" :to="path">
          <el-icon><component :is="icon" /></el-icon>{{ title }}
        </router-link>
      </nav>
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
import Inbox from '@/components/Inbox.vue'
import LocalWeather from '@/components/LocalWeather.vue'
const dock = [['/dashboard','首页','House'],['/chat','问答','ChatDotRound'],['/services','办事','Grid'],
  ['/applications','进度','Tickets'],['/profile','我的','User']]
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/store/user'
import { changePassword, health } from '@/api'
import { ROLE_ACCESS } from '@/constants/access'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const user = computed(() => userStore.presenting ? { name: '演示' + userStore.role } : userStore.user || {})
const role = computed(() => userStore.role)
const access = computed(() => ROLE_ACCESS[role.value])
const accent = computed(() => access.value?.accent || '#2563eb')

const collapsed = ref(false)
const content = ref(null)
const aiUp = ref(false)
const clockText = ref('')
const isMobile = ref(false)
const mobileOpen = ref(false)

const isStudentRole = computed(() => role.value === '学生')
const deptLabel = computed(() => (isStudentRole.value ? '院系' : '部门'))
const idLabel = computed(() => (isStudentRole.value ? '学号' : '工号'))
const classLabel = computed(() => (isStudentRole.value ? '班级' : '角色'))
const classValue = computed(() =>
  isStudentRole.value ? user.value.className || '—' : role.value
)

const applicationLabel = computed(() => {
  if (userStore.isCounselor) return '审批中心'
  if (userStore.isStaff) return '受理台'
  if (userStore.isAdmin) return '全部事项'
  return '我的事项'
})

const allMenus = computed(() => [
  { group: '概览', path: '/dashboard', title: '工作台', icon: 'DataBoard' },
  { group: '概览', path: '/profile', title: '个人中心', icon: 'User' },
  { group: '办事', path: '/assistant', title: '智能办事', icon: 'Compass', roles: ['学生'] },
  { group: '办事', path: '/services', title: '办事大厅', icon: 'Grid' },
  { group: '办事', path: '/applications', title: applicationLabel.value, icon: 'Tickets' },
  { group: '办事', path: '/repair', title: '拍照报修', icon: 'Camera', roles: ['学生'] },
  { group: '办事', path: '/tickets', title: '我的工单', icon: 'Tools' },
  { group: '办事', path: '/decision', title: '资格判定', icon: 'Opportunity', roles: ['学生'] },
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
  if (command === 'present') {
    userStore.togglePresentation()
    ElMessage.info(userStore.presenting ? '已隐藏账户资料。请仅用演示数据，勿展示真实附件和自由文本。' : '已退出匿名演示')
    return
  }
  if (command === 'logout') {
    userStore.doLogout().then(() => {
      ElMessage.success('已退出登录')
      router.push('/login')
    })
  } else if (command === 'profile') {
    router.push('/profile')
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
    content.value?.scrollTo(0, 0)
  }
)

let clockTimer = null

function updateClock() {
  const now = new Date()
  const week = ['日', '一', '二', '三', '四', '五', '六'][now.getDay()]
  const date = `${now.getFullYear()}.${String(now.getMonth() + 1).padStart(2, '0')}.${String(
    now.getDate()
  ).padStart(2, '0')}`
  const time = [now.getHours(), now.getMinutes(), now.getSeconds()]
    .map((n) => String(n).padStart(2, '0'))
    .join(':')
  clockText.value = `${date} 周${week} ${time}`
}

onMounted(async () => {
  syncViewport()
  window.addEventListener('resize', syncViewport)
  updateClock()
  clockTimer = window.setInterval(updateClock, 1000)
  userStore.refreshMe()
  try {
    const data = await health()
    aiUp.value = !!data?.ai?.up
  } catch {
    aiUp.value = false
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', syncViewport)
  if (clockTimer) {
    window.clearInterval(clockTimer)
  }
})
</script>

<style scoped>
.dock { display: flex; justify-content: space-around; padding: 6px 0 calc(6px + env(safe-area-inset-bottom)); background: white; border-top: 1px solid #e3ebf6; }
.dock a { color: #576a87; flex: 1; display: grid; font-size: 11px; gap: 3px; justify-items: center; padding: 3px; }
.dock .el-icon { font-size: 19px; }
.dock .router-link-active { color: #205ae0; font-weight: 600; }

.shell {
  display: flex;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
}

.sidebar {
  width: 244px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  background: rgba(255, 255, 255, 0.76);
  border-right: 1px solid var(--line);
  backdrop-filter: blur(22px);
  transition: width 0.2s ease;
  overflow: hidden;
}

.collapsed .sidebar {
  width: 78px;
}

/* 分隔线不占布局宽度，让 Logo 和菜单共用侧栏中线。 */
.collapsed:not(.mobile) .sidebar {
  border-right: 0;
  box-shadow: inset -1px 0 var(--line);
}

.collapsed:not(.mobile) .brand {
  justify-content: center;
  padding-inline: 0;
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 22px 18px 18px;
}

.brand-mark {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: 11px;
  display: block;
  padding: 4px;
  background: #ffffff;
  border: 1px solid var(--line);
  object-fit: contain;
  box-shadow: 0 4px 12px rgba(15, 23, 42, 0.06);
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
  margin: 0 14px 14px;
  padding: 14px;
  border-radius: 14px;
  border: 1px solid var(--line);
  background: #f8fafc;
}

.role-card-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.role-avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  overflow: hidden;
  font-size: 15px;
  font-weight: 700;
  color: #ffffff;
  background: var(--role-accent);
}

.role-avatar img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.role-card-title {
  min-width: 0;
}

.role-card-title strong {
  display: block;
  font-size: 14px;
  color: var(--ink-1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.role-card-info {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.role-card-info > div {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.role-card-info span {
  font-size: 11px;
  color: var(--ink-4);
  flex-shrink: 0;
}

.role-card-info strong {
  font-size: 11.5px;
  font-weight: 500;
  color: var(--ink-2);
  text-align: right;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.collapsed .role-card {
  display: none;
}

.menu {
  border-right: none;
  padding: 0 12px;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior-y: contain;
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
  background: rgba(15, 23, 42, 0.04);
}

.menu :deep(.el-menu-item.is-active) {
  background: var(--accent-soft);
  color: var(--accent);
}

.collapsed:not(.mobile) .menu :deep(.el-menu-item) {
  justify-content: center;
  padding-inline: 0;
}

.collapsed:not(.mobile) .menu :deep(.el-menu-item .el-icon) {
  margin-inline: 0;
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
  color: var(--ink-4);
}

.collapsed .sidebar-foot {
  display: none;
}

.main {
  flex: 1;
  min-width: 0;
  min-height: 0;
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
  background: rgba(255, 255, 255, 0.76);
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
  background: #ffffff;
  color: var(--ink-3);
  cursor: pointer;
  transition: color 0.15s ease, border-color 0.15s ease;
}

.collapse-btn:hover {
  color: var(--role-accent);
  border-color: var(--role-accent);
}

.title-block h1 {
  margin: 0;
  font-size: 16.5px;
  font-weight: 600;
  letter-spacing: 0.01em;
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
  letter-spacing: 0.04em;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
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
  background: rgba(15, 23, 42, 0.04);
}

.avatar {
  width: 33px;
  height: 33px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-weight: 600;
  font-size: 14px;
  color: #ffffff;
  background: var(--role-accent);
  overflow: hidden;
}

.avatar-img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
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

.content {
  flex: 1;
  min-height: 0;
  overflow: auto;
  overscroll-behavior-y: contain;
}

/* 横屏等低高度窗口允许整个导航栏独立滚动，避免菜单被资料卡挤出视口。 */
@media (max-height: 500px) {
  .sidebar {
    overflow-y: auto;
    overscroll-behavior-y: contain;
  }

  .sidebar > * {
    flex-shrink: 0;
  }

  .menu {
    flex: none;
    overflow: visible;
  }
}

.mobile-mask {
  display: none;
}

@media (max-width: 960px) {
  .topbar-right { gap: 8px; }
  .shell:not(.collapsed) .clock { display: none; }
  .title-block { min-width: 0; }
  .title-block h1 { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  .collapse-btn, .topbar-right { flex-shrink: 0; }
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
    box-shadow: 0 0 60px rgba(15, 23, 42, 0.2);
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
    background: rgba(15, 23, 42, 0.32);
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
