<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>办事大厅</h1>
        <p>9 类高频校园事项，选择卡片即可发起；也可以直接在智能办事里说一句话。</p>
      </div>
      <el-input
        v-model="keyword"
        placeholder="搜索事项，如：在读证明、请假、场地"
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
        :class="{ active: activeCat === cat }"
        @click="activeCat = cat"
      >
        {{ cat }}
      </button>
    </div>

    <div v-if="filtered.length" class="service-grid">
      <article
        v-for="item in filtered"
        :key="item.code"
        class="service-card"
        @click="openDetail(item)"
      >
        <div class="card-top">
          <span class="tag cyan">{{ item.category }}</span>
          <span class="sla">{{ item.sla }}</span>
        </div>
        <h3>{{ item.name }}</h3>
        <p>{{ item.summary }}</p>
        <div class="card-foot">
          <span class="dept">{{ item.department }}</span>
          <span class="go">{{ isStudent ? '立即办理' : '查看流程' }} <el-icon><Right /></el-icon></span>
        </div>
      </article>
    </div>
    <div v-else class="empty">没有匹配的事项</div>

    <el-drawer v-model="drawer" :title="current?.name || ''" size="440px" append-to-body>
      <div v-if="current" class="detail">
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
            <li v-for="mat in current.materials" :key="mat.label">
              {{ mat.label }}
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
          立即办理
        </el-button>
        <p v-else class="muted tip">当前身份为{{ role }}，可在事项中心查看流转进度。</p>
      </div>
    </el-drawer>

    <ApplyDialog v-model="applyVisible" :service="current" @submitted="onSubmitted" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { listServices } from '@/api'
import { useUserStore } from '@/store/user'
import ApplyDialog from '@/components/ApplyDialog.vue'

const router = useRouter()
const userStore = useUserStore()
const isStudent = computed(() => userStore.isStudent)
const role = computed(() => userStore.role)

const services = ref([])
const keyword = ref('')
const activeCat = ref('全部')
const drawer = ref(false)
const current = ref(null)
const applyVisible = ref(false)

const categories = computed(() => {
  const set = new Set(services.value.map((s) => s.category))
  return ['全部', ...Array.from(set)]
})

const filtered = computed(() => {
  const kw = keyword.value.trim()
  return services.value.filter((s) => {
    const catOk = activeCat.value === '全部' || s.category === activeCat.value
    const kwOk =
      !kw ||
      s.name.includes(kw) ||
      s.summary.includes(kw) ||
      s.department.includes(kw) ||
      (s.keywords || []).some((k) => k.includes(kw))
    return catOk && kwOk
  })
})

function openDetail(item) {
  current.value = item
  drawer.value = true
}

function apply(item) {
  current.value = item
  drawer.value = false
  applyVisible.value = true
}

function onSubmitted() {
  ElMessage.success('可在“我的事项”查看审批进度')
  router.push('/applications')
}

onMounted(async () => {
  try {
    services.value = (await listServices()) || []
  } catch {
    services.value = []
  }
})
</script>

<style scoped>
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
  background: rgba(255, 255, 255, 0.03);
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
  color: #04121f;
  background: linear-gradient(135deg, #38bdf8, #22d3ee);
  border-color: transparent;
  box-shadow: 0 8px 20px rgba(34, 211, 238, 0.24);
}

.service-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(268px, 1fr));
  gap: 16px;
}

.service-card {
  position: relative;
  padding: 20px;
  border-radius: 16px;
  border: 1px solid var(--line);
  background: linear-gradient(160deg, rgba(20, 32, 54, 0.86), rgba(12, 20, 35, 0.82));
  cursor: pointer;
  transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.service-card:hover {
  transform: translateY(-3px);
  border-color: rgba(56, 189, 248, 0.42);
  box-shadow: 0 18px 40px rgba(0, 0, 0, 0.32);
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
