<template>
  <div class="plan">
    <b>办理准备 · {{ service.department }}</b><span v-if="service.sla">预计 {{ service.sla }}</span>
    <p v-for="line in checks" :key="line">{{ line }}</p>
    <p v-if="materials.length">必备材料 · {{ materials.join('、') }}</p>
    <template v-if="fields.length">
      <div v-for="f in completed" :key="f.key" class="record">
        {{ f.label }} · {{ draft[f.key] }}
        <button @click="edit(f)">修改</button>
      </div>
      <div v-if="next" class="step">
        <p>{{ prompts[next.key] }}</p>
        <button v-for="option in options" :key="option" @click="setValue(option)">{{ option }}</button>
        <span v-if="next.key === 'copies'">其他份数可在表单填写</span>
      </div>
      <p v-else>已备好草稿，打开表单后可以继续修改。</p>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  service: { type: Object, required: true },
  checks: { type: Array, default: () => [] },
  draft: { type: Object, required: true }
})
const emit = defineEmits(['update:draft'])
const prompts = { purpose: '这次办理的用途是什么？', copies: '需要几份？', language: '需要哪个语言版本？' }
const materials = computed(() => (props.service.materials || []).filter(m => m.required && (!m.award || m.award === props.draft.award)).map(m => m.label))
const fields = computed(() => ['在读证明', '成绩单打印'].includes(props.service.name)
  ? (props.service.fields || []).filter(f => (f.key === 'copies' && f.type === 'number') ||
    (['language', 'purpose'].includes(f.key) && f.type === 'select' && f.options?.length)) : [])
const completed = computed(() => fields.value.filter(f => props.draft[f.key]))
const next = computed(() => fields.value.find(f => !props.draft[f.key]))
const options = computed(() => next.value?.key === 'copies' ? ['1', '2', '3'] : next.value?.options)

function setValue(option) {
  emit('update:draft', { ...props.draft, [next.value.key]: option })
}
function edit(field) {
  const updated = { ...props.draft }
  delete updated[field.key]
  emit('update:draft', updated)
}
</script>

<style scoped>
.plan { margin-top: 10px; background: #f1f6ff; border-radius: 12px; padding: 12px 15px; color: #304a70; font-size: 13px; line-height: 1.65; }
span { margin-left: 8px; color: #5c718e; font-size: 12px; }
p { margin: 4px 0; }
button { padding: 4px 11px; border-radius: 9px; border: 1px solid #cfddf7; margin: 4px 5px 2px 0; color: #245bb5; background: white; cursor: pointer; }
button:hover { border-color: #2664ce; }
.record button { padding: 0; margin-left: 8px; border: none; background: none; }
.step { border-top: 1px solid #dce7f8; margin-top: 8px; padding-top: 5px; }
</style>
