<template>
  <div class="page repair">
    <div class="page-head">
      <div>
        <h1>拍照报修</h1>
        <p>上传照片，AI 帮你填写故障信息。没有照片也可以直接填表。</p>
      </div>
      <router-link class="history" to="/tickets"><el-icon><Tickets /></el-icon>我的工单<el-icon><ArrowRight /></el-icon></router-link>
    </div>
    <div class="workspace">
      <section class="panel photos" aria-labelledby="photo-title">
        <div class="section-head">
          <h2 id="photo-title"><span>01</span>现场照片</h2>
          <span v-if="!preview" class="optional">选填</span>
          <button v-else class="link" :disabled="submitting" @click="clearPhoto">
            <el-icon><Close /></el-icon>{{ sample ? '退出体验' : '移除照片' }}
          </button>
        </div>
        <input ref="picker" type="file" hidden accept="image/jpeg,image/png,image/webp" @change="onFile">
        <input ref="camera" type="file" hidden capture="environment" accept="image/*" @change="onFile">
        <div class="drop" :class="{ dragging, filled: preview }"
             @dragover.prevent="dragging = !submitting" @dragleave.self="dragging = false"
             @drop.prevent="onDrop">
          <button v-if="!preview" class="choose" :disabled="submitting" @click="picker.click()">
            <svg class="illustration" viewBox="0 0 160 115" fill="none" aria-hidden="true">
              <defs>
                <linearGradient id="body" x1="31" y1="20" x2="114" y2="94" gradientUnits="userSpaceOnUse">
                  <stop stop-color="#80baff"/><stop offset="1" stop-color="#2156db"/>
                </linearGradient>
                <linearGradient id="lens" x2=".85" y2="1">
                  <stop stop-color="#4d91fa"/><stop offset="1" stop-color="#173ca3"/>
                </linearGradient>
              </defs>
              <ellipse cx="80" cy="98" rx="51" ry="5" fill="#dbe8fe"/>
              <g transform="rotate(-7 80 56)">
                <path d="M37 32h16l5-9q2-4 7-4h27q5 0 7 4l5 9h15q10 0 10 10v39q0 11-11 11H38Q27 92 27 81V42q0-10 10-10" fill="#2554cf"/>
                <path d="M36 29h17l5-9q2-4 7-4h27q5 0 7 4l5 9h14q10 0 10 10v39q0 10-10 10H37Q26 88 26 78V39q0-10 10-10" fill="url(#body)"/>
                <rect x="36" y="38" width="14" height="6" rx="3" fill="#e2f1ff"/>
                <circle cx="78" cy="58" r="26" fill="#164acb"/>
                <circle cx="78" cy="56" r="25" fill="#fff"/>
                <circle cx="78" cy="56" r="19" fill="url(#lens)"/>
                <circle cx="78" cy="56" r="12" stroke="#8ac9ff" stroke-width="2"/>
                <circle cx="72" cy="50" r="4" fill="white"/>
                <circle cx="113" cy="41" r="4" fill="#a5f3ea"/>
              </g>
              <path d="M129 7q1 13 14 14-13 1-14 14-1-13-14-14 13-1 14-14" fill="#14b8ac"/>
              <path d="M18 59q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9" fill="#6f9efc"/>
            </svg>
            <strong>{{ dragging ? '松开以识别照片' : '拖放照片到这里' }}</strong>
            <small>JPG、PNG 或 WebP · 单张不超过 8 MB</small>
            <span class="pick"><el-icon><Upload /></el-icon>选择照片</span>
          </button>
          <template v-else>
            <button class="zoom" aria-label="查看大图" @click="showImage = true">
              <img :src="preview" :alt="sample ? 'AI 生成的模拟报修照片' : '现场照片预览'">
              <span class="zoom-icon"><el-icon><ZoomIn /></el-icon></span>
            </button>
            <span v-if="sample" class="sample-tag">模拟照片 · 仅体验</span>
            <span v-if="uploading" class="scan"></span>
          </template>
        </div>
        <div class="under">
          <span v-if="file" class="filename">{{ file.name }}</span>
          <span v-else-if="sample">示例照片不会生成工单</span>
          <span v-else class="desktop-tip">也可以粘贴剪贴板中的图片</span>
          <button class="link camera" :disabled="submitting" @click="camera.click()"><el-icon><Camera /></el-icon>拍照</button>
          <button v-if="preview" class="link" :disabled="submitting" @click="picker.click()">更换照片</button>
        </div>
        <div aria-live="polite">
          <div v-if="uploading" class="notice">
            <strong><el-icon class="is-loading"><Loading /></el-icon>正在识别照片</strong>
            <p>可以先填写地点和联系方式，手动填写的内容会保留。</p>
          </div>
          <div v-else-if="error" class="notice warn" role="alert">
            <strong>照片未上传成功</strong><p>{{ error }}</p>
            <button class="link" @click="recognize">重新上传</button>
          </div>
          <div v-else-if="vision && !isVision" class="notice warn">
            <strong>{{ sample ? '暂时无法识别示例' : '照片已上传，请手动填写' }}</strong>
            <p>视觉模型暂不可用，本次未读图。<TypewriterText v-if="!sample && vision.fault_type !== '其他'" :text="vision.reason" /></p>
            <button v-if="sample" class="link" @click="recognize">重新识别</button>
          </div>
          <div v-else-if="isVision" class="notice" :class="{ warn: uncertain }">
            <div class="result-title">
              <strong><el-icon><View /></el-icon>{{ uncertain ? '需要人工核对' : '视觉识别结果' }}</strong>
              <span v-if="confidence !== null">置信度 {{ confidence }}%</span>
            </div>
            <div class="tags">
              <b>{{ vision.fault_type }}</b><b :class="{ urgent: vision.urgency === '紧急' }">{{ vision.urgency }}</b>
            </div>
            <p><TypewriterText :text="vision.reason" /></p>
            <p v-if="uncertain">照片中的故障不够明确，未自动填写。请补充描述或换一张近照。</p>
            <p v-else-if="sample">示例仅预填空白项，退出后会清除自动填写的内容。</p>
            <p v-else>请按现场情况核对报修信息。</p>
            <small v-if="vision.model">模型 {{ vision.model }}</small>
          </div>
          <button v-else class="demo" :disabled="submitting" @click="chooseSample">
            <img src="/scene-01.jpg" alt="" loading="lazy">
            <span><strong>试试照片识别</strong><small>使用 AI 生成的示例，不会提交工单</small></span>
            <el-icon><VideoPlay /></el-icon>
          </button>
        </div>
        <div class="privacy">
          <el-icon><InfoFilled /></el-icon>
          <span>照片会自动上传到视觉模型，大图会先压缩。请拍清故障部位，避开人脸和证件。</span>
        </div>
      </section>

      <section class="panel details" aria-labelledby="details-title">
        <div class="section-head"><h2 id="details-title"><span>02</span>报修信息</h2></div>
        <form @submit.prevent="submit">
          <fieldset :disabled="submitting">
            <div class="row">
              <label>故障地点<input v-model="form.location" required maxlength="120" placeholder="如 3 号宿舍楼 502 室"></label>
              <label>联系电话 <small>选填</small><input v-model="form.contact" type="tel" autocomplete="tel" maxlength="100" placeholder="便于维修人员联系"></label>
            </div>
            <fieldset>
              <legend>故障类型</legend>
              <div class="options categories">
                <label v-for="[name, icon] in categories" :key="name">
                  <input v-model="form.category" type="radio" name="category" :value="name" required @change="edit('category')">
                  <span><el-icon><component :is="icon" /></el-icon>{{ name }}</span>
                </label>
              </div>
            </fieldset>
            <label class="description">故障描述
              <textarea v-model="form.description" required maxlength="500" rows="3"
                placeholder="请描述损坏部位、出现时间和影响，例如洗手池下方水管漏水，地面有积水。"
                @input="edit('description')"></textarea>
              <small>{{ form.description.length }} / 500</small>
            </label>
            <fieldset>
              <legend>紧急程度</legend>
              <div class="options urgency">
                <label v-for="name in ['一般', '紧急']" :key="name" :class="{ urgent: name === '紧急' }">
                  <input v-model="form.urgency" type="radio" name="urgency" :value="name" @change="edit('urgency')" @click="edit('urgency')">
                  <span><i></i>{{ name }}</span>
                </label>
              </div>
            </fieldset>
            <div class="actions">
              <button v-if="sample" type="button" class="primary" @click="clearPhoto">退出体验，返回报修</button>
              <button v-else type="submit" class="primary" :disabled="!canSubmit">
                <el-icon v-if="submitting" class="is-loading"><Loading /></el-icon>
                {{ submitting ? '提交中…' : uploading ? '照片识别中…' : '提交报修' }}
                <el-icon v-if="!submitting && !uploading"><Right /></el-icon>
              </button>
              <small v-if="!sample && !submitting">{{ footerHint }}</small>
            </div>
          </fieldset>
        </form>
      </section>
    </div>
    <el-image-viewer v-if="showImage && preview" :url-list="[preview]" teleported @close="showImage = false" />
    <el-dialog v-model="doneVisible" title="报修已登记" width="min(420px, 92vw)" append-to-body>
      <p class="done-id">{{ doneTicket }}</p>
      <p>可以在「我的工单」中查看处理进度。</p>
      <template #footer>
        <el-button @click="doneVisible = false">继续报修</el-button>
        <el-button type="primary" @click="router.push(ticketRoute(doneTicket))">查看这张工单</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import TypewriterText from '@/components/TypewriterText.vue'
