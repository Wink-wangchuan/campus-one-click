<template>
  <div class="page tickets">
    <div class="page-head">
      <div>
        <h1>我的工单</h1>
        <p>{{ userStore.isStudent ? '跟踪报修进度，完工后可评价维修服务。' : '按状态查看工单，核对故障信息和维修进度。' }}</p>
      </div>
      <div class="tools">
        <el-button icon="Refresh" :loading="loading" @click="load">刷新</el-button>
        <el-button v-if="userStore.isStudent" type="primary" icon="Camera" @click="$router.push('/repair')">拍照报修</el-button>
      </div>
    </div>

    <div class="toolbar">
      <div class="tabs" role="group" aria-label="工单状态">
        <button v-for="s in statuses" :key="s.value" class="tab"
          :aria-pressed="filter === s.value" @click="pick(s.value)">
          {{ s.label }}<span v-if="!limited">{{ counts[s.value] }}</span>
        </button>
      </div>
      <el-input v-model="keyword" clearable prefix-icon="Search" class="search"
        aria-label="搜索工单" :placeholder="userStore.presenting ? '搜索工单号、类型' : '搜索工单号、类型或地点'" />
    </div>
    <p v-if="limited" class="limit">仅展示和搜索当前状态下最近 200 条工单。</p>

    <div v-if="loading && !tickets.length" class="empty" role="status">正在加载工单…</div>
    <div v-else-if="failed" class="empty">
      <el-icon><Warning /></el-icon>工单加载失败
      <el-button @click="load">重新加载</el-button>
    </div>
    <div v-else-if="!visible.length" class="empty">
      <el-icon><Tickets /></el-icon>
      <strong>{{ keyword.trim() ? '没有匹配的工单' : filter ? '暂无“' + filter + '”工单' : '暂无报修工单' }}</strong>
      <el-button v-if="filter || keyword.trim()" @click="keyword = ''; pick('')">查看全部工单</el-button>
      <router-link v-else-if="userStore.isStudent" to="/repair">去拍照报修 →</router-link>
    </div>

    <div v-else class="list">
      <article v-for="t in visible" :key="key(t)" class="item">
        <header class="item-head">
          <el-icon class="category" :class="categoryIcons[t.category]">
            <component :is="categoryIcons[t.category] || 'Tools'" />
          </el-icon>
          <div class="identity">
            <h2>{{ t.category || '其他' }}报修 <small v-if="t.urgency === '紧急'">紧急</small></h2>
            <div class="no">{{ key(t) }}</div>
          </div>
          <span class="status" :class="statusClass(t.status)">{{ t.status }}</span>
        </header>
        <div class="summary">
          <p>{{ userStore.presenting ? '描述已隐藏' : t.description || '未填写故障描述' }}</p>
          <el-image v-if="!userStore.presenting && images[key(t)]" :src="images[key(t)]"
            class="thumb" fit="cover" alt="报修照片" :preview-src-list="[images[key(t)]]" preview-teleported />
        </div>
        <div class="meta">
          <span><el-icon><Location /></el-icon>{{ userStore.presenting ? '地点已隐藏' : t.location || '未填写地点' }}</span>
          <span v-if="!userStore.presenting && t.contact"><el-icon><Phone /></el-icon>{{ t.contact }}</span>
          <span v-if="t.source === 'photo'"><el-icon><Camera /></el-icon>拍照识别</span>
        </div>
        <footer>
          <span><el-icon><Clock /></el-icon>{{ String(t.created_at || '').slice(0, 16) }}</span>
          <span v-if="t.rating" class="rated"><el-icon><StarFilled /></el-icon>已评价 {{ t.rating }} 星</span>
          <el-button v-else-if="canRate(t)" size="small" @click="openRate(t)">评价服务</el-button>
          <div v-if="actions(t).length" class="actions">
            <el-button v-for="n in actions(t)" :key="n" size="small"
              :type="n === '已取消' ? 'default' : 'primary'" @click="advance(t, n)">
              {{ n === '已取消' ? '取消工单' : '标记为' + n }}
            </el-button>
          </div>
        </footer>
      </article>
    </div>

    <el-dialog v-model="rateVisible" title="评价这次维修服务" width="min(420px, 92vw)">
      <p class="rate-tip">工单 {{ rateTarget }}</p>
      <div class="rate-line">
        <span>满意度</span>
        <el-rate v-model="rateScore" :texts="rateTexts" show-text />
      </div>
      <el-input
        v-model="rateNote"
        type="textarea"
        :rows="3"
        maxlength="200"
        show-word-limit
        placeholder="师傅来得快不快、修得怎么样（选填）"
      />
      <template #footer>
        <el-button @click="rateVisible = false">取消</el-button>
        <el-button type="primary" :loading="rateSaving" @click="submitRate">提交评价</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { aiTicketRate, aiTicketStatus, aiTickets, aiUploadBlob } from '@/api'
