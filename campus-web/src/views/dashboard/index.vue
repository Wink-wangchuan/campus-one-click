<template>
  <div class="page dashboard">
    <section class="welcome" :data-role="role">
      <div class="welcome-copy">
        <div class="greeting">{{ greeting }}，{{ user.presenting ? '演示' + role : user.name || role }}</div>
        <h1>{{ heading }}</h1>
        <form v-if="user.isStudent" class="quick-ask" @submit.prevent="start">
          <input v-model="question" maxlength="500" aria-label="说出需求" placeholder="例如，我大二，可以申请国奖吗？" />
          <button type="submit" aria-label="发送需求" :disabled="!question.trim()"><el-icon><Promotion /></el-icon>发送</button>
        </form>
        <p v-else>{{ subtitle }}</p>
        <div class="primary-links">
          <router-link class="primary" :to="primary.to">
            <el-icon><component :is="primary.icon" /></el-icon>{{ primary.title }}
          </router-link>
          <router-link v-if="user.isStudent" to="/decision?topic=资助">奖助预审</router-link>
          <router-link to="/services">办事大厅<el-icon><ArrowRight /></el-icon></router-link>
        </div>
      </div>
    </section>

    <div v-if="failed" role="alert" class="warning">
      {{ stats ? '刷新失败，暂时显示上次结果。' : '暂时无法获取事项数据，仍可使用常用服务。' }}
      <button @click="load">重试</button>
    </div>
    <nav class="counts" aria-label="按状态查看事项" :aria-busy="loading">
      <router-link v-for="card in counts" :key="card.label" :to="card.to" :class="card.color">
        <span class="count-title">{{ card.label }}<el-icon><ArrowRight /></el-icon></span>
        <strong>{{ card.value ?? '—' }}</strong>
        <el-icon class="count-icon"><component :is="card.icon" /></el-icon>
      </router-link>
    </nav>

    <div v-if="user.isStudent && stats?.by_status?.['已驳回']" class="todo">
      <b>有 {{ stats.by_status['已驳回'] }} 件申请需查看退回意见</b>
      <router-link :to="applications('已驳回')">修改并补交 →</router-link>
    </div>
    <MyPolicies v-if="user.isStudent" class="surface" />
    <section class="surface shortcuts">
      <div class="section-title">
        <h2>常用服务</h2>
        <router-link class="more" to="/services">
          {{ stats?.services != null ? stats.services + ' 项可办事项' : '浏览大厅' }}<el-icon><ArrowRight /></el-icon>
        </router-link>
      </div>
      <nav aria-label="常用服务">
        <router-link v-for="entry in shortcuts" :key="entry.path" :to="entry.path" :class="entry.color">
          <span class="tile"><el-icon><component :is="entry.icon" /></el-icon></span>
          {{ entry.title }}
        </router-link>
      </nav>
    </section>

    <section class="surface recent" :aria-busy="loading">
      <div class="section-title">
        <h2>{{ user.isStudent ? '最近办理' : '最近事项' }}</h2>
        <span v-if="stats?.today_new != null" class="today">今日提交 {{ stats.today_new }} 件</span>
        <button class="reload" :disabled="loading" aria-label="刷新事项数据" title="刷新事项数据" @click="load">
          <el-icon :class="{ 'is-loading': loading }"><Refresh /></el-icon>
        </button>
        <router-link class="more" to="/applications">查看全部<el-icon><ArrowRight /></el-icon></router-link>
      </div>
      <div v-if="!stats" class="placeholder" role="status">{{ loading ? '正在读取事项…' : '事项数据暂不可用' }}</div>
      <template v-else-if="stats.recent?.length">
        <router-link v-for="item in stats.recent" :key="item.appNo" class="record"
          :to="{ path: '/applications', query: { appNo: item.appNo } }">
          <span class="file"><el-icon><Document /></el-icon></span>
          <span class="item-title">
            <strong>{{ item.serviceName }}</strong>
            <small>{{ item.appNo }}<template v-if="!user.isStudent"> · {{ user.presenting ? '申请人' : item.ownerName }}</template></small>
          </span>
          <span class="date">{{ item.createdAt }}</span>
          <span class="tag" :class="statusClass(item.status)">{{ item.status }}</span>
          <el-icon class="arrow"><ArrowRight /></el-icon>
        </router-link>
      </template>
      <div v-else class="placeholder">
        暂无事项记录
        <router-link v-if="user.isStudent" to="/services">去办事大厅</router-link>
      </div>
    </section>

    <details class="surface help">
      <summary><el-icon><Guide /></el-icon>办理流程与账号权限<span>{{ access?.scope }}</span><el-icon class="arrow"><ArrowRight /></el-icon></summary>
      <ol>
        <li v-for="step in steps" :key="step">{{ step }}</li>
      </ol>
      <p>{{ role }}可使用{{ modules.join('、') }}。</p>
      <p v-for="permission in access?.permissions" :key="permission.key">{{ permission.label }} <code>{{ permission.key }}</code></p>
    </details>
  </div>
