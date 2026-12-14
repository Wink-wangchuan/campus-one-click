<template>
  <details class="review" :open="expanded">
    <summary>材料预审 <span>选填 · 识别后由你核对</span></summary>
    <p>请遮住姓名、学号、校名等信息。预审只在服务器本机识别，图片不存档，也不会作为申请附件提交。</p>
    <div class="tools">
      <select v-model="kind" aria-label="预审材料类型" @change="reset">
        <option v-for="(name, id) in kinds" :key="id" :value="id">{{ name }}</option>
      </select>
      <input ref="picker" hidden type="file" accept="image/jpeg,image/png,image/webp" @change="choose" />
      <el-button size="small" plain :disabled="busy" @click="picker.click()">选择照片预审</el-button>
      <el-button v-if="attachment && kind === 'transcript'" size="small" :disabled="busy"
        @click="check(attachment)">预审已选成绩单</el-button>
      <el-button v-if="busy || result" text size="small" @click="reset">{{ busy ? '取消' : '清除' }}</el-button>
    </div>
    <div aria-live="polite">
      <p v-if="busy">正在核对{{ kinds[kind] }}，可以继续手动填写。</p>
      <template v-if="result">
        <p>{{ result.message }}</p>
        <p v-if="result.missing?.length" class="warn">请对照原件检查未识别项 · {{ result.missing.join('、') }}</p>
        <label v-for="(v, k) in result.fields" :key="k">
          <input v-if="allowed.includes(k)" v-model="selected" type="checkbox" :value="k" />
          {{ result.labels[k] }} <b>{{ v }}{{ k.endsWith('_pct') ? '%' : '' }}</b>
        </label>
        <p v-if="fillable.length">勾选已核对的字段，填入时会覆盖同名内容。</p>
        <el-button v-if="fillable.length" type="primary" size="small" :disabled="!selected.length" @click="confirm">
          确认填入 {{ selected.length }} 项
        </el-button>
      </template>
    </div>
  </details>
</template>

<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { reviewMaterial } from '@/api'

const props = defineProps({ allowed: { type: Array, required: true }, expanded: Boolean, attachment: File })
const emit = defineEmits(['confirm'])
const kinds = { transcript: '成绩单', student_card: '学生证', hardship: '困难认定材料', award: '获奖证书' }
const picker = ref()
const kind = ref('transcript')
const busy = ref(false)
const result = ref()
const selected = ref([])
const fillable = computed(() => Object.keys(result.value?.fields || {}).filter(key => props.allowed.includes(key)))
let active
function reset() {
  active?.abort()
  active = null
  result.value = null
  selected.value = []
  busy.value = false
}
watch(() => props.attachment, reset)
watch(() => props.allowed.join(','), () => { selected.value = [] })
onUnmounted(reset)

function choose(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (file) check(file)
}
async function check(file) {
  reset()
  if (file.size > 8 * 1024 * 1024) {
    result.value = { message: '请使用不超过 8 MB 的 JPG、PNG 或 WebP 照片。' }
    return
  }
  const task = new AbortController()
  active = task
  busy.value = true
  try {
    const data = await new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result.split(',')[1])
      reader.onerror = reject
      reader.readAsDataURL(file)
    })
    if (active !== task) return
    const res = await reviewMaterial({ material_kind: kind.value, data_b64: data }, task.signal)
    if (active === task) result.value = res.review || { message: '预审暂不可用，请手动核对。' }
  } catch {
    if (active === task) result.value = { message: '未完成识别，可重新选择或手动填写。' }
  } finally {
    if (active === task) busy.value = false
  }
}
function confirm() {
  emit('confirm', Object.fromEntries(selected.value.filter(k => fillable.value.includes(k)).map(k => [k, result.value.fields[k]])))
  reset()
}
</script>

<style scoped>
.review { border-radius: 10px; padding: 10px 12px; margin: 0 0 14px; background: #f3f7ff; color: #365377; font-size: 13px; line-height: 1.6; }
summary { cursor: pointer; color: #2458bd; font-weight: 600; }
summary span { margin-left: 6px; color: #5d7090; font-weight: 400; font-size: 12px; }
.tools, label { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
select { background: white; border: 1px solid #cedaee; border-radius: 6px; padding: 4px; color: inherit; }
.tools .el-button { margin: 0; }
label { margin-top: 6px; }
label b { margin-left: auto; }
.warn { color: #9e5016; }
</style>
