<template>
  <section class="bubble policy-answer">
    <div v-for="row in rows" :key="row.name" class="policy-row">
      <header><strong>{{ row.name }}</strong><span :class="row.status">{{ labels[row.status] }}</span></header>
      <b v-if="row.amount && row.amount !== '—'">{{ row.amount }}</b>
      <p v-for="line in row.unmet" :key="line" class="blocked"><TypewriterText quiet :text="line" @advance="$emit('advance')" /></p>
      <p v-if="row.missing.length"><TypewriterText :text="'请补充 · ' + row.missing.join('、')" @advance="$emit('advance')" /></p>
      <details v-if="row.met.length">
        <summary>已符合 {{ row.met.length }} 条</summary>
        <p v-for="m in row.met" :key="m">✓ {{ m }}</p>
      </details>
      <p v-if="row.status === 'eligible'"><TypewriterText :text="'准备材料 · ' + row.materials.join('、')" @advance="$emit('advance')" /></p>
      <small>{{ row.deadline }}</small>
      <small>依据 · {{ row.source }}</small>
      <el-button v-if="row.status === 'eligible' && canApply && awards.includes(row.name)"
        type="primary" plain size="small" @click="$emit('apply', row.name)">填写申请</el-button>
    </div>
    <p v-for="c in result.conflicts" :key="c.message" class="conflict"><TypewriterText quiet :text="c.message" @advance="$emit('advance')" /></p>
    <small>预审供参考，以当年通知和正式审核为准。</small>
  </section>
</template>
<script setup>
import TypewriterText from '@/components/TypewriterText.vue'
import { computed } from 'vue'
const props = defineProps({ result: Object, canApply: Boolean })
defineEmits(['apply', 'advance'])
const awards = ['国家奖学金', '国家励志奖学金', '国家助学金']
const labels = { eligible: '初步符合', need_info: '需补充', blocked: '暂不符合' }
const rows = computed(() => Object.keys(labels).flatMap(status =>
  (props.result.details[status] || []).map(row => ({ ...row, status }))))
</script>
<style scoped>
.policy-answer { min-width: min(335px,100%); }
.policy-row + .policy-row { margin-top: 12px; padding-top: 12px; border-top: 1px solid #dce5f1; }
header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
strong { font-size: 16px; }
header span { color: #925400; font-weight: 600; }
.eligible { color: #057859; }
.blocked, .conflict { color: #a3402c; }
b, summary { color: #2558b2; }
summary { cursor: pointer; }
p { margin: 6px 0; }
small { display: block; margin: 5px 0; color: #51647e; }
</style>