import { useUserStore } from '@/store/user'

const statuses = [
  { label: '全部', value: '' },
  { label: '已受理', value: '已受理' },
  { label: '派单中', value: '派单中' },
  { label: '已完工', value: '已完工' },
  { label: '已取消', value: '已取消' }
]

const filter = ref('')
const loading = ref(false)
const tickets = ref([])
const images = reactive({})

const userStore = useUserStore()
const canRateRole = ['学生', '管理员'].includes(userStore.role)

const categoryIcons = { 水电: 'Lightning', 网络: 'Connection', 空调: 'Refrigerator', 门锁: 'Lock', 家具: 'OfficeBuilding' }
const keyword = ref('')
const limited = ref(false)
const failed = ref(false)
const matches = computed(() => {
  const query = keyword.value.trim().toLowerCase()
  return tickets.value.filter(t => {
    const fields = [key(t), t.category]
    if (!userStore.presenting) fields.push(t.location, t.description)
    return !query || fields.some(field => String(field || '').toLowerCase().includes(query))
  })
})
const counts = computed(() => Object.fromEntries(statuses.map(({ value }) =>
  [value, value ? matches.value.filter(t => t.status === value).length : matches.value.length]
)))
const visible = computed(() => matches.value.filter(t => !filter.value || filter.value === t.status))

function actions(t) {
  const next = t.next_statuses || []
  if (userStore.isAdmin) return next
  return userStore.isStaff ? next.filter(status => status === '已完工') : []
}

const rateVisible = ref(false)
const rateSaving = ref(false)
const rateTarget = ref('')
const rateScore = ref(5)
const rateNote = ref('')
const rateTexts = ['很不满意', '不满意', '一般', '满意', '很满意']

function canRate(t) {
  return canRateRole && t.status === '已完工' && !t.rating
}

function openRate(t) {
  rateTarget.value = key(t)
  rateScore.value = 5
  rateNote.value = ''
  rateVisible.value = true
}

async function submitRate() {
  if (!rateScore.value) {
    ElMessage.warning('请先选择满意度')
    return
  }
  rateSaving.value = true
  try {
    await aiTicketRate(rateTarget.value, { score: rateScore.value, note: rateNote.value })
    ElMessage.success('评价已提交，感谢反馈')
    rateVisible.value = false
    load()
  } catch (err) {
    ElMessage.error(err.userMessage || '评价提交失败')
  } finally {
    rateSaving.value = false
  }
}

function key(t) {
  return t.ticket_id || t.id
}

function statusClass(s) {
  if (s === '已完工') return 'ok'
  if (s === '已取消') return 'off'
  if (s === '派单中') return 'doing'
  return 'wait'
}

let revision = 0
async function load() {
  const requestId = ++revision
  failed.value = false
  loading.value = true
  try {
    const status = limited.value && filter.value
    const res = await aiTickets({ limit: 200, ...(status ? { status } : {}) })
    if (requestId !== revision) return
    if (!status) limited.value = res.tickets?.length >= 200
    tickets.value = res.tickets || []
    tickets.value.forEach(async (t) => {
      const file = t.image_path
      const k = key(t)
      if (!userStore.presenting && file && !images[k]) {
        try {
          const blob = await aiUploadBlob(file)
          if (requestId !== revision) return
          images[k] = URL.createObjectURL(blob)
        } catch (e) {
          /* 图片取不到不影响列表 */
        }
      }
    })
  } catch (err) {
    if (requestId !== revision) return
    failed.value = true
    ElMessage.error(err.userMessage || '工单加载失败')
  } finally {
    if (requestId === revision) loading.value = false
  }
}

function pick(v) {
  filter.value = v
  if (limited.value) {
    tickets.value = []
    load()
  }
}

async function advance(t, next) {
  try {
    await ElMessageBox.confirm(`确认把工单 ${key(t)} 标记为「${next}」？`, '状态流转', {
      type: 'warning'
    })
  } catch (e) {
    return
  }
  try {
    await aiTicketStatus(key(t), { status: next, note: '由' + next + '操作' })
    ElMessage.success('已更新为' + next)
    load()
  } catch (err) {
    ElMessage.error(err.userMessage || '状态更新失败（可能当前身份无权操作）')
  }
}

