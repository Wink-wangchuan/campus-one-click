<template>
  <div class="page chat-page">
    <div class="page-head">
      <h1>校园问答</h1>
      <div class="actions">
        <span v-if="aiUp !== null" class="connection">
          <span class="status-dot" :class="{ down: !aiUp }"></span>{{ aiUp ? '问答服务在线' : '服务连接异常' }}
        </span>
        <el-button v-if="messages.length" plain size="small" @click="newChat">
          <el-icon><Plus /></el-icon> 新对话
        </el-button>
      </div>
    </div>

    <div class="chat-shell">
      <div ref="listRef" class="chat-list" role="log" aria-label="问答记录">
        <div v-if="!messages.length" class="chat-welcome">
          <div class="welcome-icon"><el-icon><ChatDotRound /></el-icon></div>
          <h2>今天想办什么事？</h2>
          <p>{{ user.isStudent ? '先了解条件和流程，再从回答下方进入办理页面。' : '查询校园政策、办事材料和审批流程。' }}</p>
          <div class="suggestions">
            <button v-for="[icon, title, text] in suggestions" :key="text" class="suggestion" @click="send(text)">
              <el-icon><component :is="icon" /></el-icon>
              <span><strong>{{ title }}</strong>{{ text }}</span>
            </button>
          </div>
        </div>

        <div v-for="(msg, idx) in messages" :key="idx" class="msg" :class="msg.role">
          <span v-if="msg.role === 'bot'" class="bot-avatar"><el-icon><ChatDotRound /></el-icon></span>
          <div class="msg-body">
            <div v-if="msg.origin" class="origin">
              <strong>{{ msg.origin }}</strong>
              <span v-if="msg.agent">{{ msg.agent }}</span>
              <span v-if="msg.time">{{ msg.time }}</span>
            </div>
            <div class="bubble">{{ msg.text }}</div>
            <div v-if="msg.degraded" class="notice">本次未能取得 AgentArts 回答，已改用本地指南。再次提问时请写明事项。</div>
            <details v-if="msg.refs?.length" class="refs" @toggle="scrollIfLast(idx)">
              <summary>查阅依据 · {{ msg.refs.length }} 个小节</summary>
              <div v-for="source in msg.refs" :key="source">{{ source }}</div>
            </details>
            <div v-if="msg.role === 'bot'" class="actions next">
              <el-button v-if="msg.retry" size="small" :disabled="loading" @click="send(msg.retry)">重新提问</el-button>
              <el-button v-if="msg.service" type="primary" plain size="small" @click="openApply(msg.service)">
                办理{{ msg.service.name }}<el-icon><ArrowRight /></el-icon>
              </el-button>
              <router-link v-if="msg.link" :to="msg.link[0]">{{ msg.link[1] }} →</router-link>
            </div>
          </div>
        </div>
        <div v-if="loading" class="msg bot pending">
          <span class="bot-avatar"><el-icon><ChatDotRound /></el-icon></span>
          <div class="bubble typing">
            <i></i><i></i><i></i>
            <span>{{ elapsed < 15 ? '正在处理' : '仍在等待回答' }} · {{ elapsed }} 秒</span>
          </div>
          <button class="cancel" @click="stopWaiting">停止等待</button>
        </div>
      </div>

      <div class="chat-input">
        <el-input ref="inputRef" v-model="question" type="textarea" :rows="2" resize="none"
          maxlength="500" aria-label="输入校园问题" placeholder="输入问题，Shift + Enter 换行"
          @keydown.enter.exact="onEnter" />
        <el-button type="primary" :disabled="!question.trim() || loading" @click="send()">
          <el-icon><Promotion /></el-icon> 发送
        </el-button>
      </div>
    </div>
    <ApplyDialog v-if="user.isStudent" v-model="applyVisible" :service="current"
      @submitted="router.push('/applications')" />
  </div>
</template>

<script setup>
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { aiChat, health, listServices } from '@/api'
import { useUserStore } from '@/store/user'
import ApplyDialog from '@/components/ApplyDialog.vue'

const user = useUserStore()
const router = useRouter()
const messages = ref([])
const question = ref('')
const loading = ref(false)
const aiUp = ref(null)
const listRef = ref()
const inputRef = ref()
const elapsed = ref(0)
const current = ref(null)
const applyVisible = ref(false)
let catalog = []
let active
let timer
let conversationId = newId()

