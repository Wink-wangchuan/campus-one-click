<template>
  <div class="page">
    <section class="hero">
      <div class="hero-left">
        <p class="hero-eyebrow">{{ greeting }} · {{ role }}</p>
        <h1>{{ user.name }}，今天要办点什么？</h1>
        <p class="hero-sub">
          {{ heroSub }}
        </p>
        <div class="hero-actions">
          <el-button v-if="isStudent" type="primary" @click="router.push('/assistant')">
            <el-icon><MagicStick /></el-icon> 一句话办事
          </el-button>
          <el-button @click="router.push('/services')">浏览办事大厅</el-button>
        </div>
      </div>
      <div class="hero-right">
        <div class="ai-pill">
          <span class="status-dot" :class="{ down: !stats.ai?.up }"></span>
          智能引擎{{ stats.ai?.up ? '在线' : '离线' }}
        </div>
        <div class="hero-num">
          <span>{{ stats.services ?? '—' }}</span>
          <small>可办事项</small>
        </div>
      </div>
    </section>

    <section class="stat-grid">
      <div v-for="card in statCards" :key="card.label" class="stat-card" :class="{ accent: card.accent }">
        <div class="label">{{ card.label }}</div>
        <div class="value">{{ card.value }}</div>
        <div class="hint">{{ card.hint }}</div>
        <el-icon class="spark"><component :is="card.icon" /></el-icon>
      </div>
    </section>

    <section class="access-card" :style="{ '--role-accent': access?.accent || '#38bdf8' }">
      <div class="access-head">
        <div>
          <p class="access-eyebrow">ROLE ACCESS</p>
          <h2>{{ role }}可用模块</h2>
        </div>
        <span class="access-scope">数据范围 · {{ access?.scope }}</span>
      </div>
      <div class="access-modules">
        <span v-for="m in access?.modules || []" :key="m" class="module-chip">{{ m }}</span>
      </div>
      <div class="access-perms">
        <span class="perm-label">权限点</span>
        <span v-for="p in access?.permissions || []" :key="p.key" class="perm-chip">
          <code>{{ p.key }}</code>{{ p.label }}
        </span>
        <span v-if="!(access?.permissions || []).length" class="perm-chip none">
          无额外管理权限，仅可发起与查看本人事项
        </span>
      </div>
    </section>

    <div class="dash-grid">
      <section class="card recent">
        <div class="card-title">
          <h2>{{ isStudent ? '最近办理' : '最近事项' }}</h2>
          <el-button text type="primary" @click="router.push('/applications')">查看全部</el-button>
        </div>
        <div v-if="recent.length" class="recent-list">
          <div
            v-for="item in recent"
            :key="item.appNo"
            class="recent-row"
            @click="router.push('/applications')"
          >
            <span class="row-icon"><el-icon><Document /></el-icon></span>
            <div class="row-main">
              <strong>{{ item.serviceName }}</strong>
              <span>{{ item.appNo }} · {{ item.ownerName }} · {{ item.createdAt }}</span>
            </div>
            <span class="tag" :class="statusClass(item.status)">{{ item.status }}</span>
          </div>
        </div>
        <div v-else class="empty">还没有事项记录，去办事大厅发起第一件吧</div>
      </section>

      <aside class="side">
        <section class="card">
          <div class="card-title"><h2>快捷入口</h2></div>
          <div class="quick-list">
            <div
              v-for="entry in quickEntries"
              :key="entry.path"
              class="quick-card"
              @click="router.push(entry.path)"
            >
              <span class="icon"><el-icon><component :is="entry.icon" /></el-icon></span>
              <div>
                <strong>{{ entry.title }}</strong>
                <span>{{ entry.desc }}</span>
              </div>
            </div>
          </div>
        </section>

        <section class="card flow-card">
          <div class="card-title"><h2>办事流程</h2></div>
          <div class="flow-steps">
            <div v-for="(step, i) in flowSteps" :key="step" class="flow-step">
              <span class="step-idx">{{ String(i + 1).padStart(2, '0') }}</span>
              <span>{{ step }}</span>
            </div>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getStats } from '@/api'
import { useUserStore } from '@/store/user'
import { ROLE_ACCESS } from '@/constants/access'

const router = useRouter()
const userStore = useUserStore()
const user = computed(() => userStore.user || {})
const role = computed(() => userStore.role)
const isStudent = computed(() => userStore.isStudent)
const access = computed(() => ROLE_ACCESS[role.value])

const stats = ref({})
const recent = ref([])

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 11) return '早上好'
  if (hour < 14) return '中午好'
  if (hour < 18) return '下午好'
  return '晚上好'
})

const heroSub = computed(() => {
  if (userStore.isStudent) return '说出你要办的事，系统自动匹配事项、带出表单和材料清单。'
  if (userStore.isCounselor) return '待审批事项已按提交时间排好，审批后自动流转到办事员。'
  if (userStore.isStaff) return '办理中的事项都在受理台，办结后申请人会收到结果。'
  return '全局可见所有事项、账号与模型运行情况。'
})

