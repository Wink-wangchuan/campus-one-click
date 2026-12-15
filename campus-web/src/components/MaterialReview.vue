<template>
  <details class="review" :open="expanded">
    <summary>材料预审 <span>选填 · 可核对多份资料</span></summary>
    <p>可添加 4 张照片或 PDF 页面，每份不超过 8 MB。先在下方拖动框选遮住姓名、学号、校名。确认后仅将处理后的页面发往服务器本机模型，预审不保存原件。</p>
    <div class="tools">
      <select v-model="kind" aria-label="预审材料类型" :disabled="busy">
        <option v-for="(name, id) in kinds" :key="id" :value="id">{{ name }}</option>
      </select>
      <input ref="picker" hidden type="file" accept="image/jpeg,image/png,image/webp,application/pdf" @change="choose" />
      <el-button size="small" plain :disabled="busy || pages.length >= 4" @click="picker.click()">添加照片或 PDF</el-button>
      <el-button v-if="attachment && kind === 'transcript'" size="small" :disabled="busy || pages.length >= 4"
        @click="add(attachment)">使用已选成绩单</el-button>
      <el-button v-if="busy || pages.length" text size="small" @click="reset">{{ busy ? '取消' : '清除' }}</el-button>
    </div>
    <p v-if="error" role="alert" class="warn">{{ error }}</p>
    <div v-for="(page,i) in pages" :key="page.id" class="sheet">
      <div class="tools">
        <b>{{ i+1 }} · {{ kinds[page.kind] }}</b>
        <template v-if="page.total > 1">
          <button type="button" :disabled="page.num === 1 || busy" @click="switchPage(page,-1)">上一页</button>
          {{ page.num }}/{{ page.total }}
          <button type="button" :disabled="page.num === page.total || busy" @click="switchPage(page,1)">下一页</button>
        </template>
        <button type="button" :disabled="busy" @click="pages.splice(i,1); invalidate()">移除</button>
      </div>
      <p v-if="page.total > 1">仅发送当前页。翻页会保留各页遮挡，需同时核对其他页时请再次添加此文件。</p>
      <canvas :ref="el => paint(el,page)" aria-label="拖动遮挡敏感信息"
        @pointerdown="begin($event,page)" @pointermove="drag($event,page)" @pointerup="end($event,page)"
        @pointercancel="page.start = null; paint($event.target,page)" />
      <div class="tools">
        <span>已遮挡 {{ page.boxes.length }} 处</span>
        <button type="button" :disabled="busy || !page.boxes.length" @click="page.boxes.pop(); invalidate()">撤销遮挡</button>
      </div>
      <p v-if="page.warning" class="warn">{{ page.warning }}</p>
      <p v-if="page.review"><TypewriterText :text="page.review.message" />
        <span v-if="page.review.missing?.length">未识别 · {{ page.review.missing.join('、') }}</span>
      </p>
    </div>
    <div aria-live="polite">
      <p v-if="busy">{{ progress }}</p>
      <el-button v-if="pages.length" :disabled="busy" type="primary" plain size="small" @click="check">确认发送预审</el-button>
      <p v-if="conflicts.length" class="warn">多份材料内容不同 · {{ conflicts.join('、') }}。这些字段需手动核对。</p>
      <label v-for="row in rows" :key="row.key">
        <input v-if="allowed.includes(row.key) && row.values.length === 1" v-model="selected" type="checkbox" :value="row.key" />
        {{ row.label }} <b>{{ row.values.join(' / ') }}{{ row.key.endsWith('_pct') ? '%' : '' }}</b>
        <span v-if="differs(row)" class="warn">与已填内容不同</span>
      </label>
      <template v-if="rows.length">
        <p>只填入勾选项，覆盖对应字段。预审图片不会作为正式附件提交。</p>
        <el-button type="primary" size="small" :disabled="busy || !selected.length" @click="confirm">
          确认填入 {{ selected.length }} 项
        </el-button>
      </template>
    </div>
  </details>
</template>

