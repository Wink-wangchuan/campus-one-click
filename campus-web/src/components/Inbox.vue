<template>
  <button type="button" class="inbox" aria-label="消息与草稿箱" @click="show">
    <el-icon><Bell /></el-icon><sup v-if="unread">{{ Math.min(unread, 99) }}</sup>
  </button>
  <el-drawer v-model="visible" title="消息与草稿箱" size="min(100vw, 430px)" append-to-body>
    <el-tabs v-model="tab">
      <el-tab-pane label="消息" name="messages">
        <div class="tools">
          <span>站内动态 · {{ unread }} 条未读</span>
          <el-button text size="small" @click="markAll">全部已读</el-button>
        </div>
        <p v-if="error">部分数据暂不可用 <el-button size="small" @click="refresh">重试</el-button></p>
        <p v-if="!rows.length && !error">暂时没有新进度。有申请、工单或订阅更新时会显示在这里。</p>
        <button v-for="row in rows" :key="row.key" type="button" class="item" :class="{ fresh: !seen.includes(row.key) }" @click="go(row)">
          <strong><em v-if="row.priority && !seen.includes(row.key)">待处理</em>{{ row.title }}</strong>
          <span>{{ row.hint }}</span>
        </button>
        <router-link to="/profile" @click="visible = false">管理消息偏好 →</router-link>
      </el-tab-pane>
      <el-tab-pane :label="'草稿箱 · ' + drafts.length" name="drafts">
        <p>仅保存你主动选择的表单文字。7 天后失效，提交时请重新选择附件。</p>
        <p v-if="draftLoading" role="status">正在读取草稿…</p>
        <p v-else-if="draftError" role="alert">草稿暂时无法加载 <el-button size="small" @click="loadDrafts">重试</el-button></p>
        <p v-else-if="!drafts.length">还没有草稿。填写申请表时可选择“保存草稿”。</p>
        <div v-for="d in drafts" :key="d.revision" class="item">
          <b>{{ service(d)?.name || '事项已下线' }}</b>
          <span>{{ d.savedAt }} 保存 · 已填 {{ Object.keys(d.form).length }} 个字段</span>
          <el-button size="small" type="primary" plain :disabled="!service(d)" @click="resume(d)">继续填写</el-button>
          <el-popconfirm title="确认删除这份草稿？" @confirm="remove(d)">
            <template #reference><el-button size="small" text>删除</el-button></template>
          </el-popconfirm>
        </div>
      </el-tab-pane>
    </el-tabs>
  </el-drawer>
  <ApplyDialog v-if="draft" v-model="editing" :draft="draft" :service="service(draft)" @submitted="submitted" />
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ticketRoute } from '@/utils/tickets'
import { useUserStore } from '@/store/user'
import { listApplications, aiTickets, listDrafts, listServices, deleteDraft, aiPolicies, expiringDrafts } from '@/api'
import ApplyDialog from './ApplyDialog.vue'
const router = useRouter()
const user = useUserStore()
const visible = ref(false)
const editing = ref(false)
const error = ref(false)
const tab = ref('messages')
const drafts = ref([])
const draftLoading = ref(false)
const draftError = ref(false)
const catalog = ref([])
const draft = ref(null)
const rows = ref([])
const seenKey = user.preferenceKey + '.seen'
const seen = ref([])
try { seen.value = JSON.parse(localStorage.getItem(seenKey) || '[]') } catch { /* 当前标签页内使用 */ }
const unread = computed(() => rows.value.filter(r => !seen.value.includes(r.key)).length)
const service = d => catalog.value.find(s => s.code === d.serviceCode)
function markAll() {
  seen.value = rows.value.map(r => r.key)
  remember()
}
function remember() {
  try { localStorage.setItem(seenKey, JSON.stringify(seen.value.slice(-300))) } catch { /* 可用内存 */ }
}
function go(row) {
  if (!seen.value.includes(row.key)) seen.value.push(row.key)
  remember()
  if (row.draft) {
    tab.value = 'drafts'
    return
  }
  visible.value = false
  router.push(row.to)
}
let request = 0
async function refresh() {
  if (!user.isStudent || document.hidden) return
  const id = ++request
  const prefs = user.preferences
  const results = await Promise.allSettled([
    prefs.applications ? listApplications() : [], prefs.tickets ? aiTickets({ limit: 30 }) : null,
    prefs.policies ? aiPolicies() : null, prefs.drafts ? expiringDrafts() : []
  ])
  if (id !== request) return
  error.value = results.some(r => r.status === 'rejected')
  const [apps, tickets, policies, expiring] = results.map(r => r.value)
  const updates = (apps || []).map(a => ({
    key: [a.appNo, a.status, a.updatedAt].join('-'), title: a.serviceName + ' · ' + a.status,
    hint: a.updatedAt + (a.status === '已驳回' ? ' · 查看意见并补交' : ' · 查看详情'),
    priority: a.status === '已驳回',
    to: { path: '/applications', query: { appNo: a.appNo } }
  }))
  for (const t of tickets?.tickets || []) {
    const time = t.updated_at || t.created_at
    updates.push({ key: [t.ticket_id,t.status,time].join('-'), title: '报修 · ' + t.status,
      hint: time + ' · ' + t.ticket_id, to: ticketRoute(t.ticket_id) })
  }
  for (const p of policies?.versions || []) {
    if (p.reminder) updates.push({ key: p.id + p.version + p.reminder,
      title: p.name + ' · ' + p.reminder, hint: p.closes + ' · 查看通知', to: '/knowledge' })
  }
  for (const d of expiring || []) {
    const time = new Date(d.expiresAt * 1000).toLocaleString('zh-CN', {
      month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'
    })
    updates.push({ key: 'draft-' + d.serviceCode + '-' + d.revision, priority: true, draft: true,
      title: (service(d)?.name || '申请') + '草稿即将过期', hint: time + ' 到期 · 打开草稿箱' })
  }
  rows.value = updates.sort((a,b) => Number(!!b.priority) - Number(!!a.priority) || b.hint.localeCompare(a.hint))
}
async function loadDrafts() {
  if (draftLoading.value) return
  draftLoading.value = true
  draftError.value = false
  drafts.value = []
  try { [drafts.value, catalog.value] = await Promise.all([listDrafts(), listServices()]) }
  catch { draftError.value = true }
  finally { draftLoading.value = false }
}
async function show(which) {
  visible.value = true
  tab.value = which === 'drafts' ? 'drafts' : 'messages'
  await loadDrafts()
  refresh()
}
async function remove(d) {
  await deleteDraft({ serviceCode: d.serviceCode, revision: d.revision })
  refresh()
  await loadDrafts()
}
function resume(d) {
  draft.value = d
  visible.value = false
  editing.value = true
}
function submitted(result) {
  draft.value = null
  router.push({ path: '/applications', query: { appNo: result.appNo } })
}
const showDrafts = () => show('drafts')
const onVisible = () => { if (!document.hidden) refresh() }
let timer
onMounted(() => {
  refresh()
  timer = setInterval(refresh, 90000)
  window.addEventListener('campus-updated', refresh)
  document.addEventListener('visibilitychange', onVisible)
  window.addEventListener('campus-drafts', showDrafts)
})
onUnmounted(() => {
  request++
  clearInterval(timer)
  window.removeEventListener('campus-updated', refresh)
  document.removeEventListener('visibilitychange', onVisible)
  window.removeEventListener('campus-drafts', showDrafts)
})
</script>

<style scoped>
.inbox { display: inline-flex; position: relative; align-items: center; justify-content: center; background: #f4f7fb; color: #335685; border: 1px solid #dce6f2; border-radius: 10px; width: 34px; height: 34px; cursor: pointer; font-size: 18px; }
.inbox sup { position: absolute; top: -5px; right: -5px; font: 600 11px/17px sans-serif; min-width: 17px; background: #255fe0; color: white; border-radius: 12px; }
.tools { display: flex; align-items: center; justify-content: space-between; }
.item { color: #223754; background: #f7f9fc; border: 1px solid #e6ecf5; border-radius: 12px; padding: 14px; margin-bottom: 10px; width: 100%; text-align: left; font-size: 14px; }
button.item { cursor: pointer; }
.fresh { border-left: 3px solid #2861db; background: #f1f6ff; }
.item em { display: inline-block; color: #944400; font: 12px/20px sans-serif; background: #fff0d4; padding: 0 6px; border-radius: 6px; margin-right: 7px; }
.item span, .tools span, p { display: block; color: #546986; font-size: 13px; line-height: 1.7; margin: 5px 0; }
</style>