const byStatus = computed(() => stats.value.by_status || {})

const statCards = computed(() => {
  if (userStore.isStudent) {
    return [
      { label: '我的事项', value: byStatus.value['待审批'] ?? 0, hint: '待辅导员审批', icon: 'Clock', accent: true },
      { label: '办理中', value: byStatus.value['办理中'] ?? 0, hint: '办事员正在处理', icon: 'Loading' },
      { label: '已完成', value: byStatus.value['已完成'] ?? 0, hint: '累计办结', icon: 'CircleCheck' },
      { label: '本月新增', value: stats.value.today_new ?? 0, hint: '今日提交', icon: 'TrendCharts' }
    ]
  }
  if (userStore.isCounselor) {
    return [
      { label: '待我审批', value: stats.value.pending_approval ?? 0, hint: '需要尽快处理', icon: 'Stamp', accent: true },
      { label: '办理中', value: byStatus.value['办理中'] ?? 0, hint: '已转交办事员', icon: 'Loading' },
      { label: '已完成', value: byStatus.value['已完成'] ?? 0, hint: '累计办结', icon: 'CircleCheck' },
      { label: '今日提交', value: stats.value.today_new ?? 0, hint: '全校范围', icon: 'TrendCharts' }
    ]
  }
  if (userStore.isStaff) {
    return [
      { label: '待办结', value: stats.value.processing ?? 0, hint: '办理中的事项', icon: 'Box', accent: true },
      { label: '待审批', value: byStatus.value['待审批'] ?? 0, hint: '等待辅导员审批', icon: 'Stamp' },
      { label: '已完成', value: byStatus.value['已完成'] ?? 0, hint: '累计办结', icon: 'CircleCheck' },
      { label: '今日提交', value: stats.value.today_new ?? 0, hint: '全校范围', icon: 'TrendCharts' }
    ]
  }
  return [
    { label: '全部事项', value: stats.value.total ?? 0, hint: '覆盖所有状态', icon: 'Collection', accent: true },
    { label: '待审批', value: byStatus.value['待审批'] ?? 0, hint: '等待辅导员处理', icon: 'Stamp' },
    { label: '办理中', value: byStatus.value['办理中'] ?? 0, hint: '等待办事员办结', icon: 'Loading' },
    { label: '待审批账号', value: stats.value.users_pending ?? 0, hint: '账号审批队列', icon: 'UserFilled' }
  ]
})

const quickEntries = computed(() => {
  if (userStore.isStudent) {
    return [
      { path: '/assistant', title: '智能办事', desc: '一句话找到该办的事项', icon: 'MagicStick' },
      { path: '/services', title: '办事大厅', desc: '9 类高频校园事项', icon: 'Grid' },
      { path: '/chat', title: '校园问答', desc: '政策与流程随时问', icon: 'ChatDotRound' },
      { path: '/knowledge', title: '办事指南', desc: '材料、时限、窗口', icon: 'Reading' }
    ]
  }
  if (userStore.isCounselor) {
    return [
      { path: '/applications', title: '审批中心', desc: '处理学生提交的事项', icon: 'Stamp' },
      { path: '/services', title: '办事大厅', desc: '了解可办事项', icon: 'Grid' },
      { path: '/chat', title: '校园问答', desc: '政策与流程随时问', icon: 'ChatDotRound' },
      { path: '/knowledge', title: '办事指南', desc: '材料、时限、窗口', icon: 'Reading' }
    ]
  }
  if (userStore.isStaff) {
    return [
      { path: '/applications', title: '受理台', desc: '办结与退回事项', icon: 'Box' },
      { path: '/services', title: '办事大厅', desc: '了解可办事项', icon: 'Grid' },
      { path: '/chat', title: '校园问答', desc: '政策与流程随时问', icon: 'ChatDotRound' },
      { path: '/knowledge', title: '办事指南', desc: '材料、时限、窗口', icon: 'Reading' }
    ]
  }
  return [
    { path: '/applications', title: '全部事项', desc: '全校事项追踪', icon: 'Collection' },
    { path: '/admin/users', title: '账号审批', desc: '审批与角色分配', icon: 'UserFilled' },
    { path: '/admin/roles', title: '角色与权限', desc: '模块与权限矩阵', icon: 'Key' },
    { path: '/admin/ops', title: '观测与评估', desc: '模型调用与评测', icon: 'Monitor' }
  ]
})

const flowSteps = computed(() => {
  if (userStore.isStudent) return ['说出需求', '系统匹配事项', '提交材料', '等待审批', '查看结果']
  if (userStore.isCounselor) return ['查看待审批', '核对信息', '通过或驳回', '流转办事员']
  if (userStore.isStaff) return ['接收办理中', '核对材料', '办结或退回', '申请人收到结果']
  return ['全局看板', '账号治理', '事项追踪', '模型观测']
})

