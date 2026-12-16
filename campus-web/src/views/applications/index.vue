<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>{{ title }}</h1>
        <p>{{ subtitle }}</p>
      </div>
      <div class="head-actions">
        <el-input
          v-model="keyword"
          class="search"
          :placeholder="userStore.presenting || isStudent ? '搜索编号或事项' : '搜索编号、事项或申请人'"
          prefix-icon="Search"
          clearable
        />
        <el-button v-if="isStudent" type="primary" @click="router.push('/services')">
          <el-icon><Plus /></el-icon> 发起事项
        </el-button>
      </div>
    </div>

    <div class="filter-bar">
      <button
        v-for="tab in statusTabs"
        :key="tab"
        class="filter-tab"
        :class="{ active: activeStatus === tab }"
        :aria-pressed="activeStatus === tab"
        @click="selectStatus(tab)"
      >
        {{ tab }}
        <em v-if="!loading && !loadFailed">{{ countOf(tab) }}</em>
      </button>
    </div>

    <div v-if="loading" class="empty" role="status">正在读取事项…</div>
    <div v-else-if="loadFailed" class="empty" role="alert">
      事项暂时无法加载 <el-button link type="primary" @click="load">重新加载</el-button>
    </div>
    <div v-else-if="filtered.length" class="app-list">
      <div v-if="applications.length >= 200" class="muted">当前列表及筛选范围为最近 200 件事项。</div>
      <article
        v-for="item in filtered"
        :key="item.appNo"
        class="app-row"
        role="button"
        tabindex="0"
        @keydown.enter.prevent="openDetail(item)"
        @keydown.space.prevent="openDetail(item)"
        @click="openDetail(item)"
      >
        <div class="app-main">
          <div class="app-title">
            <strong>{{ item.serviceName }}</strong>
            <span class="tag" :class="statusClass(item.status)">{{ item.status }}</span>
          </div>
          <div class="app-meta">
            <span class="mono">{{ item.appNo }}</span>
            <span>{{ item.category }}</span>
            <span v-if="!isStudent">{{ userStore.presenting ? '申请人' : item.ownerName + ' · ' + item.ownerDept }}</span>
            <span>{{ item.createdAt }}</span>
          </div>
        </div>
        <div class="app-side">
          <span class="dept">{{ item.department }}</span>
          <el-icon><ArrowRight /></el-icon>
        </div>
      </article>
    </div>
    <div v-else-if="activeStatus !== '全部' || keyword.trim()" class="empty">
      {{ applications.length >= 200 ? '最近 200 件事项中没有匹配结果' : '没有符合筛选条件的事项' }}
      <el-button link type="primary" @click="clearFilters">清除筛选</el-button>
    </div>
    <div v-else class="empty">
      {{ isStudent ? '还没有事项记录，去办事大厅发起第一件吧' : '当前没有需要处理的事项' }}
    </div>

    <el-drawer v-model="drawer" :title="current?.serviceName || '事项详情'" size="min(520px, 100vw)" append-to-body>
      <div v-if="current" class="detail">
        <div class="detail-head">
          <div class="detail-tags">
            <span class="tag" :class="statusClass(current.status)">{{ current.status }}</span>
            <span class="tag gray">{{ current.category }}</span>
            <span class="tag cyan">{{ current.department }}</span>
          </div>
          <span class="mono">{{ current.appNo }}</span>
        </div>

        <p v-if="sla && ['待审批','办理中'].includes(current.status)" class="muted">参考办理时长 · {{ sla }}，具体进度以流转记录为准</p>
        <div class="progress">
          <div
            v-for="(step, idx) in stepDefs"
            :key="step.key"
            class="progress-step"
            :class="stepState(idx)"
          >
            <span class="progress-node">
              <el-icon v-if="stepState(idx) === 'done'"><Check /></el-icon>
              <el-icon v-else-if="stepState(idx) === 'error'"><Close /></el-icon>
              <span v-else>{{ idx + 1 }}</span>
            </span>
            <span class="progress-label">{{ step.label }}</span>
            <span v-if="idx < stepDefs.length - 1" class="progress-line"></span>
          </div>
        </div>

        <div class="info-grid">
          <div><span>申请人</span><strong>{{ userStore.presenting ? '已隐藏' : current.ownerName }}</strong></div>
          <div><span>院系</span><strong>{{ userStore.presenting ? '已隐藏' : current.ownerDept || '—' }}</strong></div>
          <div><span>提交时间</span><strong>{{ current.createdAt }}</strong></div>
          <div><span>办结时间</span><strong>{{ current.completedAt || '—' }}</strong></div>
        </div>

        <p v-if="detailLoading" class="muted" role="status">正在读取详细信息…</p>
        <p v-else-if="detailFailed" class="muted" role="alert">
          目前仅显示事项摘要 <el-button link type="primary" @click="openDetail(current)">重新加载详情</el-button>
        </p>
        <template v-else>
        <section class="block">
          <h4>填写内容</h4>
          <div class="form-grid">
            <div v-for="(value, key) in current.form" :key="key" class="form-item">
              <span>{{ labelOf(current.serviceCode, key) }}</span>
              <strong>{{ userStore.presenting ? '内容已隐藏' : value || '—' }}</strong>
            </div>
          </div>
        </section>

        <section v-if="(current.materials || []).length" class="block">
          <h4>材料</h4>
          <div class="materials">
            <div v-for="mat in current.materials" :key="mat.label" class="material">
              <div>
                <strong>{{ mat.label }}</strong>
                <span>{{ mat.imagePath ? '已上传' : '未上传' }}</span>
              </div>
              <el-button
                v-if="mat.imagePath"
                size="small"
                @click="preview(mat.url)"
              >
                查看
              </el-button>
            </div>
          </div>
        </section>

        <section v-if="current.result || current.rejectReason" class="block">
          <h4>办理意见</h4>
          <div class="result-box" :class="{ danger: current.rejectReason }">
            {{ current.result || current.rejectReason }}
          </div>
        </section>

        <section class="block">
          <h4>流转记录</h4>
          <div class="timeline">
            <div v-for="(log, idx) in current.logs || []" :key="idx" class="tl-item">
              <span class="tl-dot" :class="{ first: idx === 0 }"></span>
              <div class="tl-body">
                <div class="tl-head">
                  <strong>{{ log.action }}</strong>
                  <span>{{ log.createdAt }}</span>
                </div>
                <p v-if="log.note">{{ log.note }}</p>
                <small>{{ userStore.presenting ? '已隐藏' : log.operator }}</small>
              </div>
            </div>
          </div>
        </section>

        <div v-if="(current.actions || []).length" class="actions">
          <el-button
            v-for="act in current.actions"
            :key="act"
            :type="act === 'reject' || act === 'return' ? 'danger' : act === 'cancel' ? 'default' : 'primary'"
            @click="openAction(act)"
          >
            {{ actionLabel(act) }}
          </el-button>
        </div>
        </template>
      </div>
    </el-drawer>

    <ApplyDialog v-if="editService" v-model="editing" :service="editService" :previous="current" @submitted="afterEdit" />
    <el-dialog v-model="actionVisible" :title="actionLabel(action)" width="min(420px, 94vw)" append-to-body>
      <p class="action-tip">{{ actionTip }}</p>
      <el-input
        v-model="actionNote"
        type="textarea"
        :rows="3"
        maxlength="500"
        show-word-limit
        :placeholder="noteRequired ? '请填写原因（必填）' : '可填写补充说明（选填）'"
      />
      <template #footer>
        <el-button @click="actionVisible = false">取消</el-button>
        <el-button type="primary" :loading="acting" @click="doAction">确认</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="previewVisible" title="材料预览" width="min(640px, 94vw)" append-to-body @closed="clearPreview">
      <img v-if="previewUrl" :src="previewUrl" class="preview-img" alt="材料预览" />
      <div v-else class="empty">材料文件不存在</div>
    </el-dialog>
  </div>
