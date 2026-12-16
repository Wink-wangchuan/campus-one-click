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
            <button class="suggestion" @click="send('在读证明多久能开出来？请假三天谁批？')">
              <el-icon><Connection /></el-icon><span><strong>跨部门咨询</strong>开证明要多久，三天假谁来批？</span>
            </button>
            <button class="suggestion lab-shortcut" @click="send('我想预约机房')">
              <el-icon><Monitor /></el-icon>
              实验室机房预约 · LabWise ↗
            </button>
          </div>
        </div>

        <div v-for="(msg, idx) in messages" :key="msg.id || idx" class="msg" :class="msg.role">
          <span v-if="msg.role === 'bot'" class="bot-avatar"><el-icon><ChatDotRound /></el-icon></span>
          <div class="msg-body">
            <LabWiseEntry v-if="msg.lab" @advance="followAnswer" :direct="msg.lab === 'open'" />
            <div v-if="msg.part" class="part">{{ msg.part }}</div>
            <div v-if="msg.origin" class="origin">
              <strong>{{ msg.origin }}</strong>
              <span v-if="msg.agent">{{ msg.agent }}</span>
              <span v-if="msg.department && msg.agent !== msg.department">{{ msg.department }}</span>
              <span v-if="msg.time">{{ msg.time }}</span>
            </div>
            <div v-if="msg.continued" class="context">沿用上文 · {{ msg.continued }}</div>
            <div v-if="msg.expanded" class="context">本次按“{{ msg.expanded }}”查询</div>
            <ProcessSteps :steps="msg.steps" :first="msg.first" :trace="msg.trace" :department="msg.department" />
            <PolicyAnswer v-if="msg.decision?.details" :result="msg.decision" :can-apply="!!awardService"
              @advance="followAnswer" @apply="award => openApply(awardService, { award })" />
            <div v-else-if="msg.text" class="bubble">
              <TypewriterText v-if="msg.role === 'bot' && !msg.retry" :text="msg.text"
                :pending="msg.pending" skippable @advance="followAnswer" />
              <template v-else>{{ msg.text }}</template>
            </div>
            <div v-if="msg.degraded" class="notice">{{ msg.refs?.length ? "云端未能给出有效答复，已改用校内指南。" : "暂时无法取得云端答复，请稍后重试。" }}</div>
            <details v-if="msg.refs?.length" class="refs" @toggle="scrollIfLast(idx)">
              <summary>查阅依据 · {{ msg.refs.length }} 个小节</summary>
              <div v-for="source in msg.refs" :key="source">{{ source }}</div>
            </details>
            <ServicePlan v-if="msg.plan && msg.service" :service="msg.service" :checks="msg.plan.checks"
              :draft="msg.draft" @update:draft="value => { msg.draft = value; scrollIfLast(idx) }" />
            <div v-if="msg.choices?.length" class="actions next">
              请选择要办理的事项
              <el-button v-for="choice in msg.choices" :key="choice.code" size="small"
                @click="openApply(choice)">{{ choice.name }}</el-button>
            </div>
            <div v-if="msg.role === 'bot' && !msg.lab && !msg.pending" class="actions next">
              <template v-if="msg.suggest && idx === messages.length - 1 && !loading">
                <el-button v-for="[label, query] in starters" :key="query" size="small" plain
                  @click="send(query)">{{ label }}</el-button>
              </template>
              <template v-if="msg.topic && idx === messages.length - 1 && !loading && !msg.degraded">
                <el-button v-for="item in msg.followUps" :key="item" size="small" @click="send(item)">{{ item }}</el-button>
              </template>
              <el-button v-if="msg.expand" size="small" :disabled="loading" @click="send(msg.expand, 'detail')">请 AgentArts 详细解答</el-button>
              <el-button v-if="msg.retry" size="small" :disabled="loading" @click="send(msg.retry)">重新提问</el-button>
              <el-button v-if="msg.service" type="primary" plain size="small" @click="openApply(msg.service, msg.draft)">
                办理{{ msg.service.name }}<el-icon><ArrowRight /></el-icon>
              </el-button>
              <el-button v-if="msg.handoff && idx === messages.length - 1 && user.isStudent" size="small"
                type="primary" plain @click="continueDecision(msg)">带入已填条件核对</el-button>
              <router-link v-else-if="msg.link" :to="msg.link[0]">{{ msg.link[1] }} →</router-link>
            </div>
            <AnswerFeedback v-if="msg.feedback" :feedback="msg.feedback" />
          </div>
        </div>
        <div v-if="loading && group.length" class="preview">
          <b aria-live="polite">分项查询 · 已完成 {{ group.filter(task => task.done).length }}/{{ group.length }}</b>
          <p v-for="task in group" :key="task.text">{{ task.name }} · {{ task.status }}</p>
        </div>
        <div v-if="loading && preview" class="preview">
          <b>先看校内指南</b> · {{ preview.title }} · {{ preview.section }}
          <p><TypewriterText :text="preview.text" @advance="followAnswer" /></p>
        </div>
        <ProcessSteps v-if="loading" :steps="liveSteps" live />
        <div v-if="loading" class="msg bot pending">
          <span v-if="!streaming" class="bot-avatar"><el-icon><ChatDotRound /></el-icon></span>
          <div v-if="!streaming" class="bubble typing">
            <i></i><i></i><i></i>
            <span>{{ elapsed < 15 ? '正在处理' : '仍在等待回答' }} · {{ elapsed }} 秒</span>
          </div>
          <span v-else>正在接收回答 · {{ elapsed }} 秒</span>
          <button class="cancel" @click="stopWaiting">{{ preview ? '保留摘录并停止等待' : '停止等待' }}</button>
        </div>
      </div>

      <div class="context hint">同一事项可接着补充或更正条件。闲置 15 分钟或新建对话后清除上下文。</div>
      <div class="chat-input">
        <el-input ref="inputRef" v-model="question" type="textarea" :rows="2" resize="none"
          maxlength="500" aria-label="输入校园问题" placeholder="输入问题，Shift + Enter 换行"
          @keydown.enter.exact="onEnter" />
        <el-button type="primary" :disabled="!question.trim() || loading" @click="send()">
          <el-icon><Promotion /></el-icon> 发送
        </el-button>
      </div>
    </div>
    <ApplyDialog v-if="user.isStudent" v-model="applyVisible" :service="current" :initial="initial"
      @submitted="router.push(receipt($event))" />
  </div>
