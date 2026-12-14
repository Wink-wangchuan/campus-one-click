<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>办事指南</h1>
        <p>查办理条件、材料和时间，找到原文后可以直接继续咨询。</p>
      </div>
      <span class="chip plain">
        <span class="status-dot" :class="{ down: !docs.length }"></span>
        {{ docs.length ? `${docs.length} 篇指南` : '正在读取指南' }}
      </span>
    </div>

    <div class="card">
      <div class="search-bar">
        <el-input
          v-model="query"
          placeholder="输入关键词，例如：在读证明、请假、校园卡、场地"
          clearable
          @keyup.enter="search"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-select v-model="category" placeholder="全部分类" clearable style="width: 150px">
          <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
        </el-select>
        <el-button type="primary" :loading="loading" @click="search">查询</el-button>
      </div>

      <details class="library"><summary>按指南名称查找</summary><div class="doc-row">

        <span
          v-for="doc in docs"
          :key="doc.doc_id"
          class="chip"
          @click="useDoc(doc)"
        >
          {{ doc.title }}
        </span>
        <span v-if="!docs.length" class="muted">（AI 引擎未连接）</span>
      </div></details>
    </div>
    <PolicyLibrary />
    <div v-if="searched" class="card search-result">
      <div class="card-title">
        <h2>查询结果</h2>
        <el-button text @click="searched = false">返回常用指南</el-button>
        <span class="tag" :class="result.hit ? 'green' : 'gray'">
          {{ result.hit ? '找到相关小节' : '仅供对照，请核实' }}
        </span>
      </div>

      <div v-for="chunk in result.chunks" :key="chunk.chunk_id" class="chunk">
        <div class="chunk-head">
          <strong>{{ chunk.title }}</strong>
          <span class="muted">{{ chunk.section }}</span>
        </div>
        <p>{{ chunk.text }}</p>
        <el-button plain size="small" @click="askCampus(user, router, query)">继续咨询</el-button>
        <router-link v-if="user.isStudent" to="/services"> 前往办理 →</router-link>
      </div>
      <div v-if="!result.chunks?.length" class="empty">没有检索到相关内容，换个关键词试试</div>
    </div>

    <div v-if="!searched" class="guide-grid">
      <div v-for="guide in guides" :key="guide.title" class="guide-card">
        <span class="tag cyan">{{ guide.category }}</span>
        <h3>{{ guide.title }}</h3>
        <p>{{ guide.desc }}</p>
        <div class="links">
          <button @click="quick(guide.query, guide.category)">查看指南 →</button>
          <button @click="star(guide.title)">{{ stars.includes(guide.title) ? '★ 已收藏' : '☆ 收藏' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { askCampus } from '@/utils/intent'
import PolicyLibrary from '@/components/PolicyLibrary.vue'
import { useUserStore } from '@/store/user'
const user = useUserStore()
const router = useRouter()
const route = useRoute()
const stars = computed(() => user.preferences.stars)
function star(title) {
  user.setPreference('stars', stars.value.includes(title) ? stars.value.filter(t => t !== title) : [...stars.value, title])
}
import { onMounted, ref } from 'vue'
import { kbDocs, kbSearch } from '@/api'

const docs = ref([])
const categories = ['教务', '学工', '后勤', '图书馆', '校园卡']

const query = ref('')
const category = ref('')
const loading = ref(false)
const searched = ref(false)
const result = ref({ hit: false, score: 0, chunks: [] })

const guides = [
  { title: '在读证明与成绩单', category: '教务', desc: '在读证明、成绩单打印、缓考与档案借阅', query: '在读证明' },
  { title: '请假与销假', category: '学工', desc: '请假类型、审批层级、返校销假', query: '请假' },
  { title: '奖助学金', category: '学工', desc: '奖学金金额、评审条件与材料', query: '国家奖学金' },
  { title: '场地与宿舍', category: '后勤', desc: '场地预约、宿舍调换、水电服务', query: '场地预约' },
  { title: '校园卡服务', category: '校园卡', desc: '挂失、补办、充值与水电', query: '校园卡挂失' },
  { title: '图书馆服务', category: '图书馆', desc: '开放时间、借阅、续借与研讨间', query: '图书馆开放时间' }
]

async function loadDocs() {
  try {
    const data = await kbDocs()
    docs.value = data?.docs || []
  } catch {
    docs.value = []
  }
}

function useDoc(doc) {
  query.value = doc.title
  category.value = doc.category
  search()
}

function quick(q, cat) {
  query.value = q
  category.value = cat
  search()
}

async function search() {
  const q = query.value.trim()
  if (!q) return
  loading.value = true
  try {
    const data = await kbSearch({ q, category: category.value || undefined, k: 6 })
    result.value = data || { hit: false, score: 0, chunks: [] }
    searched.value = true
  } catch {
    // 拦截器已提示
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadDocs()
  const guide = guides.find(g => g.title === route.query.guide)
  if (guide) quick(guide.query, guide.category)
})
</script>

<style scoped>
.library { color: #536686; margin-top: 14px; font-size: 13px; }
.library summary { cursor: pointer; }
.links { margin-top: auto; padding-top: 14px; display: flex; justify-content: space-between; gap: 6px; }
.links button { color: #205bcb; background: none; border: none; font-size: 13px; cursor: pointer; }
.guide-card > .tag { align-self: flex-start; }

.search-bar {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.search-bar .el-input {
  flex: 1;
  min-width: 200px;
}

.doc-row {
  margin-top: 16px;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.search-result {
  margin-top: 16px;
}

.chunk {
  padding: 12px 0;
  border-bottom: 1px dashed var(--line-strong);
}

.chunk:last-child {
  border-bottom: none;
}

.chunk-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.chunk-head strong {
  font-size: 13.5px;
}

.chunk p {
  margin: 6px 0 0;
  font-size: 12.5px;
  line-height: 1.8;
  color: var(--ink-2);
  white-space: pre-wrap;
}

.guide-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 14px;
  margin-top: 16px;
}

.guide-card {
  padding: 18px 20px;
  border-radius: 14px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.78);
  box-shadow: var(--shadow-1);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.guide-card h3 {
  margin: 2px 0 0;
  font-size: 15px;
}

.guide-card p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--ink-3);
  min-height: 40px;
}

.guide-card .link {
  font-size: 12.5px;
}
</style>
