<template>
  <details v-if="steps?.length" class="steps" :open="live">
    <summary>{{ live ? active || '整理结果' : '查看处理过程' }} · {{ steps.length }} 步</summary>
    <ol>
      <li v-for="(step, index) in steps" :key="index" :class="step.status">
        <span>{{ step.label }}</span>
        <small>{{ step.status === 'running' ? '进行中' : step.status === 'failed' ? '未完成' : step.status === 'fallback' ? '已降级' :
          step.ms >= 1000 ? (step.ms / 1000).toFixed(1) + ' 秒' : step.ms < 1 ? '小于 1 毫秒' : Math.round(step.ms) + ' 毫秒' }}</small>
      </li>
    </ol>
  </details>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ steps: Array, live: Boolean })
const active = computed(() => props.steps?.find(s => s.status === 'running')?.label)
</script>

<style scoped>
.steps { font-size: 13px; color: var(--muted, #586e8f); margin: 6px 0; }
summary { cursor: pointer; color: #305bb4; }
ol { margin: 8px 0; padding: 4px 12px; border-left: 2px solid #d9e6ff; }
li { display: flex; gap: 24px; justify-content: space-between; padding: 3px 0; max-width: 280px; }
small { font-variant-numeric: tabular-nums; }
.running { color: #245bd8; font-weight: 600; }
.failed, .fallback { color: #ae5014; }
</style>