</template>

<script setup>
import { receipt } from '@/utils/applicationForm'
import { ticketRoute } from '@/utils/tickets'
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PolicyAnswer from './PolicyAnswer.vue'
import { formHints } from '@/utils/intent'
import { chatConditions } from '@/api'
import TypewriterText from '@/components/TypewriterText.vue'
import ProcessSteps from './ProcessSteps.vue'
import { chatProgress, clearChat, aiChat, health, listServices, kbSearch } from '@/api'
import { useUserStore } from '@/store/user'
import ApplyDialog from '@/components/ApplyDialog.vue'

import { routeLabRequest } from '@/utils/labwise'
import LabWiseEntry from '@/components/LabWiseEntry.vue'
import ServicePlan from './ServicePlan.vue'
import AnswerFeedback from './AnswerFeedback.vue'

const initial = ref(null)
const user = useUserStore()
const router = useRouter()
const messages = ref([])
const preview = ref(null)
const question = ref('')
const loading = ref(false)
const aiUp = ref(null)
const listRef = ref()
const inputRef = ref()
const elapsed = ref(0)
const current = ref(null)
const applyVisible = ref(false)
const awardService = ref(null)
let catalog = []
async function continueDecision(msg) {
  try {
    const result = await chatConditions({ conversation_id: conversationId, handoff: msg.handoff })
    if (messages.value.at(-1) !== msg) return
    user.transfer = result
    router.push('/decision')
  } catch { /* 过期时提示重新核对 */ }
}
let active
let timer
let conversationId = newId()

