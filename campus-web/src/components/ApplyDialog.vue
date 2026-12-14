<template>
  <el-dialog
    :model-value="modelValue"
    :title="service ? service.name : '发起事项'"
    width="min(640px, 94vw)"
    append-to-body
    destroy-on-close
    @update:model-value="(v) => emit('update:modelValue', v)"
    @open="reset"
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

      <p v-if="initial && Object.keys(initial).length" class="draft-tip">已填入对话中确认的信息，请核对后再提交。可直接修改。</p>
      <el-form ref="formRef" :model="form" label-position="top" class="apply-form">
        <el-form-item
          v-for="field in service.fields || []"
          :key="field.key"
          :label="field.label"
          :prop="field.key"
          :rules="field.required ? [{ required: true, message: `请填写${field.label}`, trigger: 'blur' }] : []"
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
            :placeholder="field.placeholder || `请填写${field.label}`"
          />

          <el-input
            v-else
            v-model="form[field.key]"
            :placeholder="field.placeholder || `请填写${field.label}`"
          />
        </el-form-item>
      </el-form>

      <div v-if="(service.materials || []).length" class="materials">
        <div class="materials-title">
          <strong>材料上传</strong>
          <span class="muted">照片仅用于本次事项核验，不会离开内网</span>
        </div>
        <div
          v-for="mat in service.materials"
          :key="mat.label"
          class="material-row"
        >
          <div class="material-info">
            <strong>{{ mat.label }}<em v-if="mat.required"> *</em></strong>
            <span>{{ mat.desc }}</span>
          </div>
          <div class="material-action">
            <span v-if="uploads[mat.label]" class="tag green">已上传</span>
            <span v-else class="tag gray">未上传</span>
            <el-button size="small" @click="pick(mat.label)">选择照片</el-button>
            <el-button
              v-if="uploads[mat.label]"
              size="small"
              text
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
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="submit">提交申请</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { aiUpload, createApplication } from '@/api'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  service: { type: Object, default: null },
  initial: { type: Object, default: null }
})
const emit = defineEmits(['update:modelValue', 'submitted'])

const formRef = ref()
const form = ref({})
const uploads = ref({})
const submitting = ref(false)
const inputs = {}

function reset() {
  form.value = { ...props.initial }
  uploads.value = {}
  submitting.value = false
  if (formRef.value) formRef.value.clearValidate()
}

watch(
  () => props.service,
  () => {
    if (props.modelValue) reset()
  }
)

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

async function onFile(label, event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (file.size > 8 * 1024 * 1024) {
    ElMessage.warning('照片请小于 8 MB')
    return
  }
  try {
    const dataB64 = await toBase64(file)
    const res = await aiUpload({ filename: file.name, data_b64: dataB64 })
    uploads.value[label] = res.image_path
    ElMessage.success('材料已上传')
  } catch {
    if (inputs[label]) inputs[label].value = ''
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
  if (!props.service || submitting.value) return
  const fields = props.service.fields || []
  for (const field of fields) {
    if (field.required && !String(form.value[field.key] ?? '').trim()) {
      ElMessage.warning(`请填写：${field.label}`)
      return
    }
  }
  for (const mat of props.service.materials || []) {
    if (mat.required && !uploads.value[mat.label]) {
      ElMessage.warning(`请上传材料：${mat.label}`)
      return
    }
  }
  submitting.value = true
  try {
    const materials = Object.entries(uploads.value).map(([label, imagePath]) => ({
      label,
      imagePath
    }))
    await createApplication({
      serviceCode: props.service.code,
      form: form.value,
      materials
    })
    ElMessage.success('事项已提交，等待辅导员审批')
    emit('update:modelValue', false)
    emit('submitted')
  } catch {
    // 拦截器已提示
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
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