</template>

<script setup>
import { askCampus } from '@/utils/intent'
import { useRouter } from 'vue-router'
const router = useRouter()
const question = ref('')
function start() {
  askCampus(user, router, question.value)
  question.value = ''
}
import { computed, onMounted, ref } from 'vue'
import MyPolicies from './MyPolicies.vue'
import { getStats } from '@/api'
import { useUserStore } from '@/store/user'
import { ROLE_ACCESS } from '@/constants/access'

const user = useUserStore()
const role = computed(() => user.role)
const access = computed(() => ROLE_ACCESS[role.value])
const stats = ref(null)
const loading = ref(true)
const failed = ref(false)

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 11) return '早上好'
  if (hour < 14) return '中午好'
  if (hour < 18) return '下午好'
  return '晚上好'
})

const heading = computed(() => {
  if (user.isStudent) return '今天想办什么事？'
  if (user.isCounselor) return '学生事项审批'
  if (user.isStaff) return '事项受理与办结'
  return '校园服务总览'
})
const subtitle = computed(() => {
  if (user.isStudent) return '说出需求，快速找到表单和材料清单。'
  if (user.isCounselor) return '核对学生材料，审批通过后交给办事员。'
  if (user.isStaff) return '查看办理中的事项，填写办理结果。'
  return '跟进全校事项、账号审批与系统运行情况。'
})

function applications(status) {
  return { path: '/applications', query: status ? { status } : {} }
}
const primary = computed(() => {
  if (user.isStudent) return { title: '一句话办事', icon: 'ChatLineRound', to: '/assistant' }
  if (user.isCounselor) return { title: '待我审批', icon: 'Stamp', to: applications('待审批') }
  if (user.isStaff) return { title: '进入受理台', icon: 'Box', to: applications('办理中') }
  return { title: '观测与评估', icon: 'Monitor', to: '/admin/ops' }
})

const counts = computed(() => {
  const data = stats.value
  const byStatus = data?.by_status
  const cards = [
    { label: user.isStudent ? '我的事项' : '全部事项', value: data?.total, to: applications(), icon: 'Files', color: 'blue' },
    { label: user.isCounselor ? '待我审批' : '待审批', value: byStatus?.['待审批'], to: applications('待审批'), icon: 'Clock', color: 'orange' },
    { label: user.isStaff ? '待办结' : '办理中', value: byStatus?.['办理中'], to: applications('办理中'), icon: 'Timer', color: 'purple' }
  ]
  cards.push(user.isAdmin
    ? { label: '待审批账号', value: data?.users_pending, to: '/admin/users', icon: 'User', color: 'green' }
    : { label: '已完成', value: byStatus?.['已完成'], to: applications('已完成'), icon: 'CircleCheck', color: 'green' })
  return cards
})