</template>

<script setup>
import ApplyDialog from '@/components/ApplyDialog.vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  applicationAction,
  fetchUploadBlob,
  getApplication,
  listApplications,
  listServices
} from '@/api'
import { useUserStore } from '@/store/user'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const isStudent = computed(() => userStore.isStudent)

const applications = ref([])
const services = ref([])
const loading = ref(true)
const loadFailed = ref(false)
const detailLoading = ref(false)
const detailFailed = ref(false)
const keyword = ref('')
const drawer = ref(false)
const current = ref(null)

const actionVisible = ref(false)
const actionNote = ref('')
const action = ref('')
const acting = ref(false)

const previewVisible = ref(false)
const previewUrl = ref('')

const title = computed(() => {
  if (userStore.isCounselor) return '审批中心'
  if (userStore.isStaff) return '受理台'
  if (userStore.isAdmin) return '全部事项'
  return '我的事项'
})

const subtitle = computed(() => {
  if (userStore.isCounselor) return '核对信息后审批，通过即自动流转至办事员。'
  if (userStore.isStaff) return '办理中的事项在这里办结或退回，结果会同步给申请人。'
  if (userStore.isAdmin) return '全校事项统一视图，可按状态筛选并追踪流转。'
  return '查看每一件事项的审批、办理与结果。'
})

