<template>
  <el-dialog
    :model-value="modelValue"
    :title="service ? service.name : '发起事项'"
    width="min(640px, 94vw)"
    append-to-body
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :show-close="!busy"
    :before-close="requestClose"
    destroy-on-close
    @update:model-value="(v) => emit('update:modelValue', v)"
  >
    <div v-if="service" class="apply">
      <div class="apply-head">
        <div>
          <div class="apply-meta">
            <span class="tag cyan">{{ service.category }}</span>
            <span class="tag gray">{{ service.department }}</span>
            <span class="tag green">承诺 {{ service.sla }}</span>
          </div>
          <p class="apply-desc">{{ service.description || service.summary }}</p>
        </div>
      </div>

      <section v-if="previous" class="revision">
        <strong>按退回意见补交 · {{ previous.appNo }}</strong>
        <p>{{ previous.rejectReason }}</p>
        <p>原附件可保留，点“替换照片”更新。提交后回到辅导员审批。</p>
        <div>本次修改 · {{ changes.join('、') || '尚未修改' }}</div>
      </section>
      <p v-else-if="draft" class="draft-tip">已恢复 {{ draft.savedAt }} 保存的文字，请重新选择附件。</p>
      <p v-else-if="initial && Object.keys(initial).length" class="draft-tip">已填入所选信息，请核对后再提交。可直接修改。</p>
      <div v-if="progress.required" class="readiness" role="status">
        <div><strong>必填项 {{ progress.ready }}/{{ progress.required }}</strong>
          <span>{{ progress.first || '已填齐，请核对后提交' }}</span></div>
        <el-progress :percentage="Math.round(100 * progress.ready / progress.required)" :show-text="false"
          :stroke-width="5" :status="progress.first ? undefined : 'success'" />
      </div>
      <MaterialReview v-if="service.name === '奖助学金申请'" :allowed="['academic_year','level','award']"
        :current="form" :attachment="transcript" @confirm="applyReview" />
      <el-form ref="formRef" :disabled="busy" :model="form" label-position="top" class="apply-form"
        scroll-to-error :validate-on-rule-change="false">
        <el-form-item
          v-for="field in fields"
          :key="field.key"
          :class="{ flagged: flagged(field.label) }"
          :label="field.label"
          :prop="field.key"
          :rules="rulesFor(field)"
        >
          <el-select
            v-if="field.type === 'select'"
            v-model="form[field.key]"
            :placeholder="field.placeholder || `请选择${field.label}`"
            style="width: 100%"
          >
            <el-option v-for="opt in field.options || []" :key="opt" :label="opt" :value="opt" />
          </el-select>

          <el-date-picker
            v-else-if="field.type === 'date'"
            v-model="form[field.key]"
            type="date"
            value-format="YYYY-MM-DD"
            :placeholder="field.placeholder || '请选择日期'"
            style="width: 100%"
          />

          <el-input
            v-else-if="field.type === 'textarea'"
            v-model="form[field.key]"
            type="textarea"
            :rows="3"
            maxlength="500"
            show-word-limit
            :placeholder="field.placeholder || `请填写${field.label}`"
          />

          <el-input
            v-else-if="field.type === 'number'"
            v-model="form[field.key]"
            type="number"
            min="1" step="1" inputmode="numeric"
            :placeholder="field.placeholder || `请填写${field.label}`"
          />

          <el-input
            v-else
            v-model="form[field.key]"
            :placeholder="field.placeholder || `请填写${field.label}`"
          />
        </el-form-item>
      </el-form>

      <p v-if="isAward" class="draft-tip">{{ form.award ? '申请表由以上字段生成，不必另传。' : '选择申请项目后显示专属材料清单。' }}</p>
      <div v-if="materials.length" class="materials">
        <div class="materials-title">
          <strong>材料 {{ selectedCount }}/{{ materials.length }}</strong>
          <span class="muted">点击提交时上传附件，不自动识别</span>
        </div>
        <div
          v-for="mat in materials"
          :key="mat.label"
          class="material-row" :class="{ flagged: flagged(mat.label), missing: attempted && mat.required && !uploads[mat.label] }"
        >
          <div class="material-info">
            <strong>{{ mat.label }}<em v-if="mat.required"> *</em></strong>
            <span>{{ mat.desc }}</span>
          </div>
          <div class="material-action">
            <span v-if="uploads[mat.label]" class="tag green">{{ uploads[mat.label].file ? "已选" : "已保留" }}</span>
            <span v-else class="tag gray">未选择</span>
            <el-button size="small" :disabled="submitting" @click="pick(mat.label)">{{ uploads[mat.label] ? '替换照片' : '选择照片' }}</el-button>
            <el-button
              v-if="uploads[mat.label]"
              size="small"
              text
              :disabled="submitting"
              type="danger"
              @click="remove(mat.label)"
            >
              移除
            </el-button>
          </div>
          <input
            :ref="(el) => setInputRef(mat.label, el)"
            type="file"
            accept="image/png,image/jpeg,image/webp"
            class="file-input"
            @change="(e) => onFile(mat.label, e)"
          />
        </div>
      </div>
    </div>

    <template #footer>
      <p v-if="!previous" class="retention">草稿仅保存文字 7 天，可跨设备继续，照片需重新选择。</p>
      <div class="submit-row">
      <el-button v-if="!previous" :disabled="submitting" :loading="saving" @click="saveText">保存草稿</el-button>
      <el-button :disabled="busy" @click="requestClose()">取消</el-button>
      <el-button type="primary" :loading="submitting" :disabled="saving || (!!previous && !changes.length)" @click="submit">{{ previous ? '确认补交' : '提交申请' }}</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import MaterialReview from './MaterialReview.vue'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { fieldError, formState } from '@/utils/applicationForm'
