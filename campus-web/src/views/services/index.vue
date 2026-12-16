<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>办事大厅</h1>
        <p>选择事项查看办理流程，也可以在智能办事里描述需求。</p>
      </div>
      <el-input
        v-model="keyword"
        placeholder="搜索事项，如在读证明、请假、机房预约"
        prefix-icon="Search"
        clearable
        class="search"
      />
    </div>

    <div class="cat-bar">
      <button
        v-for="cat in categories"
        :key="cat"
        class="cat"
        :aria-pressed="activeCat === cat"
        :class="{ active: activeCat === cat }"
        @click="activeCat = cat"
      >
        {{ cat }}
      </button>
    </div>

    <div v-if="loading" class="empty" role="status">正在加载办事项目…</div>
    <div v-else-if="failed" class="empty" role="alert">校内事项暂时无法加载
      <el-button link type="primary" @click="load">重新加载</el-button>
    </div>
    <div v-if="!loading && filtered.length" class="service-grid">
      <component
        v-for="item in filtered"
        :is="item === lab ? 'a' : 'article'"
        :key="item.code"
        v-bind="item === lab ? labLink : { role: 'button', tabindex: 0 }"
        @keydown.enter="item !== lab && openDetail(item)"
        @keydown.space.prevent="item !== lab && openDetail(item)"
        class="service-card"
        @click="item !== lab && openDetail(item)"
      >
        <div class="card-top">
          <span class="tag cyan">{{ item.category }}</span>
          <span class="sla">{{ item.sla }}</span>
        </div>
        <h3>{{ item.name }}</h3>
        <p>{{ item.summary }}</p>
        <div class="card-foot">
          <span class="dept">{{ item.department }}</span>
          <span v-if="item === lab" class="go">前往预约 <el-icon><TopRight /></el-icon></span>
          <span v-else class="go">{{ isStudent ? '立即办理' : '查看流程' }} <el-icon><Right /></el-icon></span>
        </div>
      </component>
    </div>
    <div v-else-if="!loading && !failed" class="empty">没有匹配的事项
      <el-button link type="primary" @click="activeCat = '全部'; keyword = ''">清除筛选</el-button>
    </div>

    <el-drawer v-model="drawer" :title="current?.name || ''" size="min(440px, 100vw)" append-to-body>
      <div v-if="current" class="detail">
        <div v-if="saved" class="saved">
          <span>已有草稿<small>{{ saved.savedAt }} 保存</small></span>
          <el-button type="primary" size="small" @click="apply(current, saved)">继续填写</el-button>
        </div>
        <div class="detail-tags">
          <span class="tag cyan">{{ current.category }}</span>
          <span class="tag gray">{{ current.department }}</span>
          <span class="tag green">承诺 {{ current.sla }}</span>
        </div>
        <p class="detail-desc">{{ current.description }}</p>

        <div class="detail-block">
          <h4>需要填写</h4>
          <ul>
            <li v-for="field in current.fields || []" :key="field.key">
              {{ field.label }}
              <span v-if="field.required" class="req">必填</span>
            </li>
          </ul>
        </div>

        <div class="detail-block">
          <h4>需要材料</h4>
          <ul v-if="(current.materials || []).length">
            <li v-for="mat in current.materials" :key="(mat.award || '') + mat.label">
              {{ mat.award ? mat.award + " · " : "" }}{{ mat.label }}
              <span v-if="mat.required" class="req">必传</span>
              <small>{{ mat.desc }}</small>
            </li>
          </ul>
          <p v-else class="muted">本事项无需上传材料</p>
        </div>

        <el-button
          v-if="isStudent"
          type="primary"
          class="apply-btn"
          @click="apply(current)"
        >
          {{ saved ? '另填新申请' : '立即办理' }}
        </el-button>
        <p v-else class="muted tip">当前身份为{{ role }}，可在事项中心查看流转进度。</p>
      </div>
    </el-drawer>

    <ApplyDialog v-model="applyVisible" :service="current" :draft="pickedDraft" @submitted="onSubmitted" />
  </div>
</template>

<script setup>
import { receipt } from '@/utils/applicationForm'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { listServices, listDrafts } from '@/api'
import { labLink } from '@/utils/labwise'
import { useUserStore } from '@/store/user'
import ApplyDialog from '@/components/ApplyDialog.vue'

const router = useRouter()
const userStore = useUserStore()
const isStudent = computed(() => userStore.isStudent)
const role = computed(() => userStore.role)

const services = ref([])
const loading = ref(true)
const failed = ref(false)
const saved = ref(null)
const pickedDraft = ref(null)
const keyword = ref('')
const activeCat = ref('全部')
const drawer = ref(false)
const current = ref(null)
const applyVisible = ref(false)

