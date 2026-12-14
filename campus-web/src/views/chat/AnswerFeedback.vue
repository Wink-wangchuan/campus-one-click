<template>
  <div class="feedback" role="group" aria-label="自愿反馈">
    <span>{{ prompt }}</span>
    <button v-for="[key, label] in options" :key="key" :disabled="busy"
      :aria-pressed="outcome === key" @click="vote(key)">{{ label }}</button>
    <button v-if="outcome" :disabled="busy" @click="vote('withdraw')">撤回</button>
    <span v-if="error" role="status">未保存，请重试</span>
    <span v-else-if="outcome" role="status">已记录</span>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { answerFeedback } from '@/api'

const props = defineProps({ feedback: { type: Object, required: true } })
const options = [['resolved', '已解决'], ['unresolved', '仍需帮助']]
const prompt = {
  demo: '演示反馈 · 不计入试用',
  pilot: '自愿反馈 · 按试用账号去重统计',
  other: '自愿反馈 · 仅计入普通反馈'
}[props.feedback.cohort]
const outcome = ref('')
const busy = ref(false)
const error = ref(false)
async function vote(value) {
  if (busy.value || outcome.value === value) return
  busy.value = true
  error.value = false
  try {
    const { trace_id, receipt } = props.feedback
    await answerFeedback({ trace_id, receipt, outcome: value })
    outcome.value = value === 'withdraw' ? '' : value
  } catch {
    error.value = true
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.feedback { display: flex; align-items: center; flex-wrap: wrap; gap: 5px 8px; margin-top: 10px; font-size: 12px; color: var(--ink-3); }
button { background: white; border: 1px solid var(--line); color: var(--ink-2); padding: 5px 9px; border-radius: 9px; font: inherit; cursor: pointer; }
button:hover, button[aria-pressed="true"] { color: var(--accent); background: #eff5ff; border-color: #bad3ff; }
</style>