const suggestions = [
  ['Document', '教务证明', '在读证明多久能开出来？'],
  ['Medal', '奖助政策', '国家奖学金一年多少钱？'],
  ['Reading', '图书馆', '图书馆几点开门？'],
  ['Postcard', '校园卡', '校园卡丢了怎么补办？']
]

const starters = [
  ['开在读证明', '在读证明多久能开出来？'],
  ['查奖学金', '国家奖学金一年多少钱？'],
  ['预约机房', '我想预约机房']
]

function newId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, '0')).join('')
}

function openApply(service, draft = null) {
  initial.value = draft
  current.value = service
  applyVisible.value = true
}

// 只从已启用的事项目录挑选明确匹配项，不把提问、学号等信息放入查询 URL。
function nextStep(res, q) {
  if (res.branch === 'dialogue') {
    return { suggest: ['greeting', 'identity', 'presence', 'help', 'clarify', 'scope', 'reset'].includes(res.dialogue) }
  }
  if (res.branch === 'blocked') return {}
  if (res.ticket?.ticket_id) return { link: [ticketRoute(res.ticket.ticket_id), '查看工单进度'] }
  if (['ask_more', 'tool'].includes(res.branch)) return { link: ['/tickets', '查看工单'] }
  if (user.isStudent) {
    if (res.branch === 'guide_repair') return { link: ['/repair', '去拍照报修'] }
    if (res.branch === 'aid_amount') return { link: [{ path: '/decision', query: { topic: '资助' } }, '核对资助资格'] }
    if (res.branch === 'decision') return { link: ['/decision', '填写信息核对资格'] }
    if (['knowledge', 'faq'].includes(res.branch)) {
      const plan = res.mcp?.status === 'ok' && res.mcp.tool === 'plan_service' && res.mcp.plan
      if (plan) {
        const service = catalog.find(s => s.name === plan.service)
        if (plan.status === 'matched' && service) {
          const link = ['奖学金', '资助'].includes(plan.policy)
            ? [{ path: '/decision', query: { topic: plan.policy } }, '先核对资格'] : null
          return { service, plan, link, draft: formHints(service, q) }
        }
        if (plan.status === 'clarify') {
          const choices = catalog.filter(s => plan.choices.includes(s.name))
          if (choices.length) return { choices }
        }
        return { link: ['/knowledge', '查看办事指南'] }
      }
      const matches = catalog.filter(s => q.includes(s.name) ||
        s.keywords?.some(k => q.includes(k) && (k.length >= 3 || ['请假', '销假', '奖助'].includes(k))))
      if (matches.length === 1) return { service: matches[0], draft: formHints(matches[0], q) }
    }
  }
  return { link: ['/knowledge', '查看办事指南'] }
}

function plainAnswer(text) {
  return text.trim().replace(/\*\*([^*\n]+)\*\*/g, '$1')
}

function formatAnswer(res, q) {
  if (res.branch === 'dialogue') {
    return { role: 'bot', text: plainAnswer(res.answer), origin: '校园办事通', ...nextStep(res, q) }
  }
  const origins = { faq: '校内指南直答', policy: '资助政策库', agentarts: '华为云 AgentArts', model: '指南问答', extract: '本地指南摘录', local: '校内服务' }
  const sources = res.provider === 'agentarts' ? [] : (res.sources || [])
  const refs = [...new Set(sources.map(s => [s.doc, s.section].filter(Boolean).join(' · ')))]
  const text = plainAnswer(res.answer_body || res.answer)
  return {
    department: ({ jiaowuzhushou: '教务助手', xuegongzhushou: '学工助手', houqinzhushou: '后勤助手', xiaoyuanzhinansucha: '校园指南速查' })[res.workflow],
    first: res.first_ms, trace: res.trace_id, decision: res.decision, handoff: res.handoff,
    steps: res.steps, continued: res.continued, topic: res.topic, expanded: res.expanded_question,
    followUps: followUps(res.topic, res.expanded_question || q),
    role: 'bot', text, refs, origin: origins[res.provider] || '校园问答',
    agent: res.agent === 'AgentArts' ? '' : res.agent,
    time: res.latency_ms > 0 ? (res.latency_ms < 100 ? '少于 0.1 秒' : (res.latency_ms / 1000).toFixed(1) + ' 秒') : '',
    expand: res.provider === 'faq' ? (res.expanded_question || (res.continued ? "关于" + res.continued + "，" + q : q)) : null,
    feedback: res.feedback ? { ...res.feedback, trace_id: res.trace_id } : null,
    degraded: res.degraded, ...nextStep(res, q)
  }
}