onMounted(load)
onUnmounted(() => {
  revision++
  Object.values(images).forEach(url => URL.revokeObjectURL(url))
})
</script>

<style scoped>
.tickets { container-type: inline-size; }
.page-head { align-items: center; }
.tools, .toolbar, .tabs, .tab, .item-head, .summary, .meta, footer, .actions, .meta span, footer span, .status {
  display: flex; align-items: center;
}
.toolbar { gap: 14px; justify-content: space-between; margin-bottom: 18px; }
.tabs { gap: 4px; background: #fff; border: 1px solid var(--line); border-radius: 13px; padding: 4px; }
.tab {
  font-size: 13px; color: var(--ink-2); border: none; border-radius: 9px; background: transparent;
  padding: 0 13px; gap: 7px; min-height: 34px; cursor: pointer; white-space: nowrap; justify-content: center;
}
.tab span { font-size: 12px; font-variant-numeric: tabular-nums; opacity: .84; }
.tab:hover { background: var(--accent-soft); }
.tab[aria-pressed=true] { background: var(--accent); color: white; font-weight: 600; }
.search { width: min(30%, 310px); }
.search :deep(.el-input__wrapper) { min-height: 40px; border-radius: 12px; }
.limit { font-size: 13px; color: var(--ink-3); }
.list { display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 16px; }
.item, .empty {
  background: #fff; border: 1px solid var(--line); border-radius: 17px; padding: 19px 19px 15px;
  box-shadow: 0 5px 18px rgb(25 48 90 / 4%); display: flex; flex-direction: column;
  overflow-wrap: anywhere;
}
.item-head { gap: 11px; }
.category { width: 40px; height: 40px; border-radius: 12px; font-size: 21px; flex: none; background: #eaf2ff; color: #2361df; }
.category.Lightning { background: #fff3df; color: #bd6500; }
.category.Lock { background: #f1edff; color: #7152d8; }
.category.Refrigerator { background: #def7fa; color: #007c92; }
.identity { min-width: 0; }
h2 { margin: 0; font-size: 16px; color: var(--ink-1); }
h2 small { color: #c53232; font-size: 12px; }
.no { margin-top: 4px; font: 12px/1.35 Consolas, monospace; color: var(--ink-3); }
.status { margin-left: auto; gap: 5px; border-radius: 99px; font-size: 12px; font-weight: 500; padding: 4px 9px; flex: none; }
.status::before { content: ''; background: currentColor; width: 6px; height: 6px; border-radius: 50%; }
.wait { background: #edf4ff; color: #205bc6; }
.doing { background: #fff4e2; color: #a55800; }
.ok { background: #e4f8f0; color: #087653; }
.off { background: #eff2f6; color: #596579; }
.summary { gap: 10px; justify-content: space-between; margin: 16px 0 10px; }
.summary p { margin: 0; font-size: 14px; line-height: 1.6; color: var(--ink-1); }
.thumb { width: 50px; height: 50px; border-radius: 9px; flex: none; }
.meta, footer { flex-wrap: wrap; gap: 8px 14px; color: var(--ink-3); font-size: 12.5px; }
.meta { margin-bottom: 16px; }
.meta span, footer span { gap: 5px; }
.meta .el-icon, footer .el-icon { font-size: 15px; flex: none; }
footer { margin-top: auto; border-top: 1px solid var(--line); padding-top: 13px; justify-content: space-between; font-size: 12px; }
.rated { color: #a35b00; }
.rated .el-icon { color: #ed9900; }
.actions { margin-left: auto; }
.empty { align-items: center; padding: 55px 12px; gap: 16px; color: var(--ink-3); font-size: 14px; }
.empty .el-icon { font-size: 34px; color: var(--accent); }
.empty a { color: var(--accent); }
@container (max-width: 910px) {
  .list { grid-template-columns: repeat(2,minmax(0,1fr)); }
}
@container (max-width: 715px) {
  .toolbar { flex-direction: column; align-items: stretch; gap: 10px; }
  .search { width: 100%; }
  .tab { flex: 1; padding: 0 3px; }
}
@container (max-width: 595px) {
  .list { grid-template-columns: minmax(0,1fr); gap: 12px; }
  .tab { flex-direction: column; font-size: 12px; gap: 2px; padding: 4px 0; }
  .tabs { gap: 1px; }
  .page-head { gap: 12px; }
  .item { padding: 16px; }
}
.rate-tip { margin: 0 0 12px; color: #64748b; font-size: 13px; }
.rate-line { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; font-size: 13.5px; color: #475569; }
</style>