// 大厅外链不进入校内申请、审批或统计流程。
const lab = {
  code: 'external-lab',
  name: '实验室机房预约',
  category: '后勤服务',
  department: 'lab.nebulark.me',
  sla: '外部系统',
  summary: '前往实验室预约系统，选择机房和使用时段。',
  keywords: ['实验室预约', '预约实验室', '预约机房', '电脑室', '计算机房', '上机', 'labwise']
}
const catalog = computed(() => {
  const items = [...services.value]
  const venue = items.findIndex(s => s.name === '场地预约')
  items.splice(venue === -1 ? items.length : venue + 1, 0, lab)
  return items
})

const categories = computed(() => {
  const set = new Set(catalog.value.map((s) => s.category))
  return ['全部', ...Array.from(set)]
})

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return catalog.value.filter((s) => {
    const catOk = activeCat.value === '全部' || s.category === activeCat.value
    const kwOk =
      !kw ||
      [s.name, s.summary, s.department, ...(s.keywords || [])].some(text => text?.toLowerCase().includes(kw))
    return catOk && kwOk
  })
})

let sequence = 0
async function openDetail(item) {
  const id = ++sequence
  saved.value = null
  current.value = item
  drawer.value = true
  if (!isStudent.value) return
  try {
    const drafts = await listDrafts(item.code)
    if (id === sequence && drawer.value) saved.value = drafts.find(d => d.serviceCode === item.code)
  } catch { /* 草稿加载失败时仍可新建申请 */ }
}

function apply(item, draft = null) {
  pickedDraft.value = draft
  current.value = item
  drawer.value = false
  applyVisible.value = true
}

function onSubmitted(result) {
  router.push(receipt(result))
}

onMounted(load)
async function load() {
  loading.value = true
  failed.value = false
  try {
    services.value = (await listServices()) || []
  } catch {
    failed.value = true
    services.value = []
  } finally { loading.value = false }
}
</script>

<style scoped>
.empty { padding: 25px 0; color: var(--ink-3); text-align: center; }
.saved { padding: 13px; margin-bottom: 16px; background: #edf5ff; border-radius: 12px; display: flex; align-items: center; justify-content: space-between; gap: 10px; color: #2256a8; font-size: 14px; }
.saved small { display: block; margin-top: 4px; color: var(--ink-3); }
.service-card:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
.search {
  width: min(320px, 100%);
}

.cat-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
  margin-bottom: 18px;
}

.cat {
  padding: 7px 15px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: #ffffff;
  color: var(--ink-3);
  font-size: 12.5px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.cat:hover {
  color: var(--ink-1);
  border-color: var(--line-strong);
}

.cat.active {
  color: #ffffff;
  background: var(--accent);
  border-color: var(--accent);
}

.service-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(268px, 100%), 1fr));
  gap: 16px;
}

.service-card {
  position: relative;
  padding: 20px;
  border-radius: 16px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.78);
  cursor: pointer;
  transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
  display: flex;
  flex-direction: column;
  gap: 10px;
  box-shadow: var(--shadow-1);
}

a.service-card { color: inherit; }
a.service-card:hover { opacity: 1; }
a.service-card:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }

.service-card:hover {
  transform: translateY(-3px);
  border-color: rgba(37, 99, 235, 0.28);
  box-shadow: var(--shadow-2);
}

.card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.sla {
  font-size: 11.5px;
  color: var(--ink-4);
}

.service-card h3 {
  margin: 2px 0 0;
  font-size: 16.5px;
  font-weight: 600;
}

.service-card p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--ink-3);
  min-height: 44px;
}

.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 4px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}

.dept {
  font-size: 11.5px;
  color: var(--ink-4);
}

.go {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 12.5px;
  color: var(--accent);
}

.detail-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.detail-desc {
  margin: 16px 0 0;
  font-size: 13px;
  line-height: 1.75;
  color: var(--ink-3);
}

.detail-block {
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px dashed var(--line-strong);
}

.detail-block h4 {
  margin: 0 0 10px;
  font-size: 13.5px;
  color: var(--ink-1);
}

.detail-block ul {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.detail-block li {
  font-size: 12.5px;
  color: var(--ink-2);
}

.detail-block li small {
  display: block;
  margin-top: 2px;
  color: var(--ink-4);
  font-size: 11px;
}

.req {
  margin-left: 6px;
  font-size: 10.5px;
  color: var(--danger);
}

.apply-btn {
  width: 100%;
  margin-top: 26px;
  min-height: 44px;
}

.tip {
  margin-top: 22px;
}
</style>
