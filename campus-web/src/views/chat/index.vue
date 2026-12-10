<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>校园问答</h1>
        <p>基于办事指南知识库回答，回答会标注由哪个子智能体处理。</p>
      </div>
      <span class="chip plain">
        <span class="status-dot" :class="{ down: !aiUp }"></span>
        {{ aiUp ? '知识库已连接' : '知识库暂不可用' }}
      </span>
    </div>

    <div class="chat-shell">
      <div ref="listRef" class="chat-list">
        <div v-if="!messages.length" class="chat-welcome">
          <div class="welcome-icon"><el-icon><ChatDotRound /></el-icon></div>
          <h2>校园政策、办事流程，直接问</h2>
          <p>回答只依据办事指南知识库，涉及个人材料办理请到办事大厅提交。</p>
          <div class="suggestions">
            <button v-for="s in suggestions" :key="s" class="suggestion" @click="ask(s)">
              {{ s }}
            </button>
          </div>
        </div>

        <div v-for="(msg, idx) in messages" :key="idx" class="msg" :class="msg.role">
          <span v-if="msg.role === 'bot'" class="bot-avatar">AI</span>
          <div class="msg-body">
            <div class="bubble">{{ msg.text }}</div>
            <div v-if="msg.agent || (msg.sources && msg.sources.length)" class="msg-meta">
              <span v-if="msg.agent">由 {{ msg.agent }} 处理</span>
              <span v-if="msg.sources && msg.sources.length">
                参考 {{ msg.sources.length }} 条资料
              </span>
            </div>
          </div>
        </div>

        <div v-if="loading" class="msg bot">
          <span class="bot-avatar">AI</span>
          <div class="msg-body">
            <div class="bubble typing"><i></i><i></i><i></i></div>
          </div>
        </div>
      </div>

      <div class="chat-input">
        <el-input
          v-model="question"
          type="textarea"
          :rows="2"
          resize="none"
          maxlength="500"
          placeholder="例如：在读证明多久能开出来？"
          @keydown.enter.exact.prevent="send"
        />
        <el-button type="primary" :loading="loading" @click="send">
          <el-icon><Promotion /></el-icon> 发送
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { nextTick, onMounted, ref } from 'vue'
import { aiChat, health } from '@/api'

const messages = ref([])
const question = ref('')
const loading = ref(false)
const aiUp = ref(false)
const listRef = ref()

const suggestions = [
  '在读证明多久能开出来？',
  '国家奖学金一年多少钱？',
  '请假超过三天要谁审批？',
  '校园卡丢了怎么挂失？',
  '场地预约要提前几天提交？'
]

function ask(text) {
  question.value = text
  send()
}

async function scrollBottom() {
  await nextTick()
  const el = listRef.value
  if (el) el.scrollTop = el.scrollHeight
}

async function send() {
  const q = question.value.trim()
  if (!q || loading.value) return
  messages.value.push({ role: 'user', text: q })
  question.value = ''
  loading.value = true
  await scrollBottom()
  try {
    const res = await aiChat({ question: q })
    messages.value.push({
      role: 'bot',
      text: res?.answer || '暂时没有得到回答，请换个说法再试。',
      agent: res?.agent,
      sources: res?.sources || []
    })
  } catch {
    messages.value.push({
      role: 'bot',
      text: '智能问答服务暂时不可用，请稍后重试，或到办事大厅直接发起事项。'
    })
  } finally {
    loading.value = false
    await scrollBottom()
  }
}

onMounted(async () => {
  try {
    const data = await health()
    aiUp.value = !!data?.ai?.up
  } catch {
    aiUp.value = false
  }
})
</script>

<style scoped>
.chat-shell {
  display: flex;
  flex-direction: column;
  height: calc(100dvh - 210px);
  min-height: 460px;
  border-radius: 18px;
  border: 1px solid var(--line);
  background: rgba(13, 22, 38, 0.78);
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
  max-width: 480px;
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
  background: linear-gradient(145deg, rgba(56, 189, 248, 0.16), rgba(139, 92, 246, 0.14));
  border: 1px solid rgba(56, 189, 248, 0.24);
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
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
}

.suggestion {
  padding: 7px 13px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.03);
  color: var(--ink-2);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.suggestion:hover {
  border-color: rgba(56, 189, 248, 0.45);
  color: var(--ink-1);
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
  font-size: 10.5px;
  font-weight: 700;
  color: #04121f;
  background: linear-gradient(140deg, #38bdf8, #22d3ee);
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
  color: #eaf8ff;
  background: linear-gradient(135deg, rgba(14, 165, 233, 0.3), rgba(34, 211, 238, 0.18));
  border: 1px solid rgba(56, 189, 248, 0.3);
}

.msg.bot .bubble {
  color: var(--ink-2);
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--line);
}

.msg-meta {
  display: flex;
  gap: 12px;
  margin-top: 6px;
  padding-left: 2px;
  font-size: 10.5px;
  color: var(--ink-4);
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
  background: rgba(8, 14, 25, 0.72);
}

.chat-input .el-textarea {
  flex: 1;
}
</style>
