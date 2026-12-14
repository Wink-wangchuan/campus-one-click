<template>
  <section class="card pilot">
    <div class="card-title">
      <h2>师生试用反馈</h2>
      <span>近 {{ data.days }} 天 · 自愿评价</span>
    </div>
    <div class="pilot-grid">
      <div>
        <div class="numbers">
          <div>试用账号<strong>{{ pilot.participants || 0 }}</strong></div>
          <div>评价数<strong>{{ pilot.responses || 0 }}</strong></div>
          <div>自报解决率<strong>{{ rate }}</strong></div>
        </div>
        <p v-if="pilot.responses">
          学生 {{ pilot.students }} 人 · 教职工 {{ pilot.staff }} 人 · 已解决 {{ pilot.resolved }} 条 · 仍需帮助 {{ pilot.responses - pilot.resolved }} 条
        </p>
        <p v-else>{{ data.enrollment_configured ? '暂无试用评价' : '尚未配置试用名单' }}，有评价后再计算解决率。</p>
        <p>普通反馈 {{ data.groups.other?.responses || 0 }} 条，演示反馈 {{ data.groups.demo?.responses || 0 }} 条，均单列。解决率按回答计算，办结以业务记录为准。</p>
      </div>
      <div>
        <table>
          <thead><tr><th>回答来源</th><th>次数</th><th>中位</th><th>P95</th></tr></thead>
          <tbody>
            <tr v-for="[key, name] in sources" :key="key">
              <td>{{ name }}</td>
              <td>{{ data.latency[key]?.n || 0 }}</td>
              <td>{{ time(data.latency[key]?.median_ms) }}</td>
              <td>{{ time(data.latency[key]?.p95_ms) }}</td>
            </tr>
          </tbody>
        </table>
        <p>耗时取自服务端全部问答记录，包含演示和测试调用。两类问题难度不同，不能据此估算师生节省的时间。</p>
      </div>
    </div>
    <details>
      <summary>指南与问答效率对比 · 导入本地试用摘要</summary>
      <p>选择由 pilot_pairs.py 生成的汇总 JSON。仅在本机计算和展示，刷新后清除。请勿导入原始参与记录。</p>
      <input type="file" accept=".json" @change="loadReport" />
      <p v-if="invalid">无法识别摘要，请检查任务数和通过数。</p>
      <div v-if="paired">
        <p>外部试用摘要 · {{ paired.n }} 位参与者，每种方式 {{ paired.total }} 项</p>
        <div class="numbers">
          <div>指南通过<strong>{{ paired.a }}/{{ paired.total }}</strong></div>
          <div>问答通过<strong>{{ paired.b }}/{{ paired.total }}</strong></div>
          <div>均通过<strong>{{ paired.count }}</strong></div>
        </div>
        <p>{{ paired.count ? '两种方式均通过的任务中，指南用时减问答用时的中位数为 ' + paired.diff + ' 秒。' : '没有双方均通过的配对任务，不计算节省时间。' }}</p>
        <el-button size="small" @click="paired = null">清除</el-button>
      </div>
    </details>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
const paired = ref(null)
const invalid = ref(false)
async function loadReport(e) {
  const file = e.target.files[0]
  e.target.value = ''
  paired.value = null
  invalid.value = false
  if (!file) return
  try {
    if (file.size > 8192) throw Error()
    const r = JSON.parse(await file.text())
    const [n,total,a,b,count,diff] = [r.参与人数,r.每种方式任务数,r.通过数.指南,r.通过数.问答,r.双通过配对数,r.指南减问答中位秒数]
    if (![n,total,a,b,count].every(x => Number.isSafeInteger(x) && x >= 0 && x <= total) ||
        !n || count > Math.min(a,b) || a+b-count > total || (count && !Number.isFinite(diff))) throw Error()
    paired.value = { n,total,a,b,count,diff }
  } catch { invalid.value = true }
}
const props = defineProps({ data: { type: Object, required: true } })
const pilot = computed(() => props.data.groups.pilot || {})
const rate = computed(() => pilot.value.responses
  ? (pilot.value.resolved * 100 / pilot.value.responses).toFixed(1) + '%' : '—')
const sources = [['faq', '指南直答'], ['agentarts', 'AgentArts'], ['first', '云端首段正文']]
const time = ms => ms == null ? '—' : ms < 1000 ? Math.round(ms) + ' ms' : (ms / 1000).toFixed(1) + ' s'
</script>

<style scoped>
details { margin-top: 16px; border-top: 1px solid #e3eaf4; padding-top: 12px; }
summary { cursor: pointer; color: #214d9d; font-size: 14px; }

.pilot { margin: 16px 0; }
.card-title { flex-wrap: wrap; gap: 6px; }
.pilot-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 22px; }
.numbers { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.numbers div { background: #f3f7ff; border-radius: 10px; padding: 10px; }
strong { display: block; font-size: 20px; color: var(--ink-1); margin-top: 4px; }
span, .numbers, p { color: var(--ink-3); font-size: 12px; }
p { line-height: 1.65; margin: 8px 0 0; }
table { width: 100%; border-collapse: collapse; font-size: 12px; }
th, td { padding: 7px 0; border-bottom: 1px solid var(--line); text-align: right; }
th:first-child, td:first-child { text-align: left; }
</style>
