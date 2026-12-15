<template>
  <div class="lab-entry">
    <div class="lab-heading">
      <el-icon><Monitor /></el-icon>
      <strong>实验室机房预约</strong>
      <span>LabWise</span>
    </div>
    <p><TypewriterText @advance="$emit('advance')" text="在 LabWise 查看空闲机房，选择使用时段并提交预约。预约结果以 LabWise 为准。" /></p>
    <a v-bind="labLink">前往 LabWise <el-icon><TopRight /></el-icon></a>
    <small>{{ direct ? '若未自动打开，请点击链接' : '在新标签页打开' }}</small>
  </div>
</template>

<script setup>
import TypewriterText from '@/components/TypewriterText.vue'
import { labLink } from '@/utils/labwise'

defineEmits(['advance'])
defineProps({ direct: Boolean })
</script>

<style scoped>
.lab-entry {
  background: var(--accent-soft, #f1f6ff);
  border: 1px solid #dce7fb;
  border-radius: 14px;
  padding: 14px 16px;
  color: var(--ink-2);
  font-size: 13px;
  line-height: 1.7;
  max-width: 420px;
  align-self: flex-start;
}
.lab-heading, a { display: inline-flex; align-items: center; gap: 6px; }
.lab-heading { display: flex; flex-wrap: wrap; }
.lab-heading .el-icon { font-size: 18px; color: var(--accent); }
strong { font-size: 14px; color: var(--ink-1); }
span, small { font-size: 12px; color: var(--ink-3); }
p { margin: 6px 0 10px; }
a { font-weight: 600; margin-right: 10px; }
small { display: inline-block; }
</style>