import { computed, onMounted, onBeforeUnmount, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ticketRoute } from '@/utils/tickets'
import { ElMessage } from 'element-plus'
import { aiCreateTicket, aiUpload } from '@/api'

const router = useRouter()
const picker = ref(null)
const camera = ref(null)
const file = ref(null)
const sample = ref(false)
const preview = ref('')
const dragging = ref(false)
const showImage = ref(false)
const uploading = ref(false)
const submitting = ref(false)
const error = ref('')
const vision = ref(null)
const uploadId = ref(null)
const doneVisible = ref(false)
const doneTicket = ref('')
const categories = [
  ['水电', 'Lightning'], ['网络', 'Connection'], ['空调', 'Refrigerator'],
  ['门锁', 'Lock'], ['家具', 'OfficeBuilding'], ['其他', 'MoreFilled']
]
const defaults = { location: '', contact: '', category: '', description: '', urgency: '一般' }
const form = reactive({ ...defaults })
const manual = new Set()
const auto = new Set()
let request
let pendingTicket

const isVision = computed(() => vision.value?.backend === 'vision_api')
const confidence = computed(() => {
  const n = vision.value?.confidence
  return Number.isFinite(n) && n >= 0 && n <= 1 ? Math.round(n * 100) : null
})
const uncertain = computed(() => vision.value?.need_confirm !== false || confidence.value === null)
const missing = computed(() => [
  !form.location.trim() && '地点', !form.category && '类型', !form.description.trim() && '描述'
].filter(Boolean))
const canSubmit = computed(() => !sample.value && !uploading.value && !submitting.value &&
  !missing.value.length && (!file.value || !!uploadId.value))