const suggestions = [
  ['Document', '教务证明', '在读证明多久能开出来？'],
  ['Medal', '奖助政策', '国家奖学金一年多少钱？'],
  ['Reading', '图书馆', '图书馆几点开门？'],
  ['Postcard', '校园卡', '校园卡丢了怎么补办？']
]

function newId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, '0')).join('')
}

function openApply(service) {
  current.value = service
  applyVisible.value = true
}

// 只从已启用的事项目录挑选明确匹配项，不把提问、学号等信息放入查询 URL。
function nextStep(res, q) {
  if (res.branch === 'blocked') return {}
  if (['ask_more', 'tool'].includes(res.branch)) return { link: ['/tickets', '查看工单'] }
  if (user.isStudent) {
    if (res.branch === 'guide_repair') return { link: ['/repair', '去拍照报修'] }
    if (res.branch === 'decision') return { link: ['/decision', '填写信息核对资格'] }
    if (res.branch === 'knowledge') {
      const matches = catalog.filter(s => q.includes(s.name) ||
        s.keywords?.some(k => q.includes(k) && (k.length >= 3 || ['请假', '销假', '奖助'].includes(k))))
      if (matches.length === 1) return { service: matches[0] }
    }
  }
  return { link: ['/knowledge', '查看办事指南'] }
}

function formatAnswer(res, q) {
  const origins = { agentarts: '华为云 AgentArts', model: '指南问答', extract: '本地指南摘录', local: '校内服务' }
  const sources = res.provider === 'agentarts' ? [] : (res.sources || [])
  const refs = [...new Set(sources.map(s => [s.doc, s.section].filter(Boolean).join(' · ')))]
  const text = res.answer_body || res.answer
  return {
    role: 'bot', text, refs, origin: origins[res.provider] || '校园问答',
    agent: res.agent === 'AgentArts' ? '' : res.agent,
    time: res.latency_ms > 0 ? (res.latency_ms < 100 ? '少于 0.1 秒' : (res.latency_ms / 1000).toFixed(1) + ' 秒') : '',
    degraded: res.degraded, ...nextStep(res, q)
  }
}

async function scrollBottom() {
  await nextTick()
  const el = listRef.value
  if (el) el.scrollTop = el.scrollHeight
}

function scrollIfLast(idx) {
  if (idx === messages.value.length - 1) scrollBottom()
}

function onEnter(event) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  send()
}

function cancelRequest() {
  active?.abort()
  active = null
  clearInterval(timer)
  loading.value = false
}

function stopWaiting() {
  const retry = messages.value.at(-1).text
  cancelRequest()
  conversationId = newId()
  messages.value.push({ role: 'bot', text: '已停止等待。后台可能仍在处理，下一问将使用独立会话。', retry })
  scrollBottom()
}

function newChat() {
  cancelRequest()
  conversationId = newId()
  messages.value = []
  question.value = ''
  inputRef.value?.focus()
}

async function send(preset) {
  const q = preset || question.value.trim()
  if (!q || loading.value) return
  messages.value.push({ role: 'user', text: q })
  if (!preset) question.value = ''
  loading.value = true
  elapsed.value = 0
  const started = Date.now()
  timer = setInterval(() => { elapsed.value = Math.floor((Date.now() - started) / 1000) }, 1000)
  const request = new AbortController()
  active = request
  scrollBottom()
  try {
    const res = await aiChat({ question: q, conversation_id: conversationId }, request.signal)
    if (request.signal.aborted) return
    if (!res?.answer) throw new Error('empty')
    aiUp.value = true
    messages.value.push(formatAnswer(res, q))
    if (res.degraded) conversationId = newId()
  } catch {
    if (request.signal.aborted) return
    aiUp.value = false
    conversationId = newId()
    messages.value.push({ role: 'bot', text: '暂时没有收到回答。你可以重试，或直接查阅办事指南。',
      retry: q, link: ['/knowledge', '查看办事指南'] })
  } finally {
    if (active === request) {
      clearInterval(timer)
      active = null
      loading.value = false
      scrollBottom()
    }
  }
}

onUnmounted(cancelRequest)
onMounted(() => {
  if (user.isStudent) listServices().then(list => { catalog = list || [] }).catch(() => {})
  health().then(data => { if (aiUp.value === null) aiUp.value = !!data?.ai?.up })
    .catch(() => { if (aiUp.value === null) aiUp.value = false })
})
</script>

<style scoped>
.chat-shell {
  display: flex;
  flex-direction: column;
  height: calc(100dvh - 185px);
  min-height: 370px;
  border-radius: 18px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.78);
  box-shadow: var(--shadow-1);
  overflow: hidden;
}

