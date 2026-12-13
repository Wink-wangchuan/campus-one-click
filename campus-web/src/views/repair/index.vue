<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>拍照报修</h2>
        <p>拍一张故障照片，自动识别类型与紧急度；信息不全先追问，不硬建单。</p>
      </div>
      <span class="chip plain"><span class="dot"></span>图片识别 + 工单闭环</span>
    </div>

    <div class="grid">
      <!-- 左：上传 + 识别结果 -->
      <section class="card">
        <h3>1. 上传故障照片</h3>
        <p class="hint">支持 JPG / PNG / WebP，单张不超过 8 MB；照片只在校内流转。</p>

        <label class="drop" :class="{ filled: previewUrl }" @click="pick">
          <input ref="fileRef" type="file" accept="image/*" hidden @change="onFile" />
          <img v-if="previewUrl" :src="previewUrl" alt="预览" />
          <template v-else>
            <span class="drop-icon">＋</span>
            <strong>点击选择照片</strong>
            <small>也可以直接把文件拖进来</small>
          </template>
        </label>

        <div v-if="uploading" class="state">正在识别照片…</div>

        <div v-if="vision" class="vision">
          <div class="vision-row">
            <span>识别类型</span><strong>{{ vision.fault_type || '—' }}</strong>
          </div>
          <div class="vision-row">
            <span>紧急度</span>
            <strong :class="{ urgent: vision.urgency === '紧急' }">{{ vision.urgency || '—' }}</strong>
          </div>
          <div class="vision-row">
            <span>置信度</span><strong>{{ pct(vision.confidence) }}</strong>
          </div>
          <div v-if="vision.model" class="vision-row">
            <span>识别模型</span><strong class="model">{{ vision.model }}</strong>
          </div>
          <p class="vision-reason">{{ vision.reason }}</p>
          <p v-if="vision.need_confirm" class="warn">
            置信度偏低，请核对下面自动带出的信息再提交。
          </p>
        </div>
      </section>

      <!-- 右：表单 -->
      <section class="card">
        <h3>2. 确认报修信息</h3>
        <el-form :model="form" label-position="top" class="form">
          <el-form-item label="故障地点" required>
            <el-input v-model="form.location" placeholder="例如：3 号宿舍楼 502" maxlength="120" />
          </el-form-item>
          <el-form-item label="故障类型" required>
            <el-select v-model="form.category" placeholder="请选择" style="width: 100%">
              <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
            </el-select>
          </el-form-item>
          <el-form-item label="故障描述" required>
            <el-input
              v-model="form.description"
              type="textarea"
              :rows="3"
              maxlength="500"
              show-word-limit
              placeholder="例如：洗手池下方水管一直漏水，地面已经有积水"
            />
          </el-form-item>
          <el-form-item label="紧急度">
            <el-radio-group v-model="form.urgency">
              <el-radio-button label="一般" />
              <el-radio-button label="紧急" />
            </el-radio-group>
          </el-form-item>
          <el-form-item label="联系电话（选填）">
            <el-input v-model="form.contact" placeholder="方便维修师傅联系你" maxlength="100" />
          </el-form-item>
          <el-button
            type="primary"
            class="submit"
            :loading="submitting"
            :disabled="!canSubmit"
            @click="submit"
          >
            提交报修
          </el-button>
        </el-form>
      </section>
    </div>

    <el-dialog v-model="doneVisible" title="报修已登记" width="420px">
      <p class="done-no">{{ doneTicket }}</p>
      <p class="done-tip">后勤服务大厅会在 1 个工作日内派单，可凭工单号在「我的工单」查看进度。</p>
      <template #footer>
        <el-button @click="doneVisible = false">继续报修</el-button>
        <el-button type="primary" @click="goTickets">查看我的工单</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { aiCreateTicket, aiUpload } from '@/api'

const router = useRouter()
const fileRef = ref()
const previewUrl = ref('')
const uploading = ref(false)
const submitting = ref(false)
const vision = ref(null)
const uploadId = ref(null)
const doneVisible = ref(false)
const doneTicket = ref('')

const categories = ['水电', '网络', '家具', '空调', '门锁', '其他']

const form = reactive({
  location: '',
  category: '',
  description: '',
  urgency: '一般',
  contact: ''
})

const canSubmit = computed(
  () => form.location.trim() && form.category && form.description.trim() && !submitting.value
)

function pct(v) {
  if (typeof v !== 'number') return '—'
  return Math.round(v * 100) + '%'
}

function pick() {
  fileRef.value && fileRef.value.click()
}

