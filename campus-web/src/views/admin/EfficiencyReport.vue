<template>
  <section class="card efficiency" aria-label="事项办理效率">
    <header>
      <h2>事项办理效率</h2>
      <div class="controls">
        <el-radio-group v-model="demo" size="small" aria-label="记录范围">
          <el-radio-button :value="false">非演示记录</el-radio-button>
          <el-radio-button :value="true">演示记录</el-radio-button>
        </el-radio-group>
        <el-radio-group v-model="days" size="small" aria-label="提交范围">
          <el-radio-button :value="7">近 7 天</el-radio-button>
          <el-radio-button :value="30">近 30 天</el-radio-button>
        </el-radio-group>
      </div>
    </header>
    <p v-if="failed" role="alert">办理统计暂不可用 <el-button link @click="load">重试</el-button></p>
    <p v-else-if="!data">正在统计事项…</p>
    <template v-else>
      <p>{{ report.series[0].day }} 至 {{ data.today }} 提交的申请 · 另有 {{ report.other }} 件{{ demo ? '非演示' : '演示' }}记录未计入</p>
      <div v-if="report.total">
        <dl>
          <div><dt>提交总数</dt><dd>{{ report.total }}</dd></div>
          <div><dt>已办结</dt><dd>{{ report.done }}</dd></div>
          <div><dt>办结占比</dt><dd>{{ report.rate }}</dd></div>
          <div><dt>平均办结用时</dt><dd>{{ report.average }}</dd></div>
        </dl>
        <div class="legend"><span>提交</span><span>其中已办结</span></div>
        <div class="bars" role="group" aria-label="按提交日统计">
          <div v-for="point in report.series" :key="point.day" tabindex="0"
            :aria-label="describe(point)" @focus="hover = point.day" @blur="hover = ''"
            @mouseenter="hover = point.day" @mouseleave="hover = ''">
            <i :style="{ height: point.total * 100 / report.peak + '%' }" />
            <i :style="{ height: point.done * 100 / report.peak + '%' }" />
          </div>
        </div>
        <div class="axis"><span>{{ report.series[0].day.slice(5) }}</span><span>{{ describe(selected) }}</span><span>{{ data.today.slice(5) }}</span></div>
        <p>待审批或办理中 {{ report.pending }} 件 · 已驳回 {{ report.rejected }} 件 · 已撤销 {{ report.canceled }} 件</p>
      </div>
      <p v-else class="blank">该范围暂无申请，暂不计算办结比例和时长。</p>
      <details>
        <summary>查看统计口径</summary>
        <p>按首次提交日归组，办结占比为当前已完成数除以全部提交数，含已撤销申请。用时从首次提交算到办结，包含补交和非工作时间，有效样本 {{ report.samples }} 件。</p>
        <p>预置申请与四个内置账号的申请归入演示记录。其他账号也可能产生测试数据，无法据此判断真实师生人数或节省时间。</p>
      </details>
    </template>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import { getEfficiency } from '@/api'
import { summarize } from '@/utils/efficiency'

const days = ref(7)
const demo = ref(false)
const data = ref(null)
const failed = ref(false)
const hover = ref('')
const report = computed(() => summarize(data.value, days.value, demo.value))
const selected = computed(() => report.value.series.find(p => p.day === hover.value) || report.value.series.at(-1))
const describe = p => p.day.slice(5) + ' 提交 ' + p.total + ' · 已办结 ' + p.done
let version = 0
async function load() {
  const id = ++version
  failed.value = false
  try {
    const result = await getEfficiency()
    if (id === version) data.value = result
  } catch {
    if (id === version) failed.value = true
  }
}
defineExpose({ load })
</script>

<style scoped>
.efficiency { margin-bottom: 18px; container-type: inline-size; }
header, .controls, .axis, .legend { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
header, .axis { justify-content: space-between; }
h2 { font-size: 17px; margin: 0; }
p, details, .axis, .legend { font-size: 12px; line-height: 1.7; color: var(--ink-3); }
summary { cursor: pointer; color: var(--accent); }
dl { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
dl div { padding: 13px; background: #f5f8fe; border-radius: 12px; }
dt { color: var(--ink-3); font-size: 13px; }
dd { font-size: 21px; margin: 5px 0 0; font-weight: 650; }
.bars { height: 96px; display: flex; align-items: stretch; margin: 10px 0 5px; border-bottom: 1px solid var(--line); }
.bars div { flex: 1; position: relative; }
.bars div:is(:hover,:focus) { background: #f0f5ff; }
.bars i { position: absolute; inset: auto 0 0; margin: auto; width: min(65%, 40px); border-radius: 4px 4px 0 0; }
.legend span::before { content: ''; display: inline-block; width: 9px; height: 9px; margin-right: 5px; border-radius: 2px; }
.bars i:first-child, .legend span:first-child::before { background: #bad4ff; }
.bars i:last-child, .legend span:last-child::before { background: #2563eb; }
.blank { text-align: center; background: #f5f8fe; padding: 22px; border-radius: 12px; }
@container (max-width: 650px) { dl { grid-template-columns: repeat(2, 1fr); } dd { font-size: 17px; } }
</style>