function followUps(topic, question) {
  if (!topic || ['图书馆', '毕业'].includes(topic)) return []
  const options = []
  if (!/材料|带什么|交什么/.test(question)) options.push('需要哪些材料？')
  const next = {
    在读证明: '多久能拿到？', 成绩单: '每学期免费打印几份？', 场地预约: '提前几天提交？',
    宿舍调换: '多久能办完？', 校园卡: '怎么挂失？',
    国家奖学金: '国家励志奖学金一年多少钱？', 国家励志奖学金: '国家奖学金一年多少钱？',
    国家助学金: '本校国家助学金每学期多少钱？'
  }[topic]
  if (next && !question.includes(next.replace('？', '')) &&
      !(/多久|几天/.test(next) && /多久|几天/.test(question))) options.push(next)
  return options
}

async function scrollBottom() {
  await nextTick()
  const el = listRef.value
  if (el) el.scrollTop = el.scrollHeight
}

// 在 Vue 更新字形之前检查阅读位置，向上翻阅历史时不抢滚动条。
function followAnswer() {
  const el = listRef.value
  if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 54) scrollBottom()
}

function scrollIfLast(idx) {
  if (idx === messages.value.length - 1) scrollBottom()
}

function onEnter(event) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  send()
}

const liveSteps = ref([])
const streaming = computed(() => messages.value.some(msg => msg.pending))
function resetContext() {
  clearChat(conversationId).catch(() => {})
  conversationId = newId()
}

// 每个分项有独立请求号。轮询得到的累计正文与最终回复复用同一个气泡。
function publish(task, answer) {
  const list = messages.value
  const index = list.findIndex(msg => msg.id === task.id)
  const part = task.name ? task.name + ' · ' + task.text : undefined
  const item = { ...answer, id: task.id, part }
  if (index >= 0) list.splice(index, 1, item)
  else {
    const position = group.value.indexOf(task)
    const later = position < 0 ? [] : group.value.slice(position + 1)
    const next = list.findIndex(msg => later.some(t => t.id && t.id === msg.id))
    list.splice(next < 0 ? list.length : next, 0, item)
  }
  followAnswer()
}

async function requestAnswer(task, payload, request) {
  let timerId, finished = false, last = ''
  const valid = () => !finished && active === request && !request.signal.aborted
  async function poll() {
    if (!valid()) return
    try {
      const { steps, text } = await chatProgress(task.id, request.signal)
      if (!valid()) return
      if (text && text !== last) {
        last = text
        task.status = '正在输出'
        preview.value = null
        publish(task, { role: 'bot', text: plainAnswer(text), pending: true, origin: 'AgentArts 正在回答' })
      }
      if (!task.name && steps?.length) {
        if (steps.length !== liveSteps.value.length) followAnswer()
        liveSteps.value = steps
      }
    } catch { /* 暂时无法读取进度，最终响应仍可正常返回 */ }
    if (valid()) timerId = setTimeout(poll, last ? 400 : elapsed.value >= 20 ? 1800 : 950)
  }
  timerId = setTimeout(poll, 400)
  try {
    const response = await aiChat({ ...payload, question: task.text, no_ticket: true,
      request_id: task.id }, request.signal)
    if (!response?.answer) throw new Error('empty')
    return response
  } finally {
    finished = true
    clearTimeout(timerId)
  }
}

function cancelRequest() {
  active?.abort()
  active = null
  clearInterval(timer)
  loading.value = false
}