<script setup>
import TypewriterText from '@/components/TypewriterText.vue'
import { computed, onUnmounted, ref, watch } from 'vue'
import { reviewMaterial } from '@/api'
import { renderPage, quality } from '@/utils/materialPages'
const props = defineProps({ allowed: { type: Array, required: true }, expanded: Boolean, attachment: File, current: Object })
const emit = defineEmits(['confirm'])
const kinds = { transcript: '成绩单', student_card: '学生证', hardship: '困难认定材料', award: '获奖证书' }
const picker = ref()
const kind = ref('transcript')
const busy = ref(false)
const pages = ref([])
const selected = ref([])
const error = ref('')
const progress = ref('')
let active, number = 0
const rows = computed(() => {
  const map = new Map()
  for (const page of pages.value) {
    for (const [key, v] of Object.entries(page.review?.fields || {})) {
      if (!map.has(key)) map.set(key,{ key, label: page.review.labels[key], values: [] })
      const row = map.get(key)
      if (!row.values.includes(v)) row.values.push(v)
    }
  }
  return [...map.values()]
})
const conflicts = computed(() => rows.value.filter(r => r.values.length > 1).map(r => r.label))
function differs(row) {
  const v = props.current?.[row.key]
  return v != null && v !== '' && !row.values.map(String).includes(String(v))
}
function invalidate() {
  pages.value.forEach(p => { p.review = null })
  selected.value = []
}
function reset() {
  active?.abort()
  active = null
  pages.value = []
  selected.value = []
  busy.value = false
  error.value = ''
}
watch(() => props.attachment, reset)
watch(() => props.allowed.join(','), () => { selected.value = [] })
onUnmounted(reset)
function choose(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (file) add(file)
}
function add(file) {
  if (file.size > 8*1024*1024) { error.value = '请选择不超过 8 MB 的文件'; return }
  switchPage({ id: ++number, kind: kind.value, file, num: 0, masks: {} }, 1)
}
async function switchPage(page, step) {
  if (busy.value) return
  error.value = ''
  busy.value = true
  progress.value = '正在本机读取页面…'
  const task = active = new AbortController()
  try {
    const num = page.num + step
    const { canvas, pages: total } = await renderPage(page.file, num)
    if (task !== active) return
    const fresh = !page.num
    const boxes = page.masks[num] ??= []
    Object.assign(page, { num, canvas, total, boxes, start: null, warning: quality(canvas) })
    if (fresh) pages.value.push(page)
    invalidate()
  } catch {
    if (task === active) error.value = '无法读取，请使用清晰的图片或未加密的 PDF。'
  } finally { if (task === active) busy.value = false }
}
function paint(el, page, extra) {
  if (!el) return
  el.width = page.canvas.width
  el.height = page.canvas.height
  const ctx = el.getContext('2d')
  ctx.drawImage(page.canvas,0,0)
  ctx.fillStyle = '#111827'
  page.boxes.forEach(box => ctx.fillRect(...box))
  if (extra) ctx.fillRect(...extra)
}
function point(e) {
  const r = e.target.getBoundingClientRect()
  return [(e.clientX-r.left)*e.target.width/r.width, (e.clientY-r.top)*e.target.height/r.height]
}
function begin(e, page) {
  if (busy.value) return
  e.target.setPointerCapture(e.pointerId)
  page.start = point(e)
}
function drag(e,page) {
  if (!page.start || busy.value) return
  const [x,y] = page.start
  const [u,v] = point(e)
  const rect = [x,y,u-x,v-y]
  paint(e.target,page,rect)
  return rect
}
function end(e,page) {
  const rect = drag(e,page)
  if (rect && Math.abs(rect[2]) > 1 && Math.abs(rect[3]) > 1) {
    page.boxes.push(rect)
    invalidate()
  }
  page.start = null
  paint(e.target,page)
}
async function check() {
  if (busy.value) return
  invalidate()
  error.value = ''
  busy.value = true
  const task = active = new AbortController()
  try {
    for (const [i, page] of pages.value.entries()) {
      progress.value = '正在核对 ' + (i+1) + '/' + pages.value.length + ' · ' + kinds[page.kind]
      const canvas = document.createElement('canvas')
      paint(canvas,page)
      const data = canvas.toDataURL('image/jpeg',0.91).split(',')[1]
      const res = await reviewMaterial({ material_kind: page.kind, data_b64: data }, task.signal)
      if (active !== task) return
      page.review = res.review
    }
  } catch {
    if (task === active) { invalidate(); error.value = '预审未完成，请重试或手动核对。' }
  } finally { if (task === active) busy.value = false }
}
function confirm() {
  emit('confirm',Object.fromEntries(rows.value.filter(r => selected.value.includes(r.key) &&
    props.allowed.includes(r.key) && r.values.length === 1).map(r => [r.key,r.values[0]])))
  reset()
}
</script>

<style scoped>
.sheet { margin: 10px 0; border: 1px solid #dce5f4; padding: 8px; border-radius: 8px; background: white; }
.sheet canvas { width: 100%; display: block; touch-action: none; cursor: crosshair; margin: 8px 0; }
.sheet button { border: none; background: #eef4ff; border-radius: 6px; padding: 4px 6px; color: #27519d; cursor: pointer; }
.sheet button:disabled { opacity: .55; cursor: default; }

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