const statusTabs = ['全部', '待审批', '办理中', '已完成', '已驳回', '已撤销']
const activeStatus = computed(() => statusTabs.includes(route.query.status) ? route.query.status : '全部')

function selectStatus(status) {
  router.replace({ path: '/applications', query: status === '全部' ? {} : { status } })
}

function clearFilters() {
  keyword.value = ''
  selectStatus('全部')
}

const matches = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return applications.value
  return applications.value.filter(a =>
    a.serviceName.toLowerCase().includes(kw) ||
    a.appNo.toLowerCase().includes(kw) ||
    (!userStore.presenting && !isStudent.value && (a.ownerName || '').toLowerCase().includes(kw))
  )
})
const filtered = computed(() => activeStatus.value === '全部' ? matches.value :
  matches.value.filter(a => a.status === activeStatus.value))

const stepDefs = [
  { key: 'submit', label: '提交申请' },
  { key: 'approve', label: '辅导员审批' },
  { key: 'handle', label: '办事员办结' }
]

const stepIndex = computed(() => {
  const status = current.value?.status
  if (status === '待审批') return 1
  if (status === '办理中') return 2
  if (status === '已完成') return 2
  if (status === '已驳回') return current.value?.logs?.at(-1)?.action === '办理退回' ? 2 : 1
  if (status === '已撤销') return 0
  return 0
})

function stepState(idx) {
  const status = current.value?.status
  if (status === '已撤销') {
    return idx === 0 ? 'error' : 'wait'
  }
  if (status === '已驳回') {
    if (idx < stepIndex.value) return 'done'
    if (idx === stepIndex.value) return 'error'
    return 'wait'
  }
  if (idx < stepIndex.value) return 'done'
  if (idx === stepIndex.value) return status === '已完成' ? 'done' : 'active'
  return 'wait'
}

const actionTip = computed(() => {
  if (action.value === 'approve') return '通过后事项将转交办事员办理。'
  if (action.value === 'reject') return '驳回后申请人会看到你填写的原因。'
  if (action.value === 'complete') return '办结后申请人会收到办理结果。'
  if (action.value === 'return') return '退回后申请人会看到你填写的原因。'
  return '撤销后该事项不再进入审批流程。'
})

const noteRequired = computed(() => ['reject', 'return'].includes(action.value))

function countOf(status) {
  return status === '全部' ? matches.value.length : matches.value.filter(a => a.status === status).length
}

function statusClass(status) {
  return {
    待审批: 'amber',
    办理中: 'cyan',
    已完成: 'green',
    已驳回: 'red',
    已撤销: 'gray'
  }[status] || 'gray'
}

function actionLabel(act) {
  return {
    approve: '审批通过',
    resubmit: '修改并补交',
    reject: '驳回',
    complete: '办结',
    return: '退回',
    cancel: '撤销'
  }[act] || act
}

function labelOf(code, key) {
  const service = services.value.find((s) => s.code === code)
  const field = (service?.fields || []).find((f) => f.key === key)
  return field?.label || key
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    applications.value = (await listApplications()) || []
  } catch {
    loadFailed.value = true
  } finally {
    loading.value = false
  }
}

// 只从当前账号可见的列表定位工作台选中的事项。
watch([() => route.query.appNo, loading], ([appNo, busy]) => {
  if (busy || loadFailed.value || route.path !== '/applications' || !appNo || drawer.value) return
  const item = applications.value.find(row => row.appNo === appNo)
  if (item) openDetail(item)
  else ElMessage.info('当前列表中未找到这件事项')
})

