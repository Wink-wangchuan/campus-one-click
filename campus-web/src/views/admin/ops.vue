<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>观测与评估</h1>
        <p>调用链、Token 成本、评测通过率全部从数据库计算，服务重启不丢</p>
      </div>
      <div class="head-actions">
        <el-button :loading="loadingMetrics" @click="refresh">刷新数据</el-button>
        <el-button :disabled="evaluating" @click="runEvaluation(false)">运行链路评估（20 条）</el-button>
        <el-button type="primary" :loading="evaluating" @click="runEvaluation(true)">运行离线回归</el-button>
      </div>
    </div>

    <EfficiencyReport ref="efficiency" />
    <PilotReport v-if="pilot" :data="pilot" />
    <div v-else-if="pilotError" class="muted">试用统计暂时不可用，请刷新重试。</div>
    <div class="stat-grid">
      <div class="stat-card">
        <div class="label">请求数</div>
        <div class="value">{{ metrics['请求数'] ?? '—' }}</div>
      </div>
      <div class="stat-card">
        <div class="label">平均时延</div>
        <div class="value">{{ metrics['平均时延(ms)'] ?? '—' }}<small> ms</small></div>
      </div>
      <div class="stat-card">
        <div class="label">P95 时延</div>
        <div class="value">{{ metrics['P95时延(ms)'] ?? '—' }}<small> ms</small></div>
      </div>
      <div class="stat-card">
        <div class="label">失败数</div>
        <div class="value">{{ metrics['失败数'] ?? '—' }}</div>
      </div>
      <div class="stat-card">
        <div class="label">工具调用</div>
        <div class="value">{{ metrics['工具调用次数'] ?? '—' }}</div>
      </div>
      <div class="stat-card">
        <div class="label">估算成本</div>
        <div class="value">{{ metrics['估算总成本(元)'] ?? '—' }}<small> 元</small></div>
      </div>
      <div class="stat-card">
        <div class="label">本地知识库命中率</div>
        <div class="value" style="font-size: 20px">{{ metrics['知识库分支命中率'] ?? '—' }}</div>
      </div>
    </div>

    <PolicyLibrary admin />
    <div class="card" style="margin-top: 16px">
      <div class="card-title"><h2>历史评估</h2></div>
      <el-table :data="evalRuns" size="small">
        <el-table-column prop="run_id" label="#" width="60" />
        <el-table-column label="评测方式" width="100">
          <template #default="{ row }">{{ row.by_evaluator?.['离线回归'] != null ? '离线回归' : '链路评估' }}</template>
        </el-table-column>
        <el-table-column prop="started_at" label="运行时间" width="180" />
        <el-table-column prop="total_cases" label="用例数" width="90" />
        <el-table-column prop="passed_cases" label="通过" width="80" />
        <el-table-column label="通过率" width="110">
          <template #default="{ row }">
            <el-tag :type="row.pass_rate >= 90 ? 'success' : 'warning'" size="small">
              {{ row.pass_rate }}%
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="按类别" min-width="240">
          <template #default="{ row }">
            <span class="muted">
              {{ Object.entries(row.by_category || {}).map(([k, v]) => `${k} ${v}%`).join(' · ') }}
            </span>
          </template>
        </el-table-column>
        <template #empty><div class="empty">还没有评估记录，点右上角「运行评估」</div></template>
      </el-table>
    </div>

    <div class="card" style="margin-top: 16px">
      <div class="card-title">
        <h2>最近调用链</h2>
        <span class="muted">共 {{ traces.length }} 条（最多 50 条）</span>
      </div>
      <el-table :data="traces" size="small">
        <el-table-column prop="created_at" label="时间" width="170" />
        <el-table-column type="expand">
          <template #default="{ row }">
            <section class="execution">
              <b>{{ row.agent }} · {{ row.trace_id }}</b>
              <p v-if="row.first_ms != null">首次正文 {{ row.first_ms }} ms</p>
              <div v-for="(n, i) in row.nodes" :key="i" class="node">
                <span>{{ n.name }}</span>
                <progress :value="n.ms" :max="Math.max(1, row.total_ms)" />
                <span>{{ n.ms }} ms</span>
              </div>
            </section>
          </template>
        </el-table-column>
        <el-table-column prop="agent" label="智能体" width="110" />
        <el-table-column label="回答来源" width="152">
          <template #default="{ row }">
            <el-tag :type="row.degraded ? 'warning' : row.provider === 'agentarts' ? 'success' : 'info'" size="small">
              {{ row.degraded ? '回落 · ' : '' }}{{ providers[row.provider] || '未记录' }}
            </el-tag>
            <div v-if="row.workflow" class="muted mono">{{ row.workflow }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="branch" label="分支" width="120" />
        <el-table-column label="本地命中" width="90">
          <template #default="{ row }">
            <el-tag :type="row.hit ? 'success' : 'info'" size="small" effect="plain">
              {{ row.hit ? '是' : '否' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-if="!user.presenting" prop="question" label="问题（已脱敏）" min-width="220" show-overflow-tooltip />
        <el-table-column prop="total_ms" label="耗时(ms)" width="100" />
        <el-table-column prop="cost_cny" label="成本(元)" width="90" />
        <el-table-column label="工具" width="140">
          <template #default="{ row }">
            <span class="muted mono">{{ (row.tools || []).join(', ') || '—' }}</span>
          </template>
        </el-table-column>
        <template #empty><div class="empty">暂无调用记录，去「校园问答」问一句试试</div></template>
      </el-table>
    </div>

    <el-dialog v-model="evalVisible" title="评估完成" width="min(640px, 94vw)">
      <div v-if="evalResult" class="eval-result">
        <div class="eval-head">
          <div>
            <p class="muted">用例数 {{ evalResult['用例数'] }} · 通过 {{ evalResult['通过数'] }}</p>
            <strong class="rate">{{ evalResult['总体通过率'] }}%</strong>
          </div>
          <el-tag type="success" effect="light">已写入评估记录</el-tag>
        </div>
        <p v-if="evalResult.suite === 'regression'" class="muted">离线回归检查固定用例，不调用在线模型。材料项只检查字段处理。</p>
        <div v-for="row in evalResult['明细']?.filter(r => !r.passed)" :key="row.id">
          {{ row.id }} · {{ row.category }} · {{ row.question }}
        </div>
        <el-table :data="categoryRows" size="small">
          <el-table-column prop="category" label="类别" />
          <el-table-column prop="rate" label="通过率" width="100">
            <template #default="{ row }">{{ row.rate }}%</template>
          </el-table-column>
        </el-table>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { useUserStore } from '@/store/user'
const user = useUserStore()
import PolicyLibrary from '@/components/PolicyLibrary.vue'
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getEvalRuns, getMetrics, getTraces, runEval, runRegression, getPilot } from '@/api'
import PilotReport from './PilotReport.vue'
import EfficiencyReport from './EfficiencyReport.vue'
const efficiency = ref(null)

const pilot = ref(null)
const pilotError = ref(false)
async function loadPilot() {
  try {
    pilot.value = await getPilot()
    pilotError.value = false
  } catch {
    pilot.value = null
    pilotError.value = true
  }
}

const providers = { faq: '指南直答', policy: '资助政策库', agentarts: 'AgentArts', model: '指南问答', extract: '指南摘录', local: '校内服务' }
const metrics = ref({})
const traces = ref([])
const evalRuns = ref([])
const loadingMetrics = ref(false)
const evaluating = ref(false)
const evalVisible = ref(false)
const evalResult = ref(null)

const categoryRows = computed(() => {
  const data = evalResult.value?.['按类别通过率'] || {}
  return Object.entries(data).map(([category, rate]) => ({ category, rate }))
})

async function refresh() {
  await Promise.all([loadMetrics(), loadTraces(), loadEvalRuns(), loadPilot(), efficiency.value?.load()])
}

async function loadMetrics() {
  loadingMetrics.value = true
  try {
    metrics.value = (await getMetrics()) || {}
  } catch {
    metrics.value = {}
  } finally {
    loadingMetrics.value = false
  }
}

async function loadTraces() {
  try {
    const data = await getTraces(50)
    traces.value = data?.traces || []
  } catch {
    traces.value = []
  }
}

async function loadEvalRuns() {
  try {
    const data = await getEvalRuns()
    evalRuns.value = data?.runs || []
  } catch {
    evalRuns.value = []
  }
}

async function runEvaluation(offline) {
  if (evaluating.value) return
  evaluating.value = true
  try {
    const result = offline ? await runRegression() : await runEval(20)
    if (result?.error) {
      ElMessage.error(result.error)
      return
    }
    evalResult.value = result
    evalVisible.value = true
    await refresh()
  } catch {
    // 拦截器已提示
  } finally {
    evaluating.value = false
  }
}

onMounted(refresh)
</script>

<style scoped>
.execution { padding: 12px 20px; }
.node { display: grid; gap: 10px; align-items: center; grid-template-columns: 140px minmax(60px, 320px) 100px; padding: 4px; }
.node progress { width: 100%; accent-color: #3465d9; }

.head-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.stat-card small {
  font-size: 13px;
  color: var(--ink-4);
  font-weight: 400;
}

.eval-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.eval-head .rate {
  font-size: 32px;
  color: var(--success);
}

.eval-head p {
  margin: 0 0 4px;
}
</style>