.chat-list {
  flex: 1;
  overflow: auto;
  padding: 24px 24px 8px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.chat-welcome {
  margin: auto;
  text-align: center;
  width: min(100%, 560px);
}

.welcome-icon {
  width: 60px;
  height: 60px;
  margin: 0 auto 16px;
  border-radius: 17px;
  display: grid;
  place-items: center;
  font-size: 26px;
  color: var(--accent);
  background: #eef4ff;
  border: 1px solid #dbe7fc;
}

.chat-welcome h2 {
  margin: 0;
  font-size: 18px;
}

.chat-welcome p {
  margin: 10px 0 18px;
  font-size: 12.5px;
  color: var(--ink-4);
  line-height: 1.7;
}

.suggestions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.suggestion {
  padding: 14px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: white;
  color: var(--ink-3);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.suggestion .el-icon {
  color: var(--accent);
  background: var(--accent-soft);
  width: 32px;
  height: 32px;
  font-size: 18px;
  border-radius: 9px;
}

.suggestion strong {
  display: block;
  color: var(--ink-1);
  font-size: 14px;
  margin-bottom: 5px;
}

.suggestion:hover {
  border-color: var(--accent);
  background: #f8fbff;
}

.msg {
  display: flex;
  gap: 10px;
  max-width: 86%;
}

.msg.user {
  align-self: flex-end;
  flex-direction: row-reverse;
}

.msg.bot {
  align-self: flex-start;
}

.bot-avatar {
  width: 30px;
  height: 30px;
  flex-shrink: 0;
  border-radius: 9px;
  display: grid;
  place-items: center;
  font-size: 17px;
  font-weight: 700;
  color: #ffffff;
  background: var(--accent);
}

.msg-body {
  min-width: 0;
}

.bubble {
  padding: 11px 15px;
  border-radius: 13px;
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
}

.msg.user .bubble {
  color: #ffffff;
  background: var(--accent);
  border: 1px solid var(--accent);
}

.msg.bot .bubble {
  color: var(--ink-2);
  background: #f8fafc;
  border: 1px solid var(--line);
}

.actions, .origin, .pending {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}

.connection, .actions, .origin, .notice, .refs, .cancel {
  font-size: 12px;
  color: var(--ink-3);
}

.origin {
  margin: 0 0 7px;
}

.origin strong {
  color: var(--accent-2);
}

.refs, .notice {
  margin-top: 8px;
  line-height: 1.8;
  overflow-wrap: anywhere;
}

.notice {
  color: #94510b;
}

.refs summary, .cancel {
  cursor: pointer;
  width: fit-content;
}

.cancel {
  border: 0;
  background: none;
  padding: 6px;
}

.next:not(:empty) {
  margin-top: 10px;
}

.pending {
  max-width: 100%;
}

.typing {
  display: flex;
  gap: 5px;
  align-items: center;
}

.typing i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
  opacity: 0.35;
  animation: blink 1.2s infinite ease-in-out;
}

.typing i:nth-child(2) {
  animation-delay: 0.18s;
}

.typing i:nth-child(3) {
  animation-delay: 0.36s;
}

@keyframes blink {
  0%, 80%, 100% { opacity: 0.25; transform: translateY(0); }
  40% { opacity: 1; transform: translateY(-2px); }
}

.chat-input {
  display: flex;
  gap: 10px;
  padding: 14px 18px;
  border-top: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.72);
}

.chat-input .el-textarea {
  flex: 1;
}

.typing span {
  margin-left: 6px;
  font-size: 12px;
}

.chat-input {
  align-items: center;
}

@media (max-width: 680px) {
  .page-head { gap: 8px; align-items: center; margin-bottom: 12px; }
  .connection { font-size: 11px; }
  .actions { gap: 6px; }
  .chat-shell { height: calc(100dvh - 150px); }
  .chat-list { padding: 14px 12px; }
  .suggestions { grid-template-columns: 1fr; gap: 7px; }
  .suggestion { align-items: center; padding: 8px 10px; }
  .suggestion strong { display: none; }
  .chat-welcome p { margin: 8px 0 12px; }
  .welcome-icon { width: 44px; height: 44px; font-size: 21px; margin-bottom: 10px; }
  .msg { max-width: 100%; gap: 6px; }
  .bubble { padding: 9px 11px; }
  .chat-input { padding: 10px; gap: 8px; }
  .chat-input .el-textarea { min-width: 0; }
  .pending .bot-avatar { display: none; }
}
</style>