function statusClass(status) {
  return {
    待审批: 'amber',
    办理中: 'cyan',
    已完成: 'green',
    已驳回: 'red',
    已撤销: 'gray'
  }[status] || 'gray'
}

onMounted(async () => {
  try {
    const data = await getStats()
    stats.value = data || {}
    recent.value = data?.recent || []
  } catch {
    // 拦截器已提示
  }
})
</script>

<style scoped>
.hero {
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  gap: 24px;
  padding: 28px 30px;
  border-radius: 20px;
  border: 1px solid var(--line);
  background:
    radial-gradient(600px 240px at 88% 0%, rgba(139, 92, 246, 0.18), transparent 70%),
    radial-gradient(560px 240px at 8% 100%, rgba(56, 189, 248, 0.14), transparent 72%),
    rgba(13, 22, 38, 0.78);
  box-shadow: var(--shadow-1);
  margin-bottom: 18px;
  flex-wrap: wrap;
}

.hero-eyebrow {
  margin: 0 0 10px;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 11.5px;
  letter-spacing: 0.14em;
  color: var(--accent);
  text-transform: uppercase;
}

.hero h1 {
  margin: 0;
  font-size: 27px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.hero-sub {
  margin: 10px 0 0;
  font-size: 13px;
  color: var(--ink-3);
  max-width: 560px;
  line-height: 1.7;
}

.hero-actions {
  display: flex;
  gap: 10px;
  margin-top: 20px;
  flex-wrap: wrap;
}

.hero-right {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
}

.ai-pill {
  display: inline-flex;
  align-items: center;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.04);
  font-size: 12px;
  color: var(--ink-3);
}

.hero-num {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}

.hero-num span {
  font-size: 40px;
  font-weight: 700;
  letter-spacing: -0.04em;
  line-height: 1;
  background: linear-gradient(135deg, #7dd3fc, #a78bfa);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.hero-num small {
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--ink-4);
  letter-spacing: 0.06em;
}

.dash-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.7fr) minmax(280px, 1fr);
  gap: 16px;
  margin-top: 16px;
}

.side {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.quick-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.recent-list {
  display: flex;
  flex-direction: column;
}

.recent-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 13px 4px;
  border-bottom: 1px solid var(--line);
  cursor: pointer;
  transition: background 0.15s ease;
}

.recent-row:last-child {
  border-bottom: none;
}

.recent-row:hover {
  background: rgba(56, 189, 248, 0.05);
}

.row-icon {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  border-radius: 10px;
  display: grid;
  place-items: center;
  background: rgba(56, 189, 248, 0.1);
  color: var(--accent);
}

.row-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.row-main strong {
  font-size: 13.5px;
  color: var(--ink-1);
}

.row-main span {
  font-size: 11.5px;
  color: var(--ink-4);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.flow-steps {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.flow-step {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12.5px;
  color: var(--ink-2);
}

.access-card {
  position: relative;
  margin-top: 16px;
  padding: 20px 22px;
  border-radius: 18px;
  border: 1px solid var(--line);
  background:
    linear-gradient(120deg, color-mix(in srgb, var(--role-accent) 10%, transparent), transparent 55%),
    rgba(15, 24, 41, 0.78);
  overflow: hidden;
}

.access-card::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: var(--role-accent);
}

.access-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.access-eyebrow {
  margin: 0 0 6px;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 10px;
  letter-spacing: 0.16em;
  color: var(--role-accent);
}

.access-head h2 {
  margin: 0;
  font-size: 16px;
}

.access-scope {
  font-size: 12px;
  color: var(--ink-3);
  padding: 5px 11px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.03);
}

.access-modules {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
}

.module-chip {
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 12px;
  color: var(--ink-1);
  background: color-mix(in srgb, var(--role-accent) 10%, transparent);
  border: 1px solid color-mix(in srgb, var(--role-accent) 32%, transparent);
}

.access-perms {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--line-strong);
}

.perm-label {
  font-size: 11.5px;
  color: var(--ink-4);
}

.perm-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 7px;
  font-size: 11.5px;
  color: var(--ink-3);
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--line);
}

.perm-chip code {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 10.5px;
  color: var(--role-accent);
}

.perm-chip.none {
  color: var(--ink-4);
}

.step-idx {
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  border-radius: 8px;
  display: grid;
  place-items: center;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 10.5px;
  color: var(--accent-2);
  background: rgba(34, 211, 238, 0.08);
  border: 1px solid rgba(34, 211, 238, 0.2);
}

@media (max-width: 980px) {
  .dash-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 720px) {
  .hero {
    padding: 22px 20px;
  }

  .hero h1 {
    font-size: 21px;
  }

  .hero-right {
    display: none;
  }
}
</style>