import { aiUpload, createApplication, resubmitApplication, saveDraft, deleteDraft } from '@/api'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  service: { type: Object, default: null },
  previous: Object,
  draft: Object,
  initial: { type: Object, default: null }
})
const emit = defineEmits(['update:modelValue', 'submitted'])

const formRef = ref()
const form = ref({})
const uploads = ref({})
const submitting = ref(false)
const inputs = {}
const saving = ref(false)
const busy = computed(() => submitting.value || saving.value)
const baseline = ref('')
const attempted = ref(false)
const finished = ref(false)
const revision = ref(null)
const isAward = computed(() => props.service?.name === '奖助学金申请')
const fields = computed(() => (props.service?.fields || []).filter(f =>
  f.key !== 'level' || ['国家励志奖学金', '国家助学金'].includes(form.value.award)))
const materials = computed(() => (props.service?.materials || []).filter(m => !m.award || m.award === form.value.award))
const selectedCount = computed(() => materials.value.filter(m => uploads.value[m.label]).length)
const progress = computed(() => formState(fields.value, form.value, materials.value, uploads.value))
function rulesFor(field) {
  return [{ required: !!field.required, trigger: ['blur', 'change'], validator: (_, value, done) => {
    const error = fieldError(field, form.value)
    done(error ? new Error(error) : undefined)
  } }]
}
watch(() => form.value.start, () => {
  if (form.value.end) formRef.value?.validateField('end').catch(() => {})
})
const transcript = computed(() => uploads.value[materials.value.find(m => m.kind === 'transcript')?.label]?.file)
const changes = computed(() => {
  if (!props.previous) return []
  const changed = fields.value.filter(f => String(form.value[f.key] ?? '') !== String(props.previous.form?.[f.key] ?? '')).map(f => f.label)
  for (const mat of materials.value) {
    const entry = uploads.value[mat.label]
    if (entry?.file || (!entry && props.previous.materials.some(m => m.label === mat.label))) changed.push(mat.label)
  }
  return changed
})
function flagged(label) {
  const reason = props.previous?.rejectReason || ''
  return reason.includes(label) || ['成绩单','证明','排名','获奖','学年','认定'].some(k => label.includes(k) && reason.includes(k))
}
watch(() => form.value.award, () => {
  if (!isAward.value) return
  const active = new Set(materials.value.map(m => m.label))
  for (const label of Object.keys(uploads.value)) if (!active.has(label)) remove(label)
  if (form.value.award === '国家奖学金') delete form.value.level
})
function snapshot() {
  return Object.fromEntries(fields.value.filter(f => form.value[f.key] != null)
    .map(f => [f.key, String(form.value[f.key])]))
}
async function saveText() {
  if (saving.value || submitting.value) return
  saving.value = true
  try {
    const data = snapshot()
    revision.value = await saveDraft({ serviceCode: props.service.code, form: data, revision: revision.value })
    baseline.value = JSON.stringify(data)
    window.dispatchEvent(new Event('campus-updated'))
    ElMessage.success('已保存，可从顶部消息与草稿箱继续填写')
  } catch { /* 请求错误已提示 */ }
  finally { saving.value = false }
}

function reset() {
  form.value = { ...props.initial, ...props.draft?.form, ...props.previous?.form }
  revision.value = props.draft?.revision || null
  baseline.value = JSON.stringify(snapshot())
  attempted.value = false
  finished.value = false
  uploads.value = {}
  for (const mat of props.previous?.materials || []) {
    if (materials.value.some(m => m.label === mat.label)) uploads.value[mat.label] = { path: mat.imagePath }
  }
  submitting.value = false
  if (formRef.value) formRef.value.clearValidate()
}

watch([() => props.modelValue, () => props.service], ([open]) => {
  if (open) reset()
}, { immediate: true })

const dirty = computed(() => props.modelValue && !finished.value && (props.previous
  ? changes.value.length > 0
  : JSON.stringify(snapshot()) !== baseline.value || Object.values(uploads.value).some(item => item.file)))