function stoppedReply(retry, part) {
  const msg = { role: 'bot', part, retry, text: '已停止等待。后台可能仍在处理。' }
  if (preview.value) {
    const { title, section, text } = preview.value
    Object.assign(msg, { origin: '校内指南摘录 · 已停止等待', text, refs: [title + ' · ' + section] })
  }
  return msg
}

function stopWaiting() {
  cancelRequest()
  messages.value = messages.value.filter(msg => !msg.pending)
  resetContext()
  if (group.value.length) {
    // 已完成的分项留在原位，只重试尚未返回的问题。
    for (const task of group.value.filter(item => !item.done)) {
      messages.value.push(stoppedReply(task.text, task.name + ' · ' + task.text))
    }
  } else {
    messages.value.push(stoppedReply(messages.value.at(-1).text))
  }
  scrollBottom()
}

function newChat() {
  cancelRequest()
  resetContext()
  messages.value = []
  question.value = ''
  inputRef.value?.focus()
}

// 只发送公开事项词，避免用户原话和个人信息进入检索 URL。
const previews = new Map()
const topics = ['在读证明', '成绩单', '场地预约', '宿舍调换', '图书馆', '校园卡', '请假',
  '国家励志奖学金', '国家奖学金', '国家助学金', '助学贷款']
async function previewGuide(q, request) {
  const matches = topics.filter(word => q.includes(word))
  if (matches.length !== 1) return
  const topic = matches[0]
  try {
    const cached = previews.get(topic)
    const result = cached && cached.until > Date.now() ? cached.value : await kbSearch({ q: topic, k: 5 })
    if (cached?.value !== result) previews.set(topic, { value: result, until: Date.now() + 60000 })
    if (request !== active || request.signal.aborted || messages.value.at(-1)?.pending) return
    const chunk = result.chunks?.find(c => c.section.includes(topic) && c.text.includes(topic))
    if (!chunk) return
    const sentences = chunk.text.split(/(?<=。)/)
    const focus = /多久|几点|提前|时间/.test(q) ? /工作日|提前|开放|营业/ :
      /几份|免费|收费/.test(q) ? /免费|收费/ : /金额|每生每年|每人每年/
    const sentence = sentences.find(s => focus.test(s)) || sentences.find(s => s.includes(topic))
    if (!sentence) return
    preview.value = { title: chunk.title, section: chunk.section, text: sentence.trim() }
    followAnswer()
  } catch { /* 预览不可用时保留正常问答 */ }
}

const group = ref([])
const departments = [
  ['教务', /在读证明|成绩单|缓考|复学|休学/],
  ['学工', /助学金|奖学金|助学贷款|请假|销假/],
  ['后勤', /场地预约|宿舍调换|换宿舍|教室预约|机动车限速|快递驿站|校园网缴费|宿舍水电费|临时校园卡/]
]
function splitQuestions(q) {
  if (/能申请|符合|比较|同时获得|综测|排名|挂科|报修|工单|机房/.test(q)) return []
  const parts = q.replace(/^(?:你好|您好|嗨|哈喽|在吗|请问|hello|hi)[呀啊]?[，,。？！?!\s]+/i, '').split(/[？?；;。\n]+|另外|以及|还有/).map(text => text.replace(/^[，,\s]+|[，,\s]+$/g,'')).filter(Boolean)
  if (parts.length < 2 || parts.length > 3) return []
  const tasks = []
  for (const text of parts) {
    const match = departments.filter(([,re]) => re.test(text))
    if (match.length !== 1 || text.length < 5) return []
    tasks.push({ id: newId(), name: match[0][0], text, status: '查询中' })
  }
  return new Set(tasks.map(t => t.name)).size === tasks.length ? tasks : []
}

async function collaborate(tasks, request) {
  resetContext()
  group.value = tasks
  await Promise.all(group.value.map(async task => {
    let answer
    try {
      const response = await requestAnswer(task, { mode: 'auto', conversation_id: newId() }, request)
      answer = formatAnswer(response, task.text)
    } catch {
      answer = { role: 'bot', retry: task.text, text: '本项未取得答复，可以单独重试。' }
    }
    if (active !== request || request.signal.aborted) return
    task.done = true
    task.status = answer.retry ? '待重试' : '已返回'
    publish(task, answer)
  }))
}