const footerHint = computed(() => {
  if (error.value) return '请重试，或移除照片后提交文字报修'
  if (missing.value.length) return '请补充故障' + missing.value.join('、')
  return uploading.value ? '请等待照片上传完成' : '提交后可在「我的工单」查看进度'
})

function edit(key) {
  auto.delete(key)
  manual.add(key)
}

function clearPhoto() {
  request?.abort()
  request = null
  if (file.value) URL.revokeObjectURL(preview.value)
  file.value = null
  preview.value = ''
  sample.value = false
  showImage.value = false
  uploading.value = false
  error.value = ''
  vision.value = null
  uploadId.value = null
  dragging.value = false
  for (const key of auto) form[key] = defaults[key]
  auto.clear()
}

function choose(files) {
  if (submitting.value || !files?.length) return
  if (files.length !== 1) return ElMessage.warning('每次请只选择一张照片')
  const next = files[0]
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(next.type))
    return ElMessage.warning('请选择 JPG、PNG 或 WebP 照片')
  if (!next.size || next.size > 8 * 1024 * 1024)
    return ElMessage.warning('请选择非空且不超过 8 MB 的照片')
  clearPhoto()
  file.value = next
  preview.value = URL.createObjectURL(next)
  recognize()
}

function onFile(e) {
  choose(e.target.files)
  e.target.value = ''
}
function onDrop(e) {
  dragging.value = false
  choose(e.dataTransfer.files)
}
function paste(e) {
  if (!e.clipboardData?.files.length || doneVisible.value || showImage.value || submitting.value) return
  e.preventDefault()
  choose(e.clipboardData.files)
}
onMounted(() => window.addEventListener('paste', paste))
onBeforeUnmount(() => {
  window.removeEventListener('paste', paste)
  clearPhoto()
})

function chooseSample() {
  clearPhoto()
  sample.value = true
  preview.value = '/scene-01.jpg'
  recognize()
}

