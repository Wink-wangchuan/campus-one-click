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
  </section>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ data: { type: Object, required: true } })
const pilot = computed(() => props.data.groups.pilot || {})
const rate = computed(() => pilot.value.responses
  ? (pilot.value.resolved * 100 / pilot.value.responses).toFixed(1) + '%' : '—')
const sources = [['faq', '指南直答'], ['agentarts', 'AgentArts']]
const time = ms => ms == null ? '—' : ms < 1000 ? Math.round(ms) + ' ms' : (ms / 1000).toFixed(1) + ' s'
</script>

<style scoped>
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