let confirming = false
async function canLeave() {
  if (busy.value || confirming) return false
  if (!dirty.value) return true
  confirming = true
  try {
    await ElMessageBox.confirm(props.previous ? '本次补交修改尚未提交，离开后将丢失。' :
      '未保存的修改和所选照片将丢失。可继续填写并保存文字草稿。', '要离开申请表吗？', {
      confirmButtonText: '放弃修改', cancelButtonText: '继续填写', type: 'warning'
    })
    return true
  } catch { return false }
  finally { confirming = false }
}
async function requestClose(done) {
  if (await canLeave()) {
    if (done) done()
    else emit('update:modelValue', false)
  }
}
function beforeUnload(event) {
  event.preventDefault()
  event.returnValue = ''
}
const router = useRouter()
watch(() => props.modelValue && !finished.value && (dirty.value || busy.value), (protect, _, cleanup) => {
  if (!protect) return
  const removeGuard = router.beforeEach(canLeave)
  window.addEventListener('beforeunload', beforeUnload)
  cleanup(() => {
    removeGuard()
    window.removeEventListener('beforeunload', beforeUnload)
  })
})

function setInputRef(label, el) {
  if (el) inputs[label] = el
}

function pick(label) {
  inputs[label]?.click()
}

function remove(label) {
  delete uploads.value[label]
  if (inputs[label]) inputs[label].value = ''
}

function onFile(label, event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    event.target.value = ''
    ElMessage.warning('正式附件请选择 JPG、PNG 或 WebP 照片')
    return
  }
  if (file.size > 8 * 1024 * 1024) {
    ElMessage.warning('照片请小于 8 MB')
    return
  }
  uploads.value[label] = { file }
  event.target.value = ''
}

function applyReview(values) {
  for (const field of props.service.fields || []) {
    const value = values[field.key]
    if (value == null) continue
    if (field.options?.length && !field.options.includes(value)) {
      ElMessage.info('该奖项不属于本表可申请项目，请手动选择')
    } else form.value[field.key] = value
  }
}

function toBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '')
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}

async function submit() {
  if (!props.service || busy.value) return
  attempted.value = true
  if (!await formRef.value.validate().catch(() => false)) return
  if (busy.value || !props.modelValue) return
  for (const mat of materials.value) {
    if (mat.required && !uploads.value[mat.label]) {
      ElMessage.warning(`请选择材料：${mat.label}`)
      inputs[mat.label]?.closest('.material-row')?.scrollIntoView({ block: 'center' })
      return
    }
  }
  submitting.value = true
  try {
    const attachments = []
    const serviceCode = props.service.code
    const data = snapshot()
    const files = uploads.value
    for (const field of fields.value) {
      if (field.type === 'number' && data[field.key]) data[field.key] = data[field.key].trim()
    }
    for (const { label } of materials.value) {
      const entry = files[label]
      if (!entry) continue
      if (!entry.path) {
        const res = await aiUpload({ purpose: 'material', data_b64: await toBase64(entry.file) })
        entry.path = res.image_path
      }
      if (uploads.value !== files || !props.modelValue) return
      attachments.push({ label, imagePath: entry.path })
    }
    const payload = { serviceCode, form: data, materials: attachments }
    const result = props.previous ? await resubmitApplication(props.previous.appNo, payload) : await createApplication(payload)
    finished.value = true
    if (revision.value) await deleteDraft({ serviceCode, revision: revision.value }).catch(() => {})
    window.dispatchEvent(new Event('campus-updated'))
    ElMessage.success(props.previous ? '已补交，等待重新审批' : '事项已提交，等待辅导员审批')
    emit('update:modelValue', false)
    emit('submitted', result)
  } catch {
    // 拦截器已提示
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.revision, .flagged { background: #fff6e8; color: #8d4b0d; padding: 10px; border-radius: 10px; font-size: 13px; }
.retention { text-align: left; color: #5a708d; font-size: 12px; line-height: 1.6; }
.submit-row { display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap; }
.readiness { margin: 14px 0 18px; padding: 12px 14px; border-radius: 12px; background: #f3f7ff; }
.readiness > div:first-child { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 6px; margin-bottom: 9px; font-size: 13px; color: #315586; }
.apply .material-row.missing { outline: 1px solid #ef8888; background: #fff7f7; }
.submit-row .el-button { margin: 0; }
@media(max-width: 570px) {
  .apply .material-row, .apply .materials-title { align-items: flex-start; flex-direction: column; gap: 6px; }
  .submit-row .el-button { padding: 6px 9px; }
}

.draft-tip { background: #eef5ff; color: #285598; padding: 10px 12px; border-radius: 10px; font-size: 13px; }
.apply-head {
  margin-bottom: 18px;
}

.apply-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.apply-desc {
  margin: 12px 0 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--ink-3);
}

.apply-form :deep(.el-form-item) {
  margin-bottom: 16px;
}

.materials {
  margin-top: 6px;
  padding-top: 16px;
  border-top: 1px dashed var(--line-strong);
}

.materials-title {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.materials-title strong {
  font-size: 14px;
}

.material-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid var(--line);
  margin-bottom: 8px;
}

.material-info {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.material-info strong {
  font-size: 13px;
  color: var(--ink-2);
}

.material-info em {
  color: var(--danger);
  font-style: normal;
}

.material-info span {
  font-size: 11.5px;
  color: var(--ink-4);
}

.material-action {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.file-input {
  display: none;
}
</style>
