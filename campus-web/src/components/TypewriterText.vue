<template>
  <button v-if="skippable && typing && !pending" type="button" class="show-now"
    @click="writer.skip()">显示全文</button>
  <span class="answer-text" :class="{ writing: typing && !quiet }" :aria-busy="typing || pending ? 'true' : 'false'"
    aria-atomic="true">{{ visible }}</span>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { createWriter } from '../../../backend/ui/assets/typewriter.js'

const props = defineProps({
  text: String, pending: Boolean, skippable: Boolean, quiet: Boolean
})
const emit = defineEmits(['advance'])
const visible = ref('')
const typing = ref(false)
const writer = createWriter((text, busy) => {
  visible.value = text
  typing.value = busy
  emit('advance')
})
onMounted(() => writer.update(props.text))
watch(() => props.text, value => writer.update(value))
onBeforeUnmount(writer.cancel)
</script>

<style scoped>
.answer-text { overflow-wrap: anywhere; }
.writing::after {
  display: inline-block;
  content: '';
  width: 2px;
  height: 1em;
  margin-left: 3px;
  vertical-align: -0.12em;
  background: currentColor;
  border-radius: 2px;
  animation: pulse 0.9s ease-in-out infinite;
}
.show-now {
  border: none;
  padding: 2px 5px;
  margin-right: 6px;
  border-radius: 4px;
  background: #e9f1ff;
  color: #224eaf;
  font-size: 12px;
  line-height: 1.55;
  cursor: pointer;
  white-space: nowrap;
}
@keyframes pulse { 50% { opacity: 0.28; } }
@media (prefers-reduced-motion: reduce) { .writing::after { animation: none; } }
</style>