watch(drawer, visible => {
  if (!visible && route.path === '/applications' && route.query.appNo) selectStatus(activeStatus.value)
})

let detailRequest = 0
async function openDetail(item) {
  const id = ++detailRequest
  current.value = item
  drawer.value = true
  detailLoading.value = true
  detailFailed.value = false
  try {
    const detail = await getApplication(item.appNo)
    if (id === detailRequest) current.value = detail
  } catch {
    if (id === detailRequest) detailFailed.value = true
  } finally {
    if (id === detailRequest) detailLoading.value = false
  }
}

const editing = ref(false)
const editService = computed(() => services.value.find(s => s.code === current.value?.serviceCode))
const sla = computed(() => editService.value?.sla)
async function afterEdit(result) {
  current.value = result
  await load()
}
function openAction(act) {
  if (act === 'resubmit') {
    if (!editService.value) return ElMessage.warning('事项模板不可用，请联系办理部门')
    editing.value = true
    return
  }
  action.value = act
  actionNote.value = ''
  actionVisible.value = true
}

async function doAction() {
  if (!current.value || acting.value) return
  if (noteRequired.value && !actionNote.value.trim()) {
    ElMessage.warning('请填写原因')
    return
  }
  acting.value = true
  try {
    const updated = await applicationAction(current.value.appNo, {
      action: action.value,
      note: actionNote.value.trim()
    })
    current.value = updated
    window.dispatchEvent(new Event("campus-updated"))
    actionVisible.value = false
    ElMessage.success('操作成功')
    await load()
    if (isStudent.value && action.value === 'cancel') {
      drawer.value = false
    }
  } catch {
    // 拦截器已提示
  } finally {
    acting.value = false
  }
}

function clearPreview() {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = ''
}
onBeforeUnmount(clearPreview)

async function preview(url) {
  if (userStore.presenting) return ElMessage.info('匿名演示不展示原始附件')
  if (!url) return
  try {
    const res = await fetchUploadBlob(url)
    const blob = res.data instanceof Blob ? res.data : new Blob([res.data])
    clearPreview()
    previewUrl.value = URL.createObjectURL(blob)
    previewVisible.value = true
  } catch {
    ElMessage.warning('材料文件不存在或无权查看')
  }
}

onMounted(async () => {
  await Promise.all([
    load(),
    listServices()
      .then((list) => {
        services.value = list || []
      })
      .catch(() => {
        services.value = []
      })
  ])
})
</script>

<style scoped>
.head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.search {
  width: 240px;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
  margin-bottom: 18px;
}

.filter-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 15px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: #f8fafc;
  color: var(--ink-3);
  font-size: 12.5px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.filter-tab em {
  font-style: normal;
  font-size: 11px;
  color: var(--ink-4);
}

.filter-tab:hover {
  color: var(--ink-1);
  border-color: var(--line-strong);
}

.filter-tab.active {
  color: #ffffff;
  background: var(--accent);
  border-color: var(--accent);
}

.filter-tab.active em {
  color: rgba(255, 255, 255, 0.78);
}

.app-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.app-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 20px;
  border-radius: 14px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.78);
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease, box-shadow 0.16s ease;
}

.app-row:hover {
  border-color: rgba(37, 99, 235, 0.28);
  background: #f7f9ff;
  box-shadow: var(--shadow-1);
}

.app-main {
  min-width: 0;
}

.app-title {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.app-title strong {
  font-size: 14.5px;
}

.app-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--ink-4);
}

.app-side {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
  color: var(--ink-4);
}

.app-side .dept {
  font-size: 11.5px;
}

.detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.detail-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.progress {
  display: flex;
  align-items: flex-start;
  margin-top: 22px;
  padding: 16px 14px;
  border-radius: 12px;
  background: #f8fafc;
  border: 1px solid var(--line);
}