const shortcuts = computed(() => {
  const chat = { path: '/chat', title: '校园问答', icon: 'ChatDotRound', color: 'blue' }
  const guide = { path: '/knowledge', title: '办事指南', icon: 'Reading', color: 'green' }
  const tickets = { path: '/tickets', title: '我的工单', icon: 'Tools', color: 'cyan' }
  if (user.isStudent) return [
    chat,
    { path: '/repair', title: '拍照报修', icon: 'Camera', color: 'orange' },
    { path: '/decision', title: '资格判定', icon: 'Opportunity', color: 'purple' },
    guide, tickets,
    { path: '/applications', title: '我的事项', icon: 'Tickets', color: 'indigo' }
  ]
  if (user.isAdmin) return [
    { path: '/applications', title: '全部事项', icon: 'Collection', color: 'blue' },
    { path: '/admin/users', title: '账号审批', icon: 'User', color: 'orange' },
    { path: '/admin/roles', title: '角色权限', icon: 'Key', color: 'purple' },
    { path: '/admin/ops', title: '观测评估', icon: 'Monitor', color: 'green' },
    chat, guide
  ]
  return [
    { path: '/applications', title: user.isCounselor ? '审批中心' : '受理台', icon: 'Stamp', color: 'indigo' },
    { path: '/services', title: '办事大厅', icon: 'Grid', color: 'orange' },
    chat, guide, tickets,
    { path: '/profile', title: '个人中心', icon: 'User', color: 'purple' }
  ]
})
const modules = computed(() => [...new Set([...(access.value?.modules || []), ...shortcuts.value
  .filter(entry => !entry.path.startsWith('/admin/')).map(entry => entry.title)])])
const steps = computed(() => {
  if (user.isStudent) return ['选择事项', '提交材料', '辅导员审批', '办事员办理', '查看结果']
  if (user.isCounselor) return ['查看待审批', '核对信息', '通过或驳回', '通过后转交办事员']
  if (user.isStaff) return ['接收事项', '核对材料', '办结或退回', '反馈结果']
  return ['查看全校事项', '审批账号', '跟进进度', '查看模型运行情况']
})
function statusClass(status) {
  return { 待审批: 'amber', 办理中: 'cyan', 已完成: 'green', 已驳回: 'red' }[status] || 'gray'
}