async function preparePhoto(original) {
  if (original.size < 768 * 1024 || !window.createImageBitmap) return original
  let bitmap
  try {
    bitmap = await createImageBitmap(original)
    const ratio = Math.min(1, 1920 / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(bitmap.width * ratio))
    canvas.height = Math.max(1, Math.round(bitmap.height * ratio))
    const context = canvas.getContext('2d')
    context.fillStyle = 'white'
    context.fillRect(0, 0, canvas.width, canvas.height)
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    const jpeg = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.86))
    if (jpeg?.size && jpeg.size < original.size) {
      return new File([jpeg], original.name.replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' })
    }
  } catch {
    // 浏览器不支持压缩时保留原始照片，仍由上传接口校验格式。
  } finally {
    bitmap?.close()
  }
  return original
}

function readImage(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result.split(',')[1])
    reader.onerror = reject
    reader.readAsDataURL(blob)
  })
}

async function recognize() {
  if (uploading.value || submitting.value) return
  const controller = new AbortController()
  const { signal } = controller
  request = controller
  uploading.value = true
  error.value = ''
  vision.value = null
  try {
    let photo = file.value
    if (sample.value) {
      const response = await fetch(preview.value, { signal })
      if (!response.ok) throw new Error('sample')
      photo = await response.blob()
    } else {
      photo = await preparePhoto(photo)
    }
    if (signal.aborted) return
    const data_b64 = await readImage(photo)
    if (signal.aborted) return
    const payload = sample.value
      ? { data_b64, filename: 'scene-01.jpg', preview_only: true }
      : { data_b64, filename: photo.name.slice(-200), hint_text: form.description }
    const result = await aiUpload(payload, signal)
    if (signal.aborted) return
    if (!result?.ok || (sample.value ? !result.preview_only : !result.upload_id)) throw new Error('upload')
    uploadId.value = result.upload_id || null
    vision.value = result.vision || { backend: 'manual' }
    if (!isVision.value || uncertain.value) return
    const { fault_type, urgency, reason } = vision.value
    const suggestions = {
      category: categories.some(([name]) => name === fault_type) && fault_type,
      urgency: ['一般', '紧急'].includes(urgency) && urgency,
      description: typeof reason === 'string' && reason.slice(0, 500)
    }
    for (const [key, value] of Object.entries(suggestions)) {
      if (value && !manual.has(key)) {
        form[key] = value
        auto.add(key)
      }
    }
  } catch (err) {
    if (!signal.aborted) {
      error.value = err.response?.status === 413 ? '照片过大，请换一张较小的照片。'
        : err.response?.status === 415 ? '照片无法读取，请选择有效的 JPG、PNG 或 WebP 文件。'
          : '请检查网络并重试，或移除照片后填写文字报修。'
    }
  } finally {
    if (!signal.aborted) uploading.value = false
  }
}