.progress-step {
  position: relative;
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.progress-node {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 11.5px;
  font-family: 'JetBrains Mono', Consolas, monospace;
  color: var(--ink-4);
  background: #ffffff;
  border: 1px solid var(--line);
  z-index: 1;
}

.progress-label {
  font-size: 11.5px;
  color: var(--ink-4);
  white-space: nowrap;
}

.progress-line {
  position: absolute;
  top: 14px;
  left: calc(50% + 18px);
  right: calc(-50% + 18px);
  height: 1px;
  background: var(--line-strong);
}

.progress-step.done .progress-node {
  color: #ffffff;
  background: var(--accent);
  border-color: var(--accent);
}

.progress-step.done .progress-label {
  color: var(--ink-2);
}

.progress-step.done .progress-line {
  background: var(--accent);
}

.progress-step.active .progress-node {
  color: var(--accent);
  border-color: var(--accent);
  box-shadow: 0 0 0 4px rgba(37, 99, 235, 0.1);
}

.progress-step.active .progress-label {
  color: var(--accent);
}

.progress-step.error .progress-node {
  color: #fff;
  background: var(--danger);
  border-color: var(--danger);
}

.progress-step.error .progress-label {
  color: var(--danger);
}

.info-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-top: 18px;
  padding: 14px 16px;
  border-radius: 12px;
  background: #f8fafc;
  border: 1px solid var(--line);
}

.info-grid div {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.info-grid span {
  font-size: 11px;
  color: var(--ink-4);
}

.info-grid strong {
  font-size: 12.5px;
  color: var(--ink-2);
  font-weight: 500;
}

.block {
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px dashed var(--line-strong);
}

.block h4 {
  margin: 0 0 12px;
  font-size: 13.5px;
  color: var(--ink-1);
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.form-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid var(--line);
}

.form-item span {
  font-size: 11px;
  color: var(--ink-4);
}

.form-item strong {
  font-size: 12.5px;
  color: var(--ink-2);
  font-weight: 500;
  word-break: break-all;
}

.materials {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.material {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid var(--line);
}

.material div {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.material strong {
  font-size: 12.5px;
}

.material span {
  font-size: 11px;
  color: var(--ink-4);
}

.result-box {
  padding: 12px 14px;
  border-radius: 10px;
  font-size: 12.5px;
  line-height: 1.7;
  color: #047857;
  background: #ecfdf5;
  border: 1px solid #d1fae5;
}

.result-box.danger {
  color: #b91c1c;
  background: #fef2f2;
  border-color: #fecaca;
}

.timeline {
  display: flex;
  flex-direction: column;
}

.tl-item {
  display: flex;
  gap: 12px;
  padding-bottom: 16px;
  position: relative;
}

.tl-item:not(:last-child)::before {
  content: '';
  position: absolute;
  left: 5px;
  top: 14px;
  bottom: 0;
  width: 1px;
  background: var(--line-strong);
}

.tl-dot {
  width: 11px;
  height: 11px;
  flex-shrink: 0;
  margin-top: 3px;
  border-radius: 50%;
  border: 2px solid var(--accent);
  background: #ffffff;
}

.tl-dot.first {
  background: var(--accent);
}

.tl-body {
  min-width: 0;
}

.tl-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
}

.tl-head strong {
  font-size: 12.5px;
  color: var(--ink-1);
}

.tl-head span {
  font-size: 11px;
  color: var(--ink-4);
}

.tl-body p {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--ink-3);
  line-height: 1.6;
}

.tl-body small {
  display: block;
  margin-top: 4px;
  font-size: 11px;
  color: var(--ink-4);
}

.actions {
  display: flex;
  gap: 10px;
  margin-top: 26px;
  padding-top: 18px;
  border-top: 1px solid var(--line);
  flex-wrap: wrap;
}

.action-tip {
  margin: 0 0 12px;
  font-size: 12.5px;
  color: var(--ink-3);
}

.preview-img {
  width: 100%;
  border-radius: 10px;
  display: block;
}

@media (max-width: 720px) {
  .head-actions { width: 100%; }
  .search { flex: 1; min-width: 160px; }
  .filter-bar { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 7px; }
  .filter-tab { justify-content: center; padding: 9px 3px; }
  .progress { padding-inline: 4px; }
  .app-row { padding: 14px; gap: 8px; }
  .app-meta { gap: 5px 10px; }
  .info-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .app-side .dept {
    display: none;
  }
}
</style>