async function onFile(e) {
  const file = e.target.files && e.target.files[0]
  if (!file) return
  if (file.size > 8 * 1024 * 1024) {
    ElMessage.error('照片不能超过 8 MB')
    return
  }
  previewUrl.value = URL.createObjectURL(file)
  uploading.value = true
  vision.value = null
  uploadId.value = null
  try {
    const dataUrl = await readAsDataURL(file)
    const b64 = String(dataUrl).split(',')[1]
    const res = await aiUpload({ data_b64: b64, filename: file.name, hint_text: form.description })
    uploadId.value = res.upload_id
    vision.value = res.vision || null
    if (vision.value) {
      if (vision.value.fault_type && categories.includes(vision.value.fault_type)) {
        form.category = vision.value.fault_type
      }
      if (vision.value.urgency) form.urgency = vision.value.urgency
      if (!form.description && vision.value.reason) form.description = vision.value.reason
    }
  } catch (err) {
    ElMessage.error(err.userMessage || '照片识别失败，请重试')
  } finally {
    uploading.value = false
  }
}

function readAsDataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}

async function submit() {
  if (!form.location.trim() || !form.category || !form.description.trim()) {
    ElMessage.warning('请填写地点、类型和描述')
    return
  }
  submitting.value = true
  try {
    const payload = {
      location: form.location.trim(),
      category: form.category,
      description: form.description.trim(),
      urgency: form.urgency,
      contact: form.contact.trim()
    }
    if (uploadId.value) payload.upload_id = uploadId.value
    const res = await aiCreateTicket(payload)
    doneTicket.value = res.ticket && res.ticket.ticket_id ? res.ticket.ticket_id : '已提交'
    doneVisible.value = true
    form.location = ''
    form.category = ''
    form.description = ''
    form.contact = ''
    previewUrl.value = ''
    vision.value = null
    uploadId.value = null
  } catch (err) {
    ElMessage.error(err.userMessage || '提交失败，请稍后再试')
  } finally {
    submitting.value = false
  }
}

function goTickets() {
  doneVisible.value = false
  router.push('/tickets')
}
</script>

<style scoped>
.page { padding: 4px 2px 24px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 18px; }
.page-head h2 { margin: 0 0 6px; font-size: 22px; }
.page-head p { margin: 0; color: #64748b; font-size: 14px; }
.chip { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 999px; background: #eff6ff; color: #1d4ed8; font-size: 13px; white-space: nowrap; }
.dot { width: 7px; height: 7px; border-radius: 50%; background: #22c55e; }
.grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 18px; }
.card { background: #fff; border: 1px solid #e8eef7; border-radius: 16px; padding: 20px 22px; box-shadow: 0 10px 30px rgba(15, 23, 42, .04); }
.card h3 { margin: 0 0 6px; font-size: 16px; }
.hint { margin: 0 0 14px; color: #8492a6; font-size: 13px; }
.drop { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; min-height: 210px; border: 1.5px dashed #c7d6ea; border-radius: 14px; background: #f8fbff; cursor: pointer; overflow: hidden; transition: .2s; }
.drop:hover { border-color: #5b9dff; background: #f3f8ff; }
.drop.filled { padding: 0; border-style: solid; }
.drop img { width: 100%; height: 210px; object-fit: contain; background: #f1f5f9; }
.drop-icon { font-size: 30px; color: #5b9dff; line-height: 1; }
.drop strong { font-size: 14px; color: #334155; }
.drop small { color: #94a3b8; font-size: 12px; }
.state { margin-top: 12px; color: #2563eb; font-size: 13px; }
.vision { margin-top: 14px; padding: 14px 16px; border-radius: 12px; background: #f6f9ff; border: 1px solid #e2ecff; }
.vision-row { display: flex; justify-content: space-between; font-size: 13px; padding: 3px 0; color: #475569; }
.vision-row strong { color: #0f172a; }
.vision-row strong.model { font-weight: 600; font-size: 12px; color: #2563eb; word-break: break-all; text-align: right; max-width: 62%; }
.urgent { color: #dc2626 !important; }
.vision-reason { margin: 8px 0 0; font-size: 12.5px; color: #64748b; line-height: 1.6; }
.warn { margin: 8px 0 0; font-size: 12.5px; color: #b45309; }
.form :deep(.el-form-item) { margin-bottom: 14px; }
.submit { width: 100%; height: 42px; margin-top: 4px; }
.done-no { margin: 0 0 8px; font-size: 22px; font-weight: 700; color: #1d4ed8; letter-spacing: 1px; }
.done-tip { margin: 0; color: #64748b; font-size: 13px; line-height: 1.7; }
@media (max-width: 1000px) { .grid { grid-template-columns: 1fr; } }
</style>