async function send(preset, mode = 'auto') {
  const q = preset || question.value.trim()
  if (!q || loading.value) return
  const previous = messages.value.at(-1)
  const lab = routeLabRequest(q, previous?.lab)
  messages.value.push({ role: 'user', text: q })
  if (!preset) question.value = ''
  if (lab) {
    resetContext()
    messages.value.push({ role: 'bot', lab })
    scrollBottom()
    return
  }
  loading.value = true
  elapsed.value = 0
  const started = Date.now()
  timer = setInterval(() => { elapsed.value = Math.floor((Date.now() - started) / 1000) }, 1000)
  const request = new AbortController()
  active = request
  group.value = []
  preview.value = null
  const task = { id: newId(), text: q }
  const previewTimer = setTimeout(() => {
    if (active === request) previewGuide(q, request)
  }, 600)
  scrollBottom()
  try {
    liveSteps.value = []
    const tasks = mode === 'auto' ? splitQuestions(q) : []
    if (tasks.length) {
      clearTimeout(previewTimer)
      await collaborate(tasks, request)
      return
    }
    const res = await requestAnswer(task, { mode, conversation_id: conversationId, remember: true }, request)
    if (request.signal.aborted) return
    aiUp.value = true
    publish(task, formatAnswer(res, q))
    if (res.degraded) resetContext()
  } catch {
    if (request.signal.aborted) return
    aiUp.value = false
    resetContext()
    const failure = { role: 'bot', retry: q, link: ['/knowledge', '查看办事指南'],
      text: '暂时没有收到回答。你可以重试，或直接查阅办事指南。' }
    if (preview.value) {
      const { title, section, text } = preview.value
      Object.assign(failure, { origin: '校内指南摘录 · 云端暂未返回', text, refs: [title + ' · ' + section] })
    }
    publish(task, failure)
  } finally {
    clearTimeout(previewTimer)
    if (active === request) {
      clearInterval(timer)
      active = null
      loading.value = false
      followAnswer()
    }
  }
}

onUnmounted(() => {
  cancelRequest()
  if (messages.value.length) resetContext()
})
onMounted(() => {
  const q = user.transfer?.question
  user.transfer = null
  const ready = user.isStudent ? listServices().then(list => {
    catalog = list || []
    awardService.value = catalog.find(s => s.name === '奖助学金申请')
  }).catch(() => {}) : Promise.resolve()
  if (q) {
    question.value = q
    ready.then(() => {
      if (listRef.value && !messages.value.length && question.value === q) send()
    })
  }
  health().then(data => { if (aiUp.value === null) aiUp.value = !!data?.ai?.up })
    .catch(() => { if (aiUp.value === null) aiUp.value = false })
})
</script>

<style scoped>
.part { color: #264a8e; font-size: 14px; font-weight: 600; padding: 8px 0; }

.context { font-size: 12px; color: #52688a; }
.hint { padding: 6px 16px; text-align: center; }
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

.suggestion.lab-shortcut {
  grid-column: 1 / -1;
  align-items: center;
  color: var(--accent);
  padding-block: 9px;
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

.next { flex-wrap: wrap; }
.next :deep(.el-button + .el-button) { margin-left: 0; }
.next:not(:empty) {
  margin-top: 10px;
}

.preview {
  max-width: 86%;
  padding: 11px 15px;
  border-radius: 12px;
  color: #37557d;
  background: #f1f6ff;
  font-size: 12px;
  line-height: 1.65;
  overflow-wrap: anywhere;
}
.preview p { font-size: 13px; margin: 4px 0 0; }
.pending {
  align-items: center;
  flex-wrap: wrap;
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
  .chat-shell { height: calc(100dvh - 210px - env(safe-area-inset-bottom)); }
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