async function load() {
  loading.value = true
  failed.value = false
  try {
    stats.value = await getStats()
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}
onMounted(load)
</script>

<style scoped>
.quick-ask { width: min(100%, 465px); margin-top: 14px; box-shadow: 0 4px 20px #3561ab13; background: #fff; border: 1px solid #cddff8; border-radius: 14px; display: flex; padding: 5px; }
.quick-ask:focus-within { outline: 2px solid #81b4ff; }
.quick-ask input { flex: 1; width: 0; padding: 6px 10px; border: none; outline: none; font-size: 14px; background: transparent; }
.quick-ask button { background: #2460de; padding: 10px 14px; color: white; display: flex; gap: 6px; align-items: center; border-radius: 10px; font-size: 13px; }
.quick-ask button:disabled { background: #567fca; cursor: default; }
.todo { display: flex; flex-wrap: wrap; gap: 8px; padding: 14px 18px; border: 1px solid #fae0aa; background: #fff8e8; color: #89531a; border-radius: 14px; font-size: 14px; justify-content: space-between; }

.dashboard {
  container-type: inline-size;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
  max-width: 1280px;
}
.dashboard a { color: inherit; }
.dashboard a:hover { opacity: 1; }
.dashboard :is(a, button, summary):focus-visible { outline: 3px solid #82b3ff; outline-offset: 2px; }
button { cursor: pointer; background: none; border: 0; padding: 0; font: inherit; color: var(--accent); }
button:disabled { cursor: progress; }
.welcome {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  padding: 25px 30px;
  border-radius: 19px;
  background: var(--sky, #e9f5ff);
  box-shadow: inset 0 0 0 1px #dbe9fa;
}
.welcome::before {
  content: '';
  position: absolute;
  inset: 0 0 0 auto;
  width: min(100%, 820px);
  z-index: -1;
  background: linear-gradient(90deg, #e9f5ff 0%, #e9f5ffdc 24%, #e9f5ff00 65%),
    url('../../assets/campus-clocktower.webp') right 32% / 100% 122% no-repeat;
}
.welcome[data-role="辅导员"] {
  --scene: url('../../assets/campus-courtyard.webp');
  --sky: #e7f8f3;
}
.welcome[data-role="办事员"] {
  --scene: url('../../assets/campus-service-hall.webp');
  --sky: #fff6e7;
}
.welcome[data-role="管理员"] {
  --scene: url('../../assets/campus-lakeside.webp');
  --sky: #f0edff;
}
.welcome:is([data-role="辅导员"], [data-role="办事员"], [data-role="管理员"])::before {
  background: linear-gradient(90deg, var(--sky) 0%, var(--sky) 12%, transparent 64%),
    var(--scene) right 58% / cover no-repeat;
}
.welcome-copy { max-width: 61%; overflow-wrap: anywhere; }
.greeting { color: #265ba3; font-weight: 600; font-size: 14px; }
.welcome h1 { margin: 8px 0; font-size: clamp(23px, 3.4cqi, 29px); color: #102b52; line-height: 1.3; }
.welcome p { margin: 0; font-size: 13px; line-height: 1.55; color: #395471; }
.primary-links { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-top: 19px; }
.primary-links a {
  display: inline-flex; align-items: center; justify-content: center; gap: 7px;
  min-height: 38px; padding: 0 15px; background: #ffffffee; border-radius: 9px;
  font-size: 13px; font-weight: 600; color: #1c417c; box-shadow: 0 2px 5px #245b9812;
}
.primary-links a:hover { background: #fff; color: var(--accent); }
.primary-links .primary { color: white; background: #2361e6; box-shadow: 0 5px 12px #1358dc29; }
.primary-links .primary:hover { background: #174bc2; color: white; }
.primary .el-icon { font-size: 17px; }
.warning { display: flex; gap: 10px; background: #fff4df; padding: 12px; border-radius: 10px; color: #814600; font-size: 13px; }
.blue { --tone: #2463de; --wash: #e9f2ff; }
.orange { --tone: #c86a0a; --wash: #fff2dd; }
.purple { --tone: #774cd7; --wash: #f0ebff; }
.green { --tone: #068166; --wash: #e2f7ef; }
.cyan { --tone: #087d9c; --wash: #e0f5fc; }
.indigo { --tone: #4956cc; --wash: #ebedff; }
.surface,.counts a { background: #fff; border: 1px solid #e5eaf1; border-radius: 15px; box-shadow: 0 4px 14px #12295206; }
.surface { padding: 18px 21px; }
.counts { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 13px; }
.counts a { position: relative; padding: 16px 18px; }
.counts a:hover { border-color: var(--tone); }
.count-title { display: flex; align-items: center; gap: 6px; font-size: 13px; color: #45566d; }
.count-title .el-icon { color: #8c9db5; font-size: 11px; }
.counts strong { display: block; font-size: 26px; margin-top: 8px; line-height: 1.1; font-variant-numeric: tabular-nums; }
.count-icon { position: absolute; bottom: 14px; right: 15px; color: var(--tone); background: var(--wash); width: 34px; height: 34px; font-size: 19px; border-radius: 10px; }
.section-title { display: flex; align-items: center; gap: 10px; }
.section-title h2 { margin: 0; font-size: 16px; }
.section-title .more { margin-left: auto; display: inline-flex; align-items: center; gap: 4px; color: #285fc8; font-size: 13px; }
.shortcuts nav { display: grid; grid-template-columns: repeat(6, minmax(0,1fr)); gap: 6px; margin: 13px -6px -6px; }
.shortcuts nav a { display: flex; align-items: center; justify-content: center; gap: 10px; font-size: 14px; color: #203047; font-weight: 550; padding: 9px 0; border-radius: 11px; }
.shortcuts nav a:hover { background: var(--wash); color: var(--tone); }
.tile,.file { width: 42px; height: 42px; display: grid; place-items: center; color: var(--tone); background: var(--wash); border-radius: 13px; font-size: 22px; }
.recent { padding-bottom: 6px; }
.recent .section-title { margin-bottom: 6px; }
.today,.date,.item-title small { font-size: 12px; color: #64748b; }
.reload { margin-left: auto; color: #627997; width: 28px; height: 28px; display: grid; place-items: center; border-radius: 8px; }
.reload:hover { background: #eef4ff; color: var(--accent); }
.recent .more { margin-left: 0; }
.record { display: flex; align-items: center; gap: 14px; padding: 15px 0; }
.record + .record { border-top: 1px solid #edf0f5; }
.record:hover .item-title strong,.record:hover .arrow { color: var(--accent); }
.file { flex-shrink: 0; background: #edf4ff; color: #346dd7; width: 36px; height: 36px; border-radius: 10px; font-size: 18px; }
.item-title { display: grid; min-width: 0; gap: 4px; flex: 1; }
.item-title strong { font-size: 14px; }
.item-title > * { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.date { font-variant-numeric: tabular-nums; }
.arrow { color: #8596ad; font-size: 13px; }
.placeholder { padding: 30px 0; font-size: 14px; color: #61708a; text-align: center; }
.placeholder a { color: var(--accent); margin-left: 8px; }
.help { padding-block: 0; font-size: 13px; color: #536580; }
.help summary { cursor: pointer; display: flex; align-items: center; gap: 8px; padding: 15px 0; color: #314565; font-weight: 550; }
.help summary::-webkit-details-marker { display: none; }
.help summary span { margin-left: auto; font-size: 12px; color: #64748b; font-weight: 400; }
.help[open] .arrow { transform: rotate(90deg); }
.help ol { display: flex; gap: 8px 30px; flex-wrap: wrap; margin-top: 0; padding-left: 20px; }
.help p { line-height: 1.7; }
.help code { color: var(--accent); }
@container (max-width: 850px) {
  .welcome { padding: 21px 22px; }
  .welcome::before { width: min(100%, 580px); background-size: 100% 100%, 100% 115%; }
  .counts { gap: 10px; }
  .counts a { padding: 13px; }
  .count-icon { right: 11px; bottom: 11px; font-size: 16px; width: 28px; height: 28px; }
  .surface { padding-inline: 17px; }
  .shortcuts nav a { flex-direction: column; gap: 7px; font-size: 13px; }
}
@container (max-width: 545px) {
  .welcome { padding: 18px 15px; border-radius: 15px; }
  .welcome::before { width: 100%; background-size: 100% 100%, auto 100%; background-position: center, 77% bottom; }
  .welcome::after { content: ''; position: absolute; inset: 0; background: linear-gradient(90deg,#e9f5ff 0%,#e9f5ffdc 40%,transparent 87%); z-index: -1; }
  .welcome-copy { max-width: 100%; }
  .welcome p { display: none; }
  .greeting { font-size: 13px; }
  .welcome h1 { max-width: 77%; font-size: 20px; }
  .primary-links { margin-top: 17px; gap: 7px; }
  .primary-links a { padding: 0 10px; font-size: 12px; min-height: 36px; }
  .counts { grid-template-columns: repeat(2, minmax(0,1fr)); }
  .counts a { padding: 12px 14px; }
  .counts strong { font-size: 23px; margin-top: 5px; }
  .shortcuts nav { grid-template-columns: repeat(3, minmax(0,1fr)); margin-top: 10px; }
  .shortcuts nav a { padding: 6px 0; }
  .surface { padding-inline: 13px; }
  .section-title { gap: 5px; }
  .record { display: grid; grid-template-columns: minmax(0,1fr) auto; gap: 5px; padding: 12px 0; }
  .record .tag { grid-row: 1; grid-column: 2; }
  .file,.record .arrow { display: none; }
  .today { font-size: 11px; }
  .date { grid-column: 1 / -1; }
  .help summary { flex-wrap: wrap; }
}
@container (max-width: 330px) {
  .today { display: none; }
  .section-title .more { font-size: 12px; }
}
</style>
