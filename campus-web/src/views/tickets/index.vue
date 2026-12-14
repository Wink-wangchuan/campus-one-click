<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>我的工单</h2>
        <p>报修单从受理到完工全程可追踪；受理台与维修工可以直接推进状态。</p>
      </div>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </div>

    <div class="tabs">
      <button
        v-for="s in statuses"
        :key="s.value"
        class="tab"
        :class="{ active: filter === s.value }"
        @click="pick(s.value)"
      >
        {{ s.label }}<em v-if="s.value === filter && tickets.length">{{ tickets.length }}</em>
      </button>
    </div>

    <div v-if="loading && !tickets.length" class="empty">正在加载工单…</div>
    <div v-else-if="!tickets.length" class="empty">
      这里还没有工单。去「拍照报修」提交第一条，或者用测试照片走一遍识别 → 建单。
    </div>

    <div v-else class="list">
      <article v-for="t in tickets" :key="key(t)" class="item">
        <header class="item-head">
          <div class="no">{{ t.ticket_id || t.id }}</div>
          <span class="status" :class="statusClass(t.status)">{{ t.status }}</span>
        </header>
        <div class="item-body">
          <div class="meta">
            <span class="cat">{{ t.category }}</span>
            <span v-if="t.urgency === '紧急'" class="urgent">紧急</span>
            <span class="loc">{{ userStore.presenting ? '地点已隐藏' : t.location }}</span>
          </div>
          <p class="desc">{{ userStore.presenting ? '描述已隐藏' : t.description }}</p>
          <div class="foot">
            <span>{{ (t.created_at || '').toString().slice(0, 16) }}</span>
            <span v-if="!userStore.presenting && t.contact">联系电话 {{ t.contact }}</span>
            <span v-if="t.source === 'photo'">来源：拍照识别</span>
            <span v-if="t.rating" class="rated">已评价 {{ t.rating }} 星</span>
          </div>
          <div
            v-if="(t.next_statuses && t.next_statuses.length) || canRate(t)"
            class="actions"
          >
            <el-button
              v-for="n in t.next_statuses || []"
              :key="n"
              size="small"
              :type="n === '已完工' ? 'success' : 'primary'"
              plain
              @click="advance(t, n)"
            >
              标记为{{ n }}
            </el-button>
            <el-button
              v-if="canRate(t)"
              size="small"
              type="warning"
              plain
              @click="openRate(t)"
            >
              评价服务
            </el-button>
          </div>
        </div>
        <img v-if="!userStore.presenting && images[key(t)]" :src="images[key(t)]" class="thumb" alt="报修照片" />
      </article>
    </div>

    <el-dialog v-model="rateVisible" title="评价这次维修服务" width="420px">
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
import { onMounted, reactive, ref } from 'vue'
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

async function load() {
  loading.value = true
  try {
    const res = await aiTickets(filter.value ? { status: filter.value } : {})
    tickets.value = res.tickets || []
    tickets.value.forEach(async (t) => {
      const file = t.image_path
      const k = key(t)
      if (!userStore.presenting && file && !images[k]) {
        try {
          const blob = await aiUploadBlob(file)
          images[k] = URL.createObjectURL(blob)
        } catch (e) {
          /* 图片取不到不影响列表 */
        }
      }
    })
  } catch (err) {
    ElMessage.error(err.userMessage || '工单加载失败')
  } finally {
    loading.value = false
  }
}

function pick(v) {
  filter.value = v
  load()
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
</script>

<style scoped>
.page { padding: 4px 2px 24px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0 0 6px; font-size: 22px; }
.page-head p { margin: 0; color: #64748b; font-size: 14px; }
.tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
.tab { border: 1px solid #e2e8f2; background: #fff; color: #475569; border-radius: 999px; padding: 7px 16px; font-size: 13px; cursor: pointer; transition: .18s; }
.tab:hover { border-color: #9cc0ff; color: #1d4ed8; }
.tab.active { background: #1d4ed8; border-color: #1d4ed8; color: #fff; }
.tab em { font-style: normal; margin-left: 6px; font-size: 12px; opacity: .85; }
.empty { padding: 40px 8px; color: #94a3b8; font-size: 13.5px; }
.list { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 14px; }
.item { position: relative; background: #fff; border: 1px solid #e8eef7; border-radius: 14px; padding: 16px 18px; box-shadow: 0 8px 24px rgba(15, 23, 42, .04); }
.item-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.no { font-weight: 700; letter-spacing: .5px; color: #0f172a; }
.status { font-size: 12px; padding: 3px 10px; border-radius: 999px; }
.status.wait { background: #eff6ff; color: #1d4ed8; }
.status.doing { background: #fff7ed; color: #c2410c; }
.status.ok { background: #f0fdf4; color: #15803d; }
.status.off { background: #f1f5f9; color: #64748b; }
.meta { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: #475569; margin-bottom: 6px; }
.cat { background: #f1f5f9; border-radius: 6px; padding: 2px 8px; }
.urgent { background: #fef2f2; color: #dc2626; border-radius: 6px; padding: 2px 8px; }
.loc { color: #64748b; }
.desc { margin: 0 0 10px; font-size: 13px; color: #334155; line-height: 1.7; }
.foot { display: flex; flex-wrap: wrap; gap: 12px; font-size: 12px; color: #94a3b8; }
.actions { margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap; }
.thumb { position: absolute; right: 16px; bottom: 16px; width: 56px; height: 56px; object-fit: cover; border-radius: 10px; border: 1px solid #e2e8f2; }
.rated { color: #d97706; }
.rate-tip { margin: 0 0 12px; color: #64748b; font-size: 13px; }
.rate-line { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; font-size: 13.5px; color: #475569; }
</style>