async function submit() {
  if (!canSubmit.value) return
  submitting.value = true
  try {
    const payload = Object.fromEntries(Object.entries(form).map(([key, val]) => [key, val.trim()]))
    if (uploadId.value) payload.upload_id = uploadId.value
    else {
      // 同一份文字报修在网络中断后重试，复用请求编号。
      const fingerprint = JSON.stringify(payload)
      if (pendingTicket?.fingerprint !== fingerprint) {
        const id = Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-')
        pendingTicket = { fingerprint, id }
      }
      payload.request_id = pendingTicket.id
    }
    const result = await aiCreateTicket(payload)
    if (!result?.ticket?.ticket_id) {
      ElMessage.error('未收到工单号，请到「我的工单」核实')
      return
    }
    doneTicket.value = result.ticket.ticket_id
    window.dispatchEvent(new Event('campus-updated'))
    doneVisible.value = true
    clearPhoto()
    Object.assign(form, defaults)
    manual.clear()
    pendingTicket = null
  } catch {
    // 请求拦截器已展示错误。保留表单和请求编号，便于重试。
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.repair { max-width: 1260px; }
.page-head { align-items: center; }
.history,.link,.pick,.primary,.result-title strong,.notice strong,.zoom-icon {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
}
.history,.link { font-size: 13px; color: #245bce; font-weight: 550; }
.history { background: white; border: 1px solid #dbe4f2; padding: 9px 13px; border-radius: 9px; }
.history:hover,.demo:hover { border-color: #91b4fa; }
button,input,textarea { font: inherit; }
button { border: none; background: none; color: inherit; cursor: pointer; padding: 0; }
button:disabled { cursor: not-allowed; }
button:focus-visible,a:focus-visible { outline: 3px solid #88b6ff; outline-offset: 2px; }
.workspace { display: grid; grid-template-columns: minmax(0, .91fr) minmax(0, 1.09fr); gap: 20px; }
.panel { background: #fff; border: 1px solid #e1e7f0; border-radius: 17px; padding: 23px; box-shadow: 0 5px 20px #20335408; min-width: 0; }
.section-head,.under,.result-title { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.section-head { margin-bottom: 21px; }
.section-head h2 { font-size: 17px; margin: 0; display: flex; align-items: center; gap: 10px; }
h2 span { color: #245fe2; background: #edf4ff; font-size: 13px; padding: 6px 8px; border-radius: 8px; font-variant-numeric: tabular-nums; }
small,.optional,.under,.privacy { color: #64748b; font-size: 12px; font-weight: 400; }
.drop {
  display: grid; position: relative; min-height: 265px; border: 1.5px dashed #aac6f1;
  border-radius: 14px; overflow: hidden; transition: border-color .18s;
  background: radial-gradient(ellipse, #f6faff 32%, transparent 81%), radial-gradient(#d7e6fc .9px, transparent 1px) 0 0 / 16px 16px, #f4f8ff;
}
.drop:hover,.drop.dragging { border-color: #2563eb; }
.drop.dragging { background: #e6f1ff; }
.drop.dragging > * { pointer-events: none; }
.drop:focus-within { outline: 3px solid #88b6ff; }
.drop.filled { border: 1px solid #e3ebf6; background: #f1f5fa; }
.choose { width: 100%; display: flex; justify-content: center; align-items: center; flex-direction: column; gap: 8px; padding: 20px 4px 24px; }
.illustration { width: 132px; margin-bottom: 2px; }
.choose strong { font-size: 16px; }
.pick { margin-top: 10px; background: white; color: #245fd9; border: 1px solid #bed2f6; border-radius: 9px; padding: 9px 18px; font-size: 14px; font-weight: 600; box-shadow: 0 3px 9px #2563eb0d; }
.choose:hover .pick { background: #edf4ff; }
.zoom { cursor: zoom-in; }
.zoom img { display: block; width: 100%; position: absolute; inset: 0; height: 100%; object-fit: contain; }
.zoom-icon,.sample-tag { position: absolute; background: #142744cd; color: white; padding: 7px; border-radius: 8px; }
.zoom-icon { right: 12px; bottom: 12px; font-size: 18px; }
.sample-tag { top: 12px; left: 12px; font-size: 12px; padding: 5px 9px; pointer-events: none; }
.scan { position: absolute; left: 0; width: 100%; height: 3px; background: #62f7ff; box-shadow: 0 -9px 24px 5px #36c6eaa6; animation: scan 1.9s ease-in-out infinite alternate; pointer-events: none; }
@keyframes scan { from { top: 0; } to { top: 99%; } }
@media (prefers-reduced-motion:reduce) { .scan { animation:none; } }
.under { margin: 10px 0 16px; min-height: 20px; }
.under .link { white-space: nowrap; }
.filename { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.demo { width: 100%; display: flex; align-items: center; gap: 12px; padding: 12px; border: 1px solid #e3e9f2; border-radius: 12px; text-align: left; }
.demo img { border-radius: 8px; width: 65px; height: 50px; object-fit: cover; }
.demo strong,.demo small { display: block; line-height: 1.6; }
.demo strong { font-size: 14px; margin-bottom: 2px; }
.demo .el-icon { margin-left: auto; font-size: 24px; color: #2864de; }
.privacy { display: flex; align-items: flex-start; gap: 7px; line-height: 1.75; margin-top: 17px; }
.privacy .el-icon { font-size: 15px; margin-top: 3px; color: #8699b7; flex-shrink: 0; }
.notice { border-radius: 12px; padding: 15px; background: #f1f6ff; font-size: 13px; color: #2853ac; }
.notice strong { font-size: 14px; }
.notice p { margin: 7px 0 0; line-height: 1.65; color: #40516b; overflow-wrap: anywhere; }
.notice small { display: block; margin-top: 9px; overflow-wrap: anywhere; }
.notice .link { margin-top: 8px; }
.notice.warn { background: #fff7e8; color: #965408; }
.tags { display: flex; gap: 7px; margin-top: 10px; }
.tags b { background: white; padding: 4px 9px; border-radius: 6px; }
.tags .urgent { color: #c93423; }
fieldset,legend { min-width: 0; padding: 0; border: 0; margin: 0; }
form > fieldset { display: grid; gap: 18px; }
.row,.options { display: grid; gap: 10px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.row { grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 14px; }
label,legend { font-size: 14px; font-weight: 550; line-height: 20px; color: #26354f; }
label small { margin-left: 4px; }
.row input,textarea { display: block; width: 100%; border: 1px solid #d9e1ed; border-radius: 9px; padding: 10px 12px; line-height: 1.45; font-weight: 400; margin-top: 8px; color: #1a2940; background: #fff; }
.row input::placeholder,textarea::placeholder { color: #8493aa; font-size: 13px; }
.row input:focus,textarea:focus { outline: none; border-color: #4a83ef; box-shadow: 0 0 0 3px #e8f1ff; }
.description { position: relative; }
textarea { padding-bottom: 23px; min-height: 97px; resize: vertical; }
.description small { position: absolute; right: 13px; bottom: 4px; }
.options { margin-top: 8px; }
.categories { grid-template-columns: repeat(3,minmax(0,1fr)); }
.options label { position: relative; cursor: pointer; }
.options input { position: absolute; opacity: 0; width: 1px; height: 1px; }
.options span { min-height: 40px; display: flex; justify-content: center; align-items: center; gap: 8px; border-radius: 9px; border: 1px solid #dce4ee; font-size: 13px; font-weight: 500; color: #455673; }
.options .el-icon { font-size: 17px; }
.options label:hover span { border-color: #95b6f3; }
.options input:checked + span { color: #2056ca; background: #eff5ff; border-color: #6096f8; font-weight: 600; }
.options input:focus-visible + span { outline: 2px solid #71a4ff; outline-offset: 2px; }
.urgency i { width: 7px; height: 7px; background: #389d89; border-radius: 50%; }
.urgent i { background: #e76044; }
.urgent input:checked + span { border-color: #ed927e; color: #b73520; background: #fff4ed; }
.primary { width: 100%; border-radius: 10px; min-height: 44px; font-size: 15px; font-weight: 600; color: #fff; background: #2563eb; }
.primary:hover:not(:disabled) { background: #1d50c4; }
.primary:disabled { background: #dae6fc; color: #516a99; }
.actions small { display: block; text-align: center; margin-top: 7px; }
.done-id { font-weight: 700; font-size: 20px; color: #2563eb; }
@media (min-width: 986px) and (max-height: 810px) {
  .repair { padding-top: 16px; padding-bottom: 14px; }
  .page-head { margin-bottom: 14px; }
  .panel { padding: 17px 20px; }
  .section-head { margin-bottom: 13px; }
  form > fieldset { gap: 12px; }
  .drop { min-height: 219px; }
  .choose { padding: 12px 0 16px; }
  .illustration { width: 106px; }
  .under { margin: 8px 0 11px; }
  .privacy { margin-top: 12px; }
  .options span { min-height: 36px; }
  .notice { padding: 12px; }
  .notice p { margin-top: 5px; }
  .row input { padding: 8px 11px; }
  textarea { min-height: 88px; }
}
@media (max-width: 1160px) {
  .panel { padding: 18px; }
  .workspace { gap: 15px; }
  .row { gap: 10px; }
}
@media (max-width: 985px) {
  .workspace { grid-template-columns: minmax(0, 1fr); }
  .row { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .drop { min-height: 215px; }
  .choose { padding: 12px 0 17px; }
  .illustration { width: 98px; }
}
@media (max-width: 600px) {
  .repair { padding: 15px 12px 28px; }
  .page-head { align-items: flex-start; flex-wrap: nowrap; margin-bottom: 14px; }
  .page-head h1 { font-size: 20px; }
  .page-head p { font-size: 12px; line-height: 1.6; }
  .history { flex-shrink: 0; font-size: 12px; padding: 8px; gap: 4px; }
  .panel { padding: 16px; }
  .section-head { margin-bottom: 14px; }
  .section-head h2 { font-size: 16px; }
  .desktop-tip { display: none; }
  .under > span:not(.desktop-tip) { flex: 1; min-width: 0; }
  .row input,textarea { font-size: 16px; }
  .camera { margin: 0 auto; min-height: 32px; }
  .under { margin: 6px 0 9px; }
  .choose strong { font-size: 0; }
  .choose strong::before { content: '上传现场照片'; font-size: 15px; }
  .demo { padding: 9px; gap: 9px; }
  .demo img { width: 52px; height: 46px; }
  .demo small { font-size: 11px; }
  .row { grid-template-columns: minmax(0, 1fr); }
  .options { gap: 7px; }
  .options span { gap: 4px; }
}
</style>
